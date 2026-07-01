<script setup lang="ts">
import { computed, ref, watch, nextTick, onMounted, onBeforeUnmount } from "vue";
import {
  CloseOutlined,
  SendOutlined,
  RobotOutlined,
  BulbOutlined,
  QuestionCircleOutlined,
  LinkOutlined,
  ApartmentOutlined,
  ThunderboltOutlined,
  FileTextOutlined,
  VideoCameraOutlined,
  UploadOutlined,
  AudioOutlined,
  CameraOutlined,
  PlayCircleFilled,
  RightOutlined,
  HolderOutlined,
} from "@ant-design/icons-vue";
import { message } from "ant-design-vue";
import { streamTutorChat } from "@/api/tutor";
import { renderMarkdown } from "@/utils/markdown";
import {
  clampFabPosition,
  getAnchoredPanelPosition,
  getDefaultFabPosition,
  getDragPosition,
  type FabPoint,
} from "@/lib/tutorFabPosition";
import type { TutorMode } from "@/lib/tutorContext";
import { buildAssessmentTutoringPrompt, type AssessmentTutoringEvent } from "@/lib/assessmentTutoring";

type AnswerMode = "text" | "diagram" | "video";

const props = defineProps<{
  nodeId: number | null;
  nodeName: string;
  courseId?: number;
  contextLabel?: string;
  mode?: TutorMode;
  assessmentTutoringEvent?: AssessmentTutoringEvent | null;
}>();

const emit = defineEmits<{
  (event: "assessment-tutoring-consumed", eventId: string): void;
}>();

interface ChatMsg {
  role: string;
  content: string;
  question?: string;
  mode?: AnswerMode;
  sources?: { chunk_id: number; content: string; score: number }[];
}

const open = ref(false);
const chatList = ref<ChatMsg[]>([]);
const inputText = ref("");
const streaming = ref(false);
const chatBodyRef = ref<HTMLElement | null>(null);
const showSources = ref<Set<number>>(new Set());
const history = ref<{ role: string; content: string }[]>([]);
const answerMode = ref<AnswerMode>("text");
const pendingAssessmentTutoringEvent = ref<AssessmentTutoringEvent | null>(null);
let abortCtrl: AbortController | null = null;
const FAB_STORAGE_KEY = "tutorAssistantFabPosition";
const FAB_DEFAULT_SIZE = { width: 72, height: 76 };
const FAB_MARGIN = 16;
const FAB_DRAG_THRESHOLD = 4;
const PANEL_BASE_SIZE = { width: 620, height: 574 };
const PANEL_GAP = 14;
const PANEL_MARGIN = 18;

const fabButtonRef = ref<HTMLButtonElement | null>(null);
const fabPosition = ref<FabPoint>({ x: 0, y: 0 });
const viewportSize = ref({ width: 1200, height: 800 });
const fabReady = ref(false);
const fabDragging = ref(false);
const dragOffset = ref<FabPoint>({ x: 0, y: 0 });
const dragStart = ref<FabPoint>({ x: 0, y: 0 });
const dragMoved = ref(false);

const fabStyle = computed(() => ({
  left: `${fabPosition.value.x}px`,
  top: `${fabPosition.value.y}px`,
}));

const answerModes = [
  { key: "text" as const, label: "文字提问", icon: FileTextOutlined },
  { key: "diagram" as const, label: "图解说明", icon: ApartmentOutlined },
  { key: "video" as const, label: "短视频讲解", icon: VideoCameraOutlined },
];

const inputActions = [
  { key: "image", label: "上传图片", icon: UploadOutlined },
  { key: "voice", label: "语音输入", icon: AudioOutlined },
  { key: "screenshot", label: "截图提问", icon: CameraOutlined },
];

const modeInstructions: Record<AnswerMode, string> = {
  text: "请提供详细的文字解答，先定位问题，再分步骤解释，最后给出学习建议。回答后补充图解说明要点、短视频讲解脚本、薄弱点分析和下一步练习建议。",
  diagram: "请优先提供图解式说明，用层级结构、对比表或坐标关系解释概念，并补充文字解答、短视频讲解脚本和巩固练习建议。",
  video: "请优先提供 60-90 秒短视频讲解脚本，包含镜头安排、旁白、板书/图示要点，并补充文字解答、图解说明和学习引导。",
};

const quickQuestions = [
  { icon: QuestionCircleOutlined, text: "请解释一下这个概念", label: "解释概念" },
  { icon: BulbOutlined, text: "能给我一个例子吗？", label: "举个例子" },
  { icon: ApartmentOutlined, text: "这个知识点和其他知识点有什么关联？", label: "知识关联" },
  { icon: ThunderboltOutlined, text: "这个知识点在实际中怎么应用？", label: "实际应用" },
];

const lastUserQuestion = computed(() => {
  const question = [...chatList.value].reverse().find((item) => item.role === "user")?.content;
  return question || (props.nodeName ? `${props.nodeName} 如何理解？` : "你在当前学习中遇到的问题");
});

const contextHint = computed(() => props.contextLabel || "全局学习助手");

const modeLabel = computed(() => {
  const item = answerModes.find((mode) => mode.key === answerMode.value);
  return item?.label || "文字提问";
});

const panelSize = computed(() => ({
  width: Math.max(320, Math.min(PANEL_BASE_SIZE.width, viewportSize.value.width - PANEL_MARGIN * 2)),
  height: Math.max(420, Math.min(PANEL_BASE_SIZE.height, viewportSize.value.height - PANEL_MARGIN * 2)),
}));

const panelPosition = computed(() => getAnchoredPanelPosition(
  fabPosition.value,
  getFabSize(),
  viewportSize.value,
  panelSize.value,
  PANEL_GAP,
  PANEL_MARGIN,
));

const panelStyle = computed(() => ({
  left: `${panelPosition.value.x}px`,
  top: `${panelPosition.value.y}px`,
  width: `${panelSize.value.width}px`,
  height: `${panelSize.value.height}px`,
  transformOrigin: panelPosition.value.placement === "left" ? "right bottom" : "left bottom",
}));

function scrollToBottom() {
  nextTick(() => {
    if (chatBodyRef.value) {
      chatBodyRef.value.scrollTop = chatBodyRef.value.scrollHeight;
    }
  });
}

watch(chatList, () => scrollToBottom(), { deep: true });

watch(() => props.assessmentTutoringEvent, (event) => {
  if (!event) return;
  pendingAssessmentTutoringEvent.value = event;
  processPendingAssessmentTutoring();
});

function getViewportSize() {
  return { width: window.innerWidth, height: window.innerHeight };
}

function syncViewportSize() {
  viewportSize.value = getViewportSize();
}

function getFabSize() {
  const rect = fabButtonRef.value?.getBoundingClientRect();
  return {
    width: Math.ceil(rect?.width || FAB_DEFAULT_SIZE.width),
    height: Math.ceil(rect?.height || FAB_DEFAULT_SIZE.height),
  };
}

function readStoredFabPosition(): FabPoint | null {
  try {
    const raw = window.localStorage.getItem(FAB_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<FabPoint>;
    if (typeof parsed.x !== "number" || typeof parsed.y !== "number") return null;
    return { x: parsed.x, y: parsed.y };
  } catch {
    return null;
  }
}

function saveFabPosition(position: FabPoint) {
  try {
    window.localStorage.setItem(FAB_STORAGE_KEY, JSON.stringify(position));
  } catch {
    // Position persistence should never block the assistant.
  }
}

function placeFab(useStoredPosition = true) {
  syncViewportSize();
  const viewport = viewportSize.value;
  const element = getFabSize();
  const stored = useStoredPosition ? readStoredFabPosition() : null;
  fabPosition.value = stored
    ? clampFabPosition(stored, viewport, element, FAB_MARGIN)
    : getDefaultFabPosition(viewport, element, 28);
  fabReady.value = true;
}

function handleResize() {
  syncViewportSize();
  if (!fabReady.value) return;
  const nextPosition = clampFabPosition(fabPosition.value, viewportSize.value, getFabSize(), FAB_MARGIN);
  fabPosition.value = nextPosition;
  saveFabPosition(nextPosition);
}

function onFabPointerDown(event: PointerEvent) {
  if (event.button !== 0) return;
  const rect = fabButtonRef.value?.getBoundingClientRect();
  if (!rect) return;

  fabDragging.value = true;
  dragMoved.value = false;
  dragStart.value = { x: event.clientX, y: event.clientY };
  dragOffset.value = {
    x: event.clientX - rect.left,
    y: event.clientY - rect.top,
  };
  fabButtonRef.value?.setPointerCapture(event.pointerId);
}

function onFabPointerMove(event: PointerEvent) {
  if (!fabDragging.value) return;
  const distance = Math.hypot(event.clientX - dragStart.value.x, event.clientY - dragStart.value.y);
  if (!dragMoved.value && distance <= FAB_DRAG_THRESHOLD) return;
  dragMoved.value = true;

  const nextPosition = getDragPosition(
    { x: event.clientX, y: event.clientY },
    dragOffset.value,
    viewportSize.value,
    getFabSize(),
    FAB_MARGIN,
  );
  fabPosition.value = nextPosition;
}

function onFabPointerUp(event: PointerEvent) {
  if (!fabDragging.value) return;
  fabDragging.value = false;
  const button = fabButtonRef.value;
  if (button?.hasPointerCapture(event.pointerId)) {
    button.releasePointerCapture(event.pointerId);
  }
  saveFabPosition(fabPosition.value);
}

function handleFabClick() {
  if (dragMoved.value) {
    dragMoved.value = false;
    return;
  }
  open.value ? closeChat() : openChat();
}

function welcomeText() {
  const context = props.contextLabel || (props.nodeName ? `当前内容：${props.nodeName}` : "全局学习助手");
  return `你好，我是你的 **智能辅导**。\n\n${context}\n\n你可以随时提问，我会结合学生画像、学习进度、历史提问记录和课程知识库，组织文字解答、图解说明、短视频讲解脚本与针对性练习建议。`;
}

function openChat() {
  syncViewportSize();
  open.value = true;
  if (chatList.value.length === 0) {
    chatList.value.push({ role: "assistant", content: welcomeText(), mode: answerMode.value });
  }
  scrollToBottom();
}

function closeChat() {
  open.value = false;
}

function toggleSources(idx: number) {
  const next = new Set(showSources.value);
  if (next.has(idx)) next.delete(idx);
  else next.add(idx);
  showSources.value = next;
}

function buildTutorRequest(text: string) {
  const context = props.contextLabel ? `当前上下文：${props.contextLabel}` : "当前上下文：全局学习支持";
  return `${modeInstructions[answerMode.value]}\n${context}\n学生问题：${text}`;
}

function sendTutorMessage(text: string, requestText = buildTutorRequest(text)) {
  const displayText = text.trim();
  if (!displayText || streaming.value) return false;
  if (!props.courseId) {
    message.error("请先选择课程或进入课程学习页面");
    return false;
  }

  chatList.value.push({ role: "user", content: displayText });
  streaming.value = true;

  const assistantMsg: ChatMsg = { role: "assistant", content: "", question: displayText, mode: answerMode.value };
  chatList.value.push(assistantMsg);
  scrollToBottom();

  abortCtrl = streamTutorChat(requestText, props.courseId, props.nodeId, history.value, {
    onToken(token: string) {
      assistantMsg.content += token;
      scrollToBottom();
    },
    onDone(fullText: string) {
      if (!assistantMsg.content) assistantMsg.content = fullText;
      history.value.push({ role: "user", content: displayText });
      history.value.push({ role: "assistant", content: assistantMsg.content });
      streaming.value = false;
      abortCtrl = null;
      processPendingAssessmentTutoring();
    },
    onSources(sources: { chunk_id: number; content: string; score: number }[]) {
      assistantMsg.sources = sources;
    },
    onError(err: string) {
      message.error(err);
      streaming.value = false;
      abortCtrl = null;
      if (!assistantMsg.content) chatList.value.pop();
      processPendingAssessmentTutoring();
    },
  });

  return true;
}

async function sendMessage() {
  const text = inputText.value.trim();
  if (sendTutorMessage(text)) {
    inputText.value = "";
  }
}

function processPendingAssessmentTutoring() {
  const event = pendingAssessmentTutoringEvent.value;
  if (!event || streaming.value) return;
  answerMode.value = "text";
  openChat();
  const prompt = buildAssessmentTutoringPrompt(event);
  const sent = sendTutorMessage(`请讲解刚才评估中答错的 ${event.wrongQuestions.length} 道题`, buildTutorRequest(prompt));
  if (sent) {
    pendingAssessmentTutoringEvent.value = null;
    emit("assessment-tutoring-consumed", event.id);
  }
}

function useQuickQuestion(q: string) {
  inputText.value = q;
  sendMessage();
}

function useSuggestedPrompt(prompt: string) {
  if (streaming.value) return;
  inputText.value = prompt;
  nextTick(() => scrollToBottom());
}

function handleInputAction(label: string) {
  message.info(`${label}能力将结合多模态模型接入；你也可以先用文字描述图片、语音或截图中的问题。`);
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendMessage();
  }
}

function stopStreaming() {
  abortCtrl?.abort();
  streaming.value = false;
}

function shouldShowAnswerAssets(item: ChatMsg, idx: number) {
  return item.role === "assistant" && idx > 0 && item.content.trim().length > 0;
}

onMounted(() => {
  nextTick(() => placeFab(true));
  window.addEventListener("resize", handleResize);
});

onBeforeUnmount(() => {
  abortCtrl?.abort();
  window.removeEventListener("resize", handleResize);
});
</script>

<template>
  <button
    ref="fabButtonRef"
    type="button"
    class="tutor-fab"
    :class="{ active: open, dragging: fabDragging, ready: fabReady }"
    :style="fabStyle"
    title="拖动调整位置，点击打开智能辅导"
    aria-label="拖动调整位置，点击打开智能辅导"
    @pointerdown="onFabPointerDown"
    @pointermove="onFabPointerMove"
    @pointerup="onFabPointerUp"
    @pointercancel="onFabPointerUp"
    @click="handleFabClick"
  >
    <span class="fab-ring" aria-hidden="true" />
    <span class="fab-core">
      <RobotOutlined v-if="!open" class="fab-icon" />
      <CloseOutlined v-else class="fab-icon" />
    </span>
    <span v-if="!open" class="fab-chip">AI</span>
    <span v-if="!open" class="fab-label">智能辅导</span>
    <span class="fab-pulse" />
  </button>

  <Teleport to="body">
    <div v-if="open" class="tutor-layer">
      <section class="tutor-panel" :style="panelStyle" aria-label="智能辅导">
        <header class="tutor-header">
          <div class="tutor-header-left">
            <RobotOutlined class="tutor-avatar-icon" />
            <div>
              <div class="tutor-title">智能辅导</div>
              <div class="tutor-context">{{ contextHint }}</div>
            </div>
          </div>
          <div class="tutor-header-actions">
            <HolderOutlined class="drag-handle" />
            <a-button type="text" size="small" @click="closeChat">
              <CloseOutlined />
            </a-button>
          </div>
        </header>

        <div class="tutor-learning-hint">
          基于当前学习节点、学习进度与历史提问记录，为你提供个性化辅导
        </div>

        <div class="current-question">
          <span>当前问题：</span>
          <strong>{{ lastUserQuestion }}</strong>
        </div>

        <div class="question-tools" role="tablist" aria-label="提问与解答形式">
          <button
            v-for="item in answerModes"
            :key="item.key"
            type="button"
            :class="{ active: answerMode === item.key }"
            :disabled="streaming"
            @click="answerMode = item.key"
          >
            <component :is="item.icon" />
            <span>{{ item.label }}</span>
          </button>
          <button
            v-for="item in inputActions"
            :key="item.key"
            type="button"
            :disabled="streaming"
            @click="handleInputAction(item.label)"
          >
            <component :is="item.icon" />
            <span>{{ item.label }}</span>
          </button>
        </div>

        <div ref="chatBodyRef" class="tutor-body">
          <div
            v-for="(item, idx) in chatList"
            :key="idx"
            :class="['tutor-msg', item.role === 'assistant' ? 'msg-ai' : 'msg-me']"
          >
            <div class="msg-avatar">
              <RobotOutlined v-if="item.role === 'assistant'" />
              <span v-else>我</span>
            </div>
            <div class="msg-bubble">
              <div v-if="item.role === 'assistant'" class="msg-content" v-html="renderMarkdown(item.content)"></div>
              <div v-else class="msg-content-plain">{{ item.content }}</div>

              <div v-if="shouldShowAnswerAssets(item, idx)" class="answer-assets">
                <article class="asset-card text-card">
                  <div class="asset-title"><FileTextOutlined /> 文字解答</div>
                  <p>已结合课程知识库和当前学习上下文生成分步骤说明。</p>
                </article>
                <article class="asset-card diagram-card">
                  <div class="asset-title"><ApartmentOutlined /> 图解说明</div>
                  <div class="mini-chart" aria-hidden="true">
                    <span class="axis y-axis"></span>
                    <span class="axis x-axis"></span>
                    <span class="curve main"></span>
                    <span class="curve dashed"></span>
                    <span class="dot dot-a"></span>
                    <span class="dot dot-b"></span>
                  </div>
                </article>
                <article class="asset-card video-card">
                  <div class="asset-title"><VideoCameraOutlined /> 短视频讲解</div>
                  <div class="video-preview">
                    <PlayCircleFilled />
                    <span>{{ item.mode === "video" ? "脚本已生成" : "3 分钟讲解" }}</span>
                    <small>03:18</small>
                  </div>
                </article>
                <article class="asset-card action-card">
                  <div class="asset-title"><BulbOutlined /> 薄弱点分析</div>
                  <p>重点复习概念边界、公式含义和应用条件。</p>
                  <button type="button" @click="useSuggestedPrompt('请分析我在这个知识点上的薄弱点')">查看详情</button>
                </article>
                <article class="asset-card action-card">
                  <div class="asset-title"><RightOutlined /> 推荐下一步</div>
                  <p>建议进入 AI 互动课堂，通过追问和练习完成迁移。</p>
                  <button type="button" @click="useSuggestedPrompt('请给我下一步学习建议')">立即进入</button>
                </article>
                <article class="asset-card action-card">
                  <div class="asset-title"><ThunderboltOutlined /> 巩固练习</div>
                  <p>生成 3 道递进题，检验理解与应用能力。</p>
                  <button type="button" @click="useSuggestedPrompt('请给我三道巩固练习题')">去练习</button>
                </article>
              </div>

              <div v-if="item.sources && item.sources.length > 0" class="msg-sources">
                <a-button type="link" size="small" @click="toggleSources(idx)">
                  <LinkOutlined /> {{ showSources.has(idx) ? "收起" : "查看" }}参考（{{ item.sources.length }}）
                </a-button>
                <div v-if="showSources.has(idx)" class="sources-panel">
                  <div v-for="s in item.sources" :key="s.chunk_id" class="source-line">
                    相关度 {{ (s.score * 100).toFixed(0) }}%：{{ s.content.slice(0, 120) }}...
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div v-if="streaming && chatList[chatList.length - 1]?.content === ''" class="tutor-msg msg-ai">
            <div class="msg-avatar"><RobotOutlined /></div>
            <div class="msg-bubble typing-dots"><span></span><span></span><span></span></div>
          </div>
        </div>

        <div class="tutor-quick" v-if="chatList.length <= 1">
          <a-button
            v-for="qq in quickQuestions"
            :key="qq.label"
            size="small"
            :disabled="streaming"
            @click="useQuickQuestion(qq.text)"
          >
            <component :is="qq.icon" />
            {{ qq.label }}
          </a-button>
        </div>

        <footer class="tutor-input-bar">
          <div class="mode-pill">{{ modeLabel }}</div>
          <a-textarea
            v-model:value="inputText"
            placeholder="输入你在学习中遇到的问题..."
            :rows="1"
            :auto-size="{ minRows: 1, maxRows: 3 }"
            class="tutor-input"
            @keydown="onKeydown"
          />
          <a-button
            v-if="!streaming"
            type="primary"
            shape="circle"
            size="small"
            :disabled="!inputText.trim()"
            @click="sendMessage"
          >
            <SendOutlined />
          </a-button>
          <a-button v-else danger shape="circle" size="small" @click="stopStreaming">
            <CloseOutlined />
          </a-button>
        </footer>
      </section>
    </div>
  </Teleport>
</template>

<style scoped>
.tutor-fab {
  position: fixed;
  z-index: 2101;
  width: 72px;
  height: 76px;
  display: grid;
  grid-template-rows: 1fr auto;
  place-items: center;
  padding: 8px 8px 7px;
  border: 1px solid rgba(105, 164, 132, 0.42);
  border-radius: 18px;
  color: #fff;
  background:
    linear-gradient(145deg, rgba(255, 255, 255, 0.2), transparent 34%),
    linear-gradient(160deg, #1f8a5d 0%, #123f33 72%);
  box-shadow:
    0 16px 34px rgba(18, 63, 51, 0.28),
    0 0 0 8px rgba(37, 176, 111, 0.1),
    inset 0 1px 0 rgba(255, 255, 255, 0.22);
  cursor: grab;
  overflow: hidden;
  opacity: 0;
  user-select: none;
  touch-action: none;
  transition: opacity 0.16s ease, transform 0.2s ease, box-shadow 0.2s ease, background 0.2s ease;
}

.tutor-fab.ready { opacity: 1; }
.tutor-fab.dragging { cursor: grabbing; transform: scale(1.03); }
.tutor-fab.dragging:hover { transform: scale(1.03); }
.tutor-fab:hover { transform: translateY(-3px); }
.tutor-fab.active {
  grid-template-rows: 1fr;
  height: 64px;
  background:
    linear-gradient(145deg, rgba(255, 255, 255, 0.18), transparent 34%),
    linear-gradient(160deg, #12885a 0%, #0e4636 78%);
}

.fab-ring,
.fab-core,
.fab-chip,
.fab-icon,
.fab-label { position: relative; z-index: 1; }

.fab-ring {
  position: absolute;
  inset: 7px;
  border: 1px solid rgba(229, 255, 240, 0.28);
  border-radius: 14px;
  background:
    linear-gradient(90deg, rgba(229, 255, 240, 0.12) 1px, transparent 1px),
    linear-gradient(0deg, rgba(229, 255, 240, 0.1) 1px, transparent 1px);
  background-size: 16px 16px;
}

.fab-core {
  width: 38px;
  height: 38px;
  display: grid;
  place-items: center;
  align-self: end;
  border-radius: 13px;
  color: #103c2f;
  background: linear-gradient(180deg, #f3fff8, #bfe9d2);
  box-shadow: 0 8px 18px rgba(7, 34, 25, 0.22), inset 0 1px 0 rgba(255, 255, 255, 0.84);
}

.tutor-fab.active .fab-core { align-self: center; }
.fab-icon { font-size: 21px; }

.fab-chip {
  position: absolute;
  top: 6px;
  right: 7px;
  min-width: 22px;
  height: 18px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 7px;
  color: #0f4a38;
  background: #dff9ea;
  font-size: 10px;
  font-weight: 800;
  line-height: 1;
}

.fab-label {
  max-width: 100%;
  color: #eafff1;
  font-size: 12px;
  font-weight: 700;
  line-height: 1;
  white-space: nowrap;
}

.fab-pulse {
  position: absolute;
  inset: auto -18px -28px auto;
  width: 58px;
  height: 58px;
  border-radius: 50%;
  background: rgba(219, 255, 234, 0.22);
  animation: tutorPulse 2.4s infinite;
}

@keyframes tutorPulse {
  0%, 100% { transform: scale(0.88); opacity: 0; }
  45% { transform: scale(1.18); opacity: 0.18; }
}

.tutor-layer {
  position: fixed;
  inset: 0;
  z-index: 2000;
  pointer-events: none;
}

.tutor-panel {
  position: fixed;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border: 1px solid rgba(194, 212, 203, 0.86);
  border-radius: 8px;
  background: #fbfdfb;
  box-shadow: 0 18px 46px rgba(24, 43, 34, 0.18);
  pointer-events: auto;
  animation: tutorPop 0.2s ease-out;
}

@keyframes tutorPop {
  from { transform: scale(0.96); opacity: 0; }
  to { transform: scale(1); opacity: 1; }
}

.tutor-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 14px;
  border-bottom: 1px solid #e4ebe7;
  background: #fff;
}

.tutor-header-left {
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 10px;
}

.tutor-avatar-icon {
  width: 34px;
  height: 34px;
  display: grid;
  place-items: center;
  flex-shrink: 0;
  padding: 8px;
  border-radius: 10px;
  color: #176a47;
  background: #eaf6ef;
}

.tutor-title {
  color: #17211c;
  font-size: 16px;
  font-weight: 800;
}

.tutor-context {
  max-width: 360px;
  overflow: hidden;
  color: #66736c;
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tutor-header-actions {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: #66736c;
}

.drag-handle { font-size: 18px; }

.tutor-learning-hint {
  margin: 10px 14px 0;
  padding: 8px 12px;
  border: 1px solid #bfe4cf;
  border-radius: 6px;
  color: #28714e;
  background: linear-gradient(90deg, #e9f8ee, #f6fbf8);
  font-size: 12px;
  line-height: 1.4;
}

.current-question {
  padding: 12px 14px 8px;
  color: #223027;
  font-size: 13px;
}

.current-question span { color: #65736b; }
.current-question strong { font-weight: 800; }

.question-tools {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 0 14px 10px;
}

.question-tools button {
  height: 32px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 0 12px;
  border: 1px solid #d8e2dc;
  border-radius: 5px;
  color: #405249;
  background: #fff;
  font: inherit;
  font-size: 12px;
  cursor: pointer;
  transition: border-color 0.18s ease, color 0.18s ease, background 0.18s ease;
}

.question-tools button.active {
  color: #176a47;
  border-color: #61b58b;
  background: #eaf6ef;
  font-weight: 700;
}

.tutor-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 0 14px 12px;
  background: #fbfdfb;
}

.tutor-msg {
  display: flex;
  gap: 10px;
  margin-bottom: 12px;
}

.msg-ai { flex-direction: row; }
.msg-me { flex-direction: row-reverse; }

.msg-avatar {
  width: 28px;
  height: 28px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  border-radius: 50%;
  font-size: 12px;
}

.msg-ai .msg-avatar { color: #176a47; background: #eaf6ef; }
.msg-me .msg-avatar { color: #fff; background: #176a47; }

.msg-bubble {
  max-width: calc(100% - 38px);
  padding: 10px 12px;
  border-radius: 8px;
  font-size: 13px;
  line-height: 1.65;
  word-break: break-word;
}

.msg-ai .msg-bubble {
  color: #26332d;
  background: #fff;
  border: 1px solid #e8eeeb;
}

.msg-me .msg-bubble {
  color: #fff;
  background: #176a47;
}

.msg-content :deep(p) { margin: 0 0 7px; }
.msg-content :deep(pre) {
  margin: 7px 0;
  padding: 10px 12px;
  overflow-x: auto;
  color: #dce9e1;
  background: #17261e;
  border-radius: 6px;
  font-size: 12px;
  line-height: 1.55;
}
.msg-content :deep(code) { padding: 1px 4px; border-radius: 3px; background: #edf2ef; font-size: 12px; }
.msg-content :deep(pre code) { padding: 0; background: transparent; }
.msg-content :deep(ul), .msg-content :deep(ol) { margin: 5px 0; padding-left: 18px; }
.msg-content :deep(blockquote) { margin: 7px 0; padding-left: 9px; color: #66736c; border-left: 3px solid #176a47; }
.msg-content-plain { white-space: pre-wrap; }

.answer-assets {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  margin-top: 12px;
}

.asset-card {
  min-height: 110px;
  padding: 10px;
  border: 1px solid #e3ebe6;
  border-radius: 6px;
  background: #fbfdfb;
}

.asset-title {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 8px;
  color: #183127;
  font-size: 12px;
  font-weight: 800;
}

.asset-card p {
  margin: 0;
  color: #5c6d63;
  font-size: 12px;
  line-height: 1.5;
}

.diagram-card { background: linear-gradient(180deg, #fbfdfb, #f5faf7); }

.mini-chart {
  position: relative;
  height: 72px;
  overflow: hidden;
  border-radius: 5px;
  background: linear-gradient(180deg, #fff, #eef6f2);
}

.axis { position: absolute; background: #b6c8bf; }
.y-axis { left: 18px; top: 10px; bottom: 12px; width: 1px; }
.x-axis { left: 16px; right: 10px; bottom: 14px; height: 1px; }
.curve { position: absolute; left: 26px; right: 14px; height: 2px; transform-origin: left center; }
.curve.main { top: 24px; background: #17925b; transform: rotate(34deg); }
.curve.dashed { top: 48px; border-top: 2px dashed #7f8e86; transform: rotate(18deg); background: transparent; }
.dot { position: absolute; width: 6px; height: 6px; border-radius: 50%; background: #f59e0b; }
.dot-a { left: 42px; top: 34px; }
.dot-b { right: 28px; top: 50px; }

.video-preview {
  position: relative;
  height: 72px;
  display: grid;
  place-items: center;
  overflow: hidden;
  border-radius: 5px;
  color: #ddfff0;
  background:
    linear-gradient(90deg, rgba(73, 226, 155, 0.22) 1px, transparent 1px),
    linear-gradient(0deg, rgba(73, 226, 155, 0.16) 1px, transparent 1px),
    linear-gradient(135deg, #0f4636, #08251f);
  background-size: 18px 18px, 18px 18px, auto;
}

.video-preview :deep(svg) { font-size: 30px; filter: drop-shadow(0 4px 8px rgba(0, 0, 0, 0.28)); }
.video-preview span { position: absolute; top: 8px; font-size: 12px; font-weight: 800; }
.video-preview small { position: absolute; right: 8px; bottom: 6px; color: #fff; font-size: 11px; }

.action-card button {
  margin-top: 10px;
  height: 28px;
  padding: 0 12px;
  border: 0;
  border-radius: 5px;
  color: #177149;
  background: #dff4e8;
  font: inherit;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}

.msg-sources { margin-top: 8px; padding-top: 7px; border-top: 1px solid #edf1ef; }
.sources-panel { margin-top: 5px; }
.source-line { padding: 5px 0; color: #66736c; border-bottom: 1px dashed #e4ebe7; font-size: 11px; }

.typing-dots { display: flex; gap: 4px; padding: 13px 14px; }
.typing-dots span { width: 7px; height: 7px; border-radius: 50%; background: #9aa7a0; animation: blink 1.4s infinite; }
.typing-dots span:nth-child(2) { animation-delay: 0.2s; }
.typing-dots span:nth-child(3) { animation-delay: 0.4s; }
@keyframes blink {
  0%, 60%, 100% { opacity: 0.3; transform: scale(1); }
  30% { opacity: 1; transform: scale(1.2); }
}

.tutor-quick {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  padding: 10px 14px;
  border-top: 1px solid #e4ebe7;
  background: #fff;
}

.tutor-input-bar {
  display: flex;
  align-items: flex-end;
  gap: 8px;
  padding: 10px 14px 14px;
  border-top: 1px solid #e4ebe7;
  background: #fff;
}

.mode-pill {
  height: 28px;
  display: inline-flex;
  align-items: center;
  flex-shrink: 0;
  padding: 0 9px;
  border-radius: 5px;
  color: #176a47;
  background: #eaf6ef;
  font-size: 12px;
  font-weight: 800;
}

.tutor-input {
  flex: 1;
  border-radius: 8px;
  font-size: 13px;
}

@media (max-width: 760px) {
  .answer-assets { grid-template-columns: 1fr; }
  .question-tools button { flex: 1 1 30%; }
  .tutor-context { max-width: 210px; }
}

@media (max-width: 520px) {
  .tutor-panel { border-radius: 0; }
  .mode-pill { display: none; }
  .question-tools button { flex-basis: 45%; }
}
</style>
