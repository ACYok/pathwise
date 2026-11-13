<script setup lang="ts">
import { computed, reactive, ref, watch, nextTick, onMounted, onBeforeUnmount } from "vue";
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
import {
  generateTutorImage,
  streamTutorChat,
  type TutorAttachment,
  type TutorCaseEvidence,
  type TutorGeneratedImage,
  type TutorGuidance,
  type TutorMultimodalCard,
} from "@/api/tutor";
import { buildTutorAttachmentFromFile } from "@/lib/tutorAttachments";
import { renderMarkdown } from "@/utils/markdown";
import { createTypewriter, type Typewriter } from "@/utils/typewriter";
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
  guidance?: TutorGuidance;
  multimodalCards?: TutorMultimodalCard[];
  caseEvidence?: TutorCaseEvidence;
  attachments?: TutorAttachment[];
  generatedImages?: TutorGeneratedImage[];
  generatingImage?: boolean;
}

const open = ref(false);
const chatList = ref<ChatMsg[]>([]);
const inputText = ref("");
const streaming = ref(false);
const chatBodyRef = ref<HTMLElement | null>(null);
const showSources = ref<Set<number>>(new Set());
const history = ref<{ role: string; content: string }[]>([]);
const answerMode = ref<AnswerMode>("text");
const pendingAttachments = ref<TutorAttachment[]>([]);
const fileInputRef = ref<HTMLInputElement | null>(null);
const fileInputAccept = ref("");
const pendingAssessmentTutoringEvent = ref<AssessmentTutoringEvent | null>(null);
let abortCtrl: AbortController | null = null;
let activeTypewriter: Typewriter | null = null;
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
  { key: "image", label: "上传图片", icon: UploadOutlined, accept: "image/*" },
  { key: "voice", label: "语音输入", icon: AudioOutlined, accept: "audio/*" },
  { key: "screenshot", label: "截图提问", icon: CameraOutlined, accept: "image/*" },
  { key: "video", label: "视频提问", icon: VideoCameraOutlined, accept: "video/*" },
  { key: "file", label: "上传文件", icon: FileTextOutlined, accept: ".txt,.md,.markdown,.csv,.json,.yaml,.yml,.log,.py,.js,.ts,.tsx,.vue,.sql,.pdf" },
];

const modalityLabels: Record<string, string> = {
  text: "文本证据",
  diagram: "图解导图",
  video: "视频讲解",
  code: "代码实践",
  exercise: "习题验证",
  interactive: "互动课堂",
  image: "学生图片",
  audio: "学生语音",
  file: "学生文件",
};

const resourceTypeLabels: Record<string, string> = {
  doc: "文档",
  reading: "阅读",
  quiz: "习题",
  mindmap: "导图",
  code: "代码",
  video: "视频",
  openmaic_classroom: "互动课堂",
  knowledge_chunk: "知识片段",
};

const modeInstructions: Record<AnswerMode, string> = {
  text: "请采用苏格拉底式辅导：先追问学生的判断依据，再给提示梯，最后才给必要解释和迁移练习。",
  diagram: "请采用苏格拉底式辅导，并优先用图解、层级结构或对比关系帮助学生自己推导结论。",
  video: "请采用苏格拉底式辅导，并结合短视频讲解资源或脚本提示学生先观察、再复述、最后迁移应用。",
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

function getRequestedModalities() {
  const base = ["text"];
  if (answerMode.value === "diagram") base.push("diagram");
  if (answerMode.value === "video") base.push("video");
  pendingAttachments.value.forEach((item) => {
    if (item.modality) base.push(item.modality);
  });
  base.push("exercise", "interactive");
  return Array.from(new Set(base));
}

function getCardIcon(card: TutorMultimodalCard) {
  if (card.modality === "diagram" || card.resource_type === "mindmap") return ApartmentOutlined;
  if (card.modality === "video" || card.resource_type === "video") return VideoCameraOutlined;
  if (card.modality === "code" || card.resource_type === "code") return FileTextOutlined;
  if (card.modality === "interactive" || card.resource_type === "openmaic_classroom") return PlayCircleFilled;
  if (card.modality === "exercise" || card.resource_type === "quiz") return ThunderboltOutlined;
  return FileTextOutlined;
}

function getCardLabel(card: TutorMultimodalCard) {
  return resourceTypeLabels[card.resource_type] || modalityLabels[card.modality] || card.resource_type;
}

function getQuestionTypeLabel(guidance?: TutorGuidance) {
  if (!guidance) return "";
  const matched = guidance.supported_question_types?.find((item) => item.key === guidance.question_type);
  return matched?.label || guidance.question_type;
}

function getCardPreview(card: TutorMultimodalCard) {
  return card.preview_text || card.summary;
}

function buildGeneratedImagePrompt(item: ChatMsg) {
  const question = item.question || lastUserQuestion.value;
  const answer = item.content.replace(/\s+/g, " ").slice(0, 1200);
  return [
    "请生成一张适合机器学习课程智能辅导的教学配图。",
    "画面要清晰、信息密度适中，适合嵌入学习对话。",
    `当前学习上下文：${props.contextLabel || props.nodeName || "课程学习"}`,
    `学生问题：${question}`,
    `导师讲解摘要：${answer}`,
    "请避免无意义装饰，优先呈现概念关系、公式直觉、图表或步骤结构。",
  ].join("\n");
}

async function generateImageForMessage(item: ChatMsg) {
  if (!props.courseId || item.generatingImage || !item.content.trim()) return;
  item.generatingImage = true;
  try {
    const image = await generateTutorImage({
      prompt: buildGeneratedImagePrompt(item),
      course_id: props.courseId,
      node_id: props.nodeId,
      width: 1024,
      height: 576,
    });
    item.generatedImages = [...(item.generatedImages || []), image];
    message.success("教学配图已生成");
    scrollToBottom();
  } catch (err) {
    const detail = err instanceof Error ? err.message : "图片生成失败";
    message.error(detail);
  } finally {
    item.generatingImage = false;
  }
}

function sendTutorMessage(text: string, requestText = buildTutorRequest(text)) {
  const displayText = text.trim();
  if ((!displayText && pendingAttachments.value.length === 0) || streaming.value) return false;
  if (!props.courseId) {
    message.error("请先选择课程或进入课程学习页面");
    return false;
  }

  const attachments = [...pendingAttachments.value];
  chatList.value.push({ role: "user", content: displayText || "请根据我上传的附件进行辅导", attachments });
  streaming.value = true;

  const assistantMsg = reactive<ChatMsg>({ role: "assistant", content: "", question: displayText, mode: answerMode.value });
  chatList.value.push(assistantMsg);
  scrollToBottom();

  const typewriter = createTypewriter((chars) => {
    assistantMsg.content += chars;
    scrollToBottom();
  });
  activeTypewriter = typewriter;

  abortCtrl = streamTutorChat(requestText, props.courseId, props.nodeId, history.value, {
    onToken(token: string) {
      typewriter.push(token);
    },
    onDone(fullText: string) {
      if (!assistantMsg.content && typewriter.pending === 0) {
        typewriter.push(fullText);
      }
      typewriter.finish(() => {
        history.value.push({ role: "user", content: displayText });
        history.value.push({ role: "assistant", content: assistantMsg.content });
        streaming.value = false;
        abortCtrl = null;
        activeTypewriter = null;
        processPendingAssessmentTutoring();
      });
    },
    onSources(sources: { chunk_id: number; content: string; score: number }[]) {
      assistantMsg.sources = sources;
    },
    onGuidance(guidance: TutorGuidance) {
      assistantMsg.guidance = guidance;
    },
    onMultimodalCards(cards: TutorMultimodalCard[]) {
      assistantMsg.multimodalCards = cards;
    },
    onCaseEvidence(evidence: TutorCaseEvidence) {
      assistantMsg.caseEvidence = evidence;
    },
    onError(err: string) {
      typewriter.cancel();
      activeTypewriter = null;
      message.error(err);
      streaming.value = false;
      abortCtrl = null;
      if (!assistantMsg.content) chatList.value.pop();
      processPendingAssessmentTutoring();
    },
  }, {
    answerMode: answerMode.value,
    modalities: getRequestedModalities(),
    attachments,
  });
  pendingAttachments.value = [];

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

function handleInputAction(item: { label: string; accept: string }) {
  fileInputAccept.value = item.accept;
  nextTick(() => fileInputRef.value?.click());
}

async function onAttachmentSelected(event: Event) {
  const input = event.target as HTMLInputElement;
  const files = Array.from(input.files || []);
  input.value = "";
  if (!files.length) return;

  const remaining = Math.max(0, 4 - pendingAttachments.value.length);
  if (!remaining) {
    message.warning("一次最多上传 4 个附件");
    return;
  }

  const selected = files.slice(0, remaining);
  const attachments = await Promise.all(selected.map((file) => buildTutorAttachmentFromFile(file)));
  pendingAttachments.value = [...pendingAttachments.value, ...attachments];
  message.success(`已添加 ${attachments.length} 个附件`);
}

function removeAttachment(index: number) {
  pendingAttachments.value.splice(index, 1);
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendMessage();
  }
}

function stopStreaming() {
  abortCtrl?.abort();
  abortCtrl = null;
  activeTypewriter?.flush();
  activeTypewriter = null;
  streaming.value = false;
}

function shouldShowAnswerAssets(item: ChatMsg, idx: number) {
  return item.role === "assistant" && idx > 0 && Boolean(item.multimodalCards?.length);
}

onMounted(() => {
  nextTick(() => placeFab(true));
  window.addEventListener("resize", handleResize);
});

onBeforeUnmount(() => {
  abortCtrl?.abort();
  activeTypewriter?.cancel();
  activeTypewriter = null;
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
            @click="handleInputAction(item)"
          >
            <component :is="item.icon" />
            <span>{{ item.label }}</span>
          </button>
        </div>
        <input
          ref="fileInputRef"
          type="file"
          multiple
          class="sr-only-file"
          :accept="fileInputAccept"
          @change="onAttachmentSelected"
        />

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
              <div v-if="item.role === 'assistant' && idx > 0 && item.content" class="tutor-image-tools">
                <button
                  type="button"
                  :disabled="streaming || item.generatingImage"
                  @click="generateImageForMessage(item)"
                >
                  <CameraOutlined />
                  {{ item.generatingImage ? "生成中..." : "生成教学配图" }}
                </button>
              </div>
              <div v-if="item.generatedImages?.length" class="generated-images">
                <figure
                  v-for="image in item.generatedImages"
                  :key="`${image.url}-${image.width}-${image.height}`"
                >
                  <img :src="image.url" alt="智能辅导生成的教学配图" loading="lazy" />
                  <figcaption>{{ image.model }} · {{ image.width }}×{{ image.height }}</figcaption>
                </figure>
              </div>
              <div v-if="item.role !== 'assistant' && item.attachments?.length" class="input-attachments">
                <span v-for="attachment in item.attachments" :key="`${attachment.name}-${attachment.size}`">
                  {{ attachment.name }} · {{ modalityLabels[attachment.modality || 'file'] || attachment.modality || '文件' }}
                </span>
              </div>

              <div v-if="item.guidance" class="guidance-panel">
                <div class="guidance-head">
                  <span>苏格拉底式引导</span>
                  <strong>{{ getQuestionTypeLabel(item.guidance) }}</strong>
                </div>
                <div class="guidance-steps">
                  <div v-for="step in item.guidance.steps" :key="step.title" class="guidance-step">
                    <span>{{ step.title }}</span>
                    <p>{{ step.detail }}</p>
                  </div>
                </div>
                <div class="socratic-prompts">
                  <button
                    v-for="prompt in item.guidance.socratic_prompts"
                    :key="prompt"
                    type="button"
                    :disabled="streaming"
                    @click="useSuggestedPrompt(prompt)"
                  >
                    {{ prompt }}
                  </button>
                </div>
                <div v-if="item.caseEvidence" class="case-evidence">
                  <span>答疑案例验证：{{ item.caseEvidence.total_cases }} 个案例</span>
                  <small>{{ item.caseEvidence.matched_case_ids.join(" / ") }}</small>
                </div>
              </div>

              <div v-if="shouldShowAnswerAssets(item, idx)" class="answer-assets">
                <article
                  v-for="card in item.multimodalCards"
                  :key="`${card.resource_type}-${card.resource_id}-${card.title}`"
                  class="asset-card evidence-card"
                >
                  <div class="asset-title">
                    <component :is="getCardIcon(card)" />
                    {{ getCardLabel(card) }}
                  </div>
                  <strong>{{ card.title }}</strong>
                  <div
                    v-if="card.preview_format === 'markdown' || card.preview_format === 'outline'"
                    class="asset-preview markdown-preview"
                    v-html="renderMarkdown(getCardPreview(card))"
                  ></div>
                  <pre v-else-if="card.preview_format === 'code'" class="asset-preview code-preview">{{ getCardPreview(card) }}</pre>
                  <p v-else class="asset-preview">{{ getCardPreview(card) }}</p>
                  <div class="asset-meta">
                    <span>{{ modalityLabels[card.modality] || card.modality }}</span>
                    <span v-if="card.quality_score">质量 {{ card.quality_score }} 分</span>
                    <span v-else-if="card.score">相关度 {{ (card.score * 100).toFixed(0) }}%</span>
                  </div>
                  <a
                    v-if="card.url"
                    class="asset-link"
                    :href="card.url"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    {{ card.action_label || "打开资源" }}
                  </a>
                  <button type="button" @click="useSuggestedPrompt(`请结合资源《${card.title}》继续用追问引导我理解`)">
                    结合此资源追问
                  </button>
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
            placeholder="输入问题，也可以上传截图、语音、视频或代码文件..."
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
            :disabled="!inputText.trim() && pendingAttachments.length === 0"
            @click="sendMessage"
          >
            <SendOutlined />
          </a-button>
          <a-button v-else danger shape="circle" size="small" @click="stopStreaming">
            <CloseOutlined />
          </a-button>
        </footer>
        <div v-if="pendingAttachments.length" class="pending-attachments">
          <button
            v-for="(attachment, index) in pendingAttachments"
            :key="`${attachment.name}-${attachment.size}`"
            type="button"
            @click="removeAttachment(index)"
          >
            {{ attachment.name }} · {{ modalityLabels[attachment.modality || 'file'] || attachment.modality || '文件' }} ×
          </button>
        </div>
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

.sr-only-file {
  position: absolute;
  width: 1px;
  height: 1px;
  opacity: 0;
  pointer-events: none;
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

.input-attachments,
.pending-attachments {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}

.tutor-image-tools {
  margin-top: 8px;
  display: flex;
  justify-content: flex-start;
}

.tutor-image-tools button {
  height: 30px;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 0 11px;
  border: 1px solid #cfe3d8;
  border-radius: 6px;
  color: #176a47;
  background: #f5fbf7;
  font-size: 12px;
  cursor: pointer;
}

.tutor-image-tools button:disabled {
  color: #8aa094;
  cursor: not-allowed;
  background: #f3f6f4;
}

.generated-images {
  margin-top: 10px;
  display: grid;
  gap: 9px;
}

.generated-images figure {
  margin: 0;
  overflow: hidden;
  border: 1px solid #dce9e2;
  border-radius: 6px;
  background: #f9fcfa;
}

.generated-images img {
  display: block;
  width: 100%;
  aspect-ratio: 16 / 9;
  object-fit: cover;
  background: #edf3ef;
}

.generated-images figcaption {
  padding: 6px 8px;
  color: #66736c;
  font-size: 11px;
  line-height: 1.4;
}

.input-attachments span,
.pending-attachments button {
  min-height: 24px;
  padding: 3px 8px;
  border: 1px solid #cfe4d8;
  border-radius: 5px;
  color: #245f43;
  background: #edf8f1;
  font-size: 12px;
  line-height: 1.35;
}

.pending-attachments {
  margin-top: 0;
  padding: 0 14px 10px;
  border-top: 1px solid #e4ebe7;
  background: #fff;
}

.pending-attachments button {
  cursor: pointer;
}

.guidance-panel {
  margin-top: 10px;
  padding: 10px;
  border: 1px solid #d8e8df;
  border-radius: 6px;
  background: #f7fbf8;
}

.guidance-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  color: #244236;
  font-size: 12px;
  font-weight: 800;
}

.guidance-head strong {
  flex-shrink: 0;
  padding: 2px 7px;
  border-radius: 5px;
  color: #176a47;
  background: #e3f4eb;
  font-size: 11px;
}

.guidance-steps {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  margin-top: 9px;
}

.guidance-step {
  min-width: 0;
  padding: 8px;
  border: 1px solid #e3eee8;
  border-radius: 5px;
  background: #fff;
}

.guidance-step span {
  display: block;
  margin-bottom: 4px;
  color: #183127;
  font-size: 12px;
  font-weight: 800;
}

.guidance-step p {
  margin: 0;
  color: #5c6d63;
  font-size: 12px;
  line-height: 1.45;
}

.socratic-prompts {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 9px;
}

.socratic-prompts button {
  min-height: 28px;
  padding: 4px 8px;
  border: 1px solid #c9e3d4;
  border-radius: 5px;
  color: #176a47;
  background: #fff;
  font: inherit;
  font-size: 12px;
  line-height: 1.35;
  cursor: pointer;
}

.case-evidence {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 10px;
  margin-top: 9px;
  padding-top: 8px;
  border-top: 1px dashed #d6e8de;
  color: #49675a;
  font-size: 12px;
}

.case-evidence small {
  color: #748178;
}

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

.asset-preview {
  margin: 0;
  color: #5c6d63;
  font-size: 12px;
  line-height: 1.5;
}

.markdown-preview :deep(p) {
  margin: 0 0 5px;
}

.markdown-preview :deep(h1),
.markdown-preview :deep(h2),
.markdown-preview :deep(h3) {
  margin: 0 0 5px;
  color: #183127;
  font-size: 12px;
  line-height: 1.35;
}

.markdown-preview :deep(ul),
.markdown-preview :deep(ol) {
  margin: 4px 0;
  padding-left: 16px;
}

.code-preview {
  max-height: 92px;
  overflow: auto;
  padding: 8px;
  border-radius: 5px;
  color: #dce9e1;
  background: #17261e;
  font-size: 11px;
  line-height: 1.45;
  white-space: pre;
}

.evidence-card strong {
  display: block;
  margin-bottom: 6px;
  color: #17211c;
  font-size: 12px;
  line-height: 1.35;
}

.asset-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 9px;
}

.asset-meta span {
  padding: 2px 6px;
  border-radius: 4px;
  color: #4d6458;
  background: #edf5f0;
  font-size: 11px;
  line-height: 1.35;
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

.asset-link,
.evidence-card button,
.action-card button {
  margin-top: 10px;
  height: 28px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0 12px;
  border: 0;
  border-radius: 5px;
  color: #177149;
  background: #dff4e8;
  font: inherit;
  font-size: 12px;
  font-weight: 700;
  line-height: 28px;
  text-decoration: none;
  cursor: pointer;
}

.asset-link {
  margin-right: 6px;
  color: #fff;
  background: #176a47;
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
  .guidance-steps { grid-template-columns: 1fr; }
  .question-tools button { flex: 1 1 30%; }
  .tutor-context { max-width: 210px; }
}

@media (max-width: 520px) {
  .tutor-panel { border-radius: 0; }
  .mode-pill { display: none; }
  .question-tools button { flex-basis: 45%; }
}
</style>
