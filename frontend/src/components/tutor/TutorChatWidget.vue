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
} from "@ant-design/icons-vue";
import { message } from "ant-design-vue";
import { streamTutorChat } from "@/api/tutor";
import { renderMarkdown } from "@/utils/markdown";
import {
  clampFabPosition,
  getDefaultFabPosition,
  getDragPosition,
  type FabPoint,
} from "@/lib/tutorFabPosition";
import type { TutorMode } from "@/lib/tutorContext";

type AnswerMode = "text" | "diagram" | "video";

const props = defineProps<{
  nodeId: number | null;
  nodeName: string;
  courseId?: number;
  contextLabel?: string;
  mode?: TutorMode;
}>();

interface ChatMsg {
  role: string;
  content: string;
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
let abortCtrl: AbortController | null = null;
const FAB_STORAGE_KEY = "tutorAssistantFabPosition";
const FAB_DEFAULT_SIZE = { width: 128, height: 48 };
const FAB_MARGIN = 16;
const FAB_DRAG_THRESHOLD = 4;

const fabButtonRef = ref<HTMLButtonElement | null>(null);
const fabPosition = ref<FabPoint>({ x: 0, y: 0 });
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
  { key: "text" as const, label: "文字解答", icon: FileTextOutlined },
  { key: "diagram" as const, label: "图解说明", icon: ApartmentOutlined },
  { key: "video" as const, label: "短视频讲解", icon: VideoCameraOutlined },
];

const modeInstructions: Record<AnswerMode, string> = {
  text: "请提供详细的文字解答，先定位问题，再分步骤解释，最后给出学习建议。",
  diagram: "请提供图解式说明，用 Markdown 表格、层级结构或流程图文本展示概念关系，并配合简短解释。",
  video: "请提供 60-90 秒短视频讲解脚本，包含镜头安排、旁白、板书/图示要点和结尾练习提示。",
};

const quickQuestions = [
  { icon: QuestionCircleOutlined, text: "请解释一下这个概念", label: "解释概念" },
  { icon: BulbOutlined, text: "能给我一个例子吗？", label: "举个例子" },
  { icon: ApartmentOutlined, text: "这个知识点和其他知识点有什么关联？", label: "知识关联" },
  { icon: ThunderboltOutlined, text: "这个知识点在实际中怎么应用？", label: "实际应用" },
];

function scrollToBottom() {
  nextTick(() => {
    if (chatBodyRef.value) {
      chatBodyRef.value.scrollTop = chatBodyRef.value.scrollHeight;
    }
  });
}

watch(chatList, () => scrollToBottom(), { deep: true });

function getViewportSize() {
  return { width: window.innerWidth, height: window.innerHeight };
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
  const viewport = getViewportSize();
  const element = getFabSize();
  const stored = useStoredPosition ? readStoredFabPosition() : null;
  fabPosition.value = stored
    ? clampFabPosition(stored, viewport, element, FAB_MARGIN)
    : getDefaultFabPosition(viewport, element, 28);
  fabReady.value = true;
}

function handleResize() {
  if (!fabReady.value) return;
  const nextPosition = clampFabPosition(fabPosition.value, getViewportSize(), getFabSize(), FAB_MARGIN);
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
    getViewportSize(),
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
  return `你好，我是你的 **AI 学习助手**。\n\n${context}\n\n你可以随时提问，我会结合学生画像、课程知识库和当前学习上下文，为你组织文字解答、图解说明或短视频讲解脚本。`;
}

function openChat() {
  open.value = true;
  if (chatList.value.length === 0) {
    chatList.value.push({ role: "assistant", content: welcomeText() });
  }
  scrollToBottom();
}

function closeChat() {
  open.value = false;
}

function toggleSources(idx: number) {
  if (showSources.value.has(idx)) {
    showSources.value.delete(idx);
  } else {
    showSources.value.add(idx);
  }
}

function buildTutorRequest(text: string) {
  const context = props.contextLabel ? `当前上下文：${props.contextLabel}` : "当前上下文：全局学习支持";
  return `${modeInstructions[answerMode.value]}\n${context}\n学生问题：${text}`;
}

async function sendMessage() {
  const text = inputText.value.trim();
  if (!text || streaming.value) return;
  if (!props.courseId) {
    message.error("请先选择课程或进入课程学习页面");
    return;
  }

  const requestText = buildTutorRequest(text);
  chatList.value.push({ role: "user", content: text });
  inputText.value = "";
  streaming.value = true;

  const assistantMsg: ChatMsg = { role: "assistant", content: "" };
  chatList.value.push(assistantMsg);
  scrollToBottom();

  abortCtrl = streamTutorChat(requestText, props.courseId, props.nodeId, history.value, {
    onToken(token: string) {
      assistantMsg.content += token;
      scrollToBottom();
    },
    onDone(fullText: string) {
      if (!assistantMsg.content) assistantMsg.content = fullText;
      history.value.push({ role: "user", content: text });
      history.value.push({ role: "assistant", content: assistantMsg.content });
      streaming.value = false;
      abortCtrl = null;
    },
    onSources(sources: { chunk_id: number; content: string; score: number }[]) {
      assistantMsg.sources = sources;
    },
    onError(err: string) {
      message.error(err);
      streaming.value = false;
      abortCtrl = null;
      if (!assistantMsg.content) chatList.value.pop();
    },
  });
}

function useQuickQuestion(q: string) {
  inputText.value = q;
  sendMessage();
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
    title="拖动调整位置，点击打开 AI 助手"
    aria-label="拖动调整位置，点击打开 AI 助手"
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
    <span v-if="!open" class="fab-label">辅导</span>
    <span class="fab-pulse" />
  </button>

  <Teleport to="body">
    <div v-if="open" class="tutor-overlay" @click.self="closeChat">
      <section class="tutor-panel" aria-label="AI 学习助手">
        <header class="tutor-header">
          <div class="tutor-header-left">
            <RobotOutlined class="tutor-avatar-icon" />
            <div>
              <div class="tutor-title">AI 学习助手</div>
              <div class="tutor-context">{{ contextLabel || "全局学习助手" }}</div>
            </div>
          </div>
          <a-button type="text" size="small" @click="closeChat">
            <CloseOutlined />
          </a-button>
        </header>

        <div class="mode-tabs" role="tablist" aria-label="解答形式">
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
          <a-textarea
            v-model:value="inputText"
            placeholder="输入你的问题..."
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
  z-index: 1000;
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
    inset 0 1px 0 rgba(255, 255, 255, 0.22);
  cursor: grab;
  overflow: hidden;
  opacity: 0;
  user-select: none;
  touch-action: none;
  transition: opacity 0.16s ease, transform 0.2s ease, box-shadow 0.2s ease, background 0.2s ease;
}

.tutor-fab.ready {
  opacity: 1;
}

.tutor-fab.dragging {
  cursor: grabbing;
  transform: scale(1.03);
}

.tutor-fab.dragging:hover {
  transform: scale(1.03);
}

.tutor-fab:hover {
  transform: translateY(-3px);
  box-shadow:
    0 20px 42px rgba(18, 63, 51, 0.34),
    inset 0 1px 0 rgba(255, 255, 255, 0.24);
}

.tutor-fab.active {
  grid-template-rows: 1fr;
  height: 64px;
  background:
    linear-gradient(145deg, rgba(255, 255, 255, 0.18), transparent 34%),
    linear-gradient(160deg, #d64b43 0%, #7f261f 78%);
  box-shadow: 0 14px 30px rgba(127, 38, 31, 0.28);
}

.fab-ring,
.fab-core,
.fab-chip,
.fab-icon,
.fab-label {
  position: relative;
  z-index: 1;
}

.fab-ring {
  position: absolute;
  inset: 7px;
  border: 1px solid rgba(229, 255, 240, 0.28);
  border-radius: 14px;
  background:
    linear-gradient(90deg, rgba(229, 255, 240, 0.12) 1px, transparent 1px),
    linear-gradient(0deg, rgba(229, 255, 240, 0.1) 1px, transparent 1px);
  background-size: 16px 16px;
  opacity: 0.9;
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
  box-shadow:
    0 8px 18px rgba(7, 34, 25, 0.22),
    inset 0 1px 0 rgba(255, 255, 255, 0.84);
}

.tutor-fab.active .fab-core {
  align-self: center;
  color: #7f261f;
  background: linear-gradient(180deg, #fff6f4, #ffd2cc);
}

.fab-icon {
  font-size: 21px;
}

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
  box-shadow: 0 3px 8px rgba(7, 34, 25, 0.16);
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

.tutor-overlay {
  position: fixed;
  inset: 0;
  z-index: 2000;
  display: flex;
  justify-content: flex-end;
  background: rgba(12, 20, 16, 0.18);
}

.tutor-panel {
  width: 460px;
  max-width: min(96vw, 460px);
  height: 100vh;
  display: flex;
  flex-direction: column;
  background: #fbfcfb;
  box-shadow: -16px 0 40px rgba(15, 31, 24, 0.16);
  animation: slideInRight 0.22s ease-out;
}

@keyframes slideInRight {
  from { transform: translateX(100%); opacity: 0; }
  to { transform: translateX(0); opacity: 1; }
}

.tutor-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 18px;
  border-bottom: 1px solid #e4ebe7;
  background: #fff;
}

.tutor-header-left {
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 11px;
}

.tutor-avatar-icon {
  width: 36px;
  height: 36px;
  display: grid;
  place-items: center;
  flex-shrink: 0;
  padding: 8px;
  border-radius: 10px;
  color: #176a47;
  background: #eaf6ef;
}

.tutor-title {
  font-size: 15px;
  font-weight: 700;
  color: #17211c;
}

.tutor-context {
  max-width: 330px;
  overflow: hidden;
  color: #66736c;
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mode-tabs {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
  padding: 12px 14px;
  border-bottom: 1px solid #e4ebe7;
  background: #f5f8f6;
}

.mode-tabs button {
  height: 34px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  border: 1px solid #d8e2dc;
  border-radius: 8px;
  color: #415149;
  background: #fff;
  font: inherit;
  font-size: 12px;
  cursor: pointer;
  transition: border-color 0.18s ease, color 0.18s ease, background 0.18s ease;
}

.mode-tabs button.active {
  color: #176a47;
  border-color: #7dbea0;
  background: #eaf6ef;
  font-weight: 700;
}

.tutor-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 18px 16px;
  background: #f7f9f8;
}

.tutor-msg {
  display: flex;
  gap: 10px;
  margin-bottom: 16px;
}

.msg-ai {
  flex-direction: row;
}

.msg-me {
  flex-direction: row-reverse;
}

.msg-avatar {
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  border-radius: 50%;
  font-size: 13px;
}

.msg-ai .msg-avatar {
  color: #176a47;
  background: #eaf6ef;
}

.msg-me .msg-avatar {
  color: #fff;
  background: #176a47;
}

.msg-bubble {
  max-width: 82%;
  padding: 11px 14px;
  border-radius: 14px;
  font-size: 13px;
  line-height: 1.7;
  word-break: break-word;
}

.msg-ai .msg-bubble {
  color: #26332d;
  background: #fff;
  border: 1px solid #e8eeeb;
  border-top-left-radius: 5px;
}

.msg-me .msg-bubble {
  color: #fff;
  background: #176a47;
  border-top-right-radius: 5px;
}

.msg-content :deep(p) { margin: 0 0 7px; }
.msg-content :deep(pre) {
  margin: 7px 0;
  padding: 10px 12px;
  overflow-x: auto;
  color: #dce9e1;
  background: #17261e;
  border-radius: 8px;
  font-size: 12px;
  line-height: 1.55;
}
.msg-content :deep(code) {
  padding: 1px 4px;
  border-radius: 3px;
  background: #edf2ef;
  font-size: 12px;
}
.msg-content :deep(pre code) { padding: 0; background: transparent; }
.msg-content :deep(ul), .msg-content :deep(ol) { margin: 5px 0; padding-left: 18px; }
.msg-content :deep(blockquote) {
  margin: 7px 0;
  padding-left: 9px;
  color: #66736c;
  border-left: 3px solid #176a47;
}

.msg-content-plain {
  white-space: pre-wrap;
}

.msg-sources {
  margin-top: 8px;
  padding-top: 7px;
  border-top: 1px solid #edf1ef;
}

.sources-panel {
  margin-top: 5px;
}

.source-line {
  padding: 5px 0;
  color: #66736c;
  border-bottom: 1px dashed #e4ebe7;
  font-size: 11px;
}

.typing-dots {
  display: flex;
  gap: 4px;
  padding: 13px 14px;
}

.typing-dots span {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #9aa7a0;
  animation: blink 1.4s infinite;
}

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
  padding: 10px 16px;
  border-top: 1px solid #e4ebe7;
  background: #fff;
}

.tutor-input-bar {
  display: flex;
  align-items: flex-end;
  gap: 8px;
  padding: 11px 16px 16px;
  border-top: 1px solid #e4ebe7;
  background: #fff;
}

.tutor-input {
  flex: 1;
  border-radius: 10px;
  font-size: 13px;
}

@media (max-width: 640px) {
  .tutor-panel {
    width: 100vw;
    max-width: 100vw;
  }

  .mode-tabs {
    grid-template-columns: 1fr;
  }
}
</style>
