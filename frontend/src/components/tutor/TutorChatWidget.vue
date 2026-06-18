<script setup lang="ts">
import { ref, watch, nextTick, onBeforeUnmount } from "vue";
import {
  CustomerServiceOutlined,
  CloseOutlined,
  SendOutlined,
  ReloadOutlined,
  RobotOutlined,
  BulbOutlined,
  QuestionCircleOutlined,
  LinkOutlined,
  ApartmentOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons-vue";
import { message } from "ant-design-vue";
import { streamTutorChat } from "@/api/tutor";
import { renderMarkdown } from "@/utils/markdown";

const props = defineProps<{
  nodeId: number | null;
  nodeName: string;
  courseId?: number;
}>();

// 抽屉
const open = ref(false);

// 聊天
interface ChatMsg {
  role: string;
  content: string;
  sources?: { chunk_id: number; content: string; score: number }[];
}
const chatList = ref<ChatMsg[]>([]);
const inputText = ref("");
const streaming = ref(false);
const chatBodyRef = ref<HTMLElement | null>(null);
const showSources = ref<Set<number>>(new Set());
const history = ref<{ role: string; content: string }[]>([]);
let abortCtrl: AbortController | null = null;

const quickQuestions = [
  { icon: QuestionCircleOutlined, text: "解释一下这个概念", label: "解释概念" },
  { icon: BulbOutlined, text: "能给我举个例子吗？", label: "举个例子" },
  { icon: ApartmentOutlined, text: "这个知识点和其他的有什么关联？", label: "知识关联" },
  { icon: ThunderboltOutlined, text: "这个在实际中怎么应用？", label: "实际应用" },
];

function scrollToBottom() {
  nextTick(() => {
    if (chatBodyRef.value) {
      chatBodyRef.value.scrollTop = chatBodyRef.value.scrollHeight;
    }
  });
}

watch(chatList, () => scrollToBottom(), { deep: true });

function openChat() {
  open.value = true;
  if (chatList.value.length === 0) {
    chatList.value.push({
      role: "assistant",
      content: `你好！我是你的 **AI 学习助手**。\n\n我正在帮你理解 **${props.nodeName || "当前知识点"}**，有任何疑问随时问我！`,
    });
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

async function sendMessage() {
  const text = inputText.value.trim();
  if (!text || streaming.value) return;
  if (!props.courseId) {
    message.error("请先选择课程");
    return;
  }

  chatList.value.push({ role: "user", content: text });
  inputText.value = "";
  streaming.value = true;

  const assistantMsg: ChatMsg = { role: "assistant", content: "" };
  chatList.value.push(assistantMsg);
  scrollToBottom();

  abortCtrl = streamTutorChat(text, props.courseId, props.nodeId, history.value, {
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

onBeforeUnmount(() => {
  abortCtrl?.abort();
});
</script>

<template>
  <!-- 悬浮按钮 -->
  <div class="tutor-fab" :class="{ active: open }" @click="open ? closeChat() : openChat()">
    <CustomerServiceOutlined v-if="!open" class="fab-icon" />
    <CloseOutlined v-else class="fab-icon" />
    <span v-if="!open" class="fab-label">AI 助手</span>
    <span class="fab-pulse" />
  </div>

  <!-- 抽屉面板 -->
  <Teleport to="body">
    <div v-if="open" class="tutor-overlay" @click.self="closeChat">
      <div class="tutor-panel">
        <!-- 头部 -->
        <div class="tutor-header">
          <div class="tutor-header-left">
            <RobotOutlined class="tutor-avatar-icon" />
            <div>
              <div class="tutor-title">AI 学习助手</div>
              <div class="tutor-context">
                上下文：{{ nodeName || "当前知识点" }}
              </div>
            </div>
          </div>
          <a-button type="text" size="small" @click="closeChat">
            <CloseOutlined />
          </a-button>
        </div>

        <!-- 消息区 -->
        <div ref="chatBodyRef" class="tutor-body">
          <div
            v-for="(item, idx) in chatList"
            :key="idx"
            :class="['tutor-msg', item.role === 'assistant' ? 'msg-ai' : 'msg-me']"
          >
            <div class="msg-avatar">
              <RobotOutlined v-if="item.role === 'assistant'" />
              <span v-else style="font-size:12px;">我</span>
            </div>
            <div class="msg-bubble">
              <div v-if="item.role === 'assistant'" class="msg-content" v-html="renderMarkdown(item.content)"></div>
              <div v-else class="msg-content-plain">{{ item.content }}</div>

              <!-- 引用来源 -->
              <div v-if="item.sources && item.sources.length > 0" class="msg-sources">
                <a-button type="link" size="small" @click="toggleSources(idx)">
                  <LinkOutlined /> {{ showSources.has(idx) ? '收起' : '查看' }}参考 ({{ item.sources.length }})
                </a-button>
                <div v-if="showSources.has(idx)" class="sources-panel">
                  <div v-for="s in item.sources" :key="s.chunk_id" class="source-line">
                    相关度 {{ (s.score * 100).toFixed(0) }}%：{{ s.content.slice(0, 120) }}...
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- 打字动画 -->
          <div v-if="streaming && chatList[chatList.length - 1]?.content === ''" class="tutor-msg msg-ai">
            <div class="msg-avatar"><RobotOutlined /></div>
            <div class="msg-bubble typing-dots"><span></span><span></span><span></span></div>
          </div>
        </div>

        <!-- 快捷问题 -->
        <div class="tutor-quick" v-if="chatList.length <= 1">
          <span class="quick-hint">快捷提问：</span>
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

        <!-- 输入区 -->
        <div class="tutor-input-bar">
          <a-textarea
            v-model:value="inputText"
            :disabled="false"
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
          <a-button
            v-else
            danger
            shape="circle"
            size="small"
            @click="stopStreaming"
          >
            <CloseOutlined />
          </a-button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
/* 悬浮按钮 */
.tutor-fab {
  position: fixed;
  bottom: 32px;
  right: 32px;
  height: 48px;
  border-radius: 24px;
  background: linear-gradient(135deg, #2d9b67, #116b43);
  color: #fff;
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 0 18px;
  cursor: pointer;
  box-shadow: 0 5px 18px rgba(22, 134, 83, 0.34);
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  z-index: 1000;
  overflow: hidden;
}

.tutor-fab:hover {
  transform: scale(1.05);
  box-shadow: 0 7px 24px rgba(22, 134, 83, 0.45);
}

.tutor-fab.active {
  background: #ff4d4f;
  box-shadow: 0 4px 16px rgba(255, 77, 79, 0.4);
}

.fab-icon {
  font-size: 20px;
  z-index: 1;
}

.fab-label {
  font-size: 13px;
  font-weight: 500;
  z-index: 1;
  white-space: nowrap;
}

.fab-pulse {
  position: absolute;
  width: 100%;
  height: 100%;
  border-radius: 24px;
  background: rgba(22, 134, 83, 0.22);
  animation: pulse 2s infinite;
}

@keyframes pulse {
  0%, 100% { transform: scale(1); opacity: 0; }
  50% { transform: scale(1.15); opacity: 0.2; }
}

/* 遮罩 */
.tutor-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.15);
  z-index: 2000;
  display: flex;
  justify-content: flex-end;
}

/* 面板 */
.tutor-panel {
  width: 420px;
  max-width: 90vw;
  height: 100vh;
  background: #fff;
  box-shadow: -4px 0 24px rgba(0, 0, 0, 0.12);
  display: flex;
  flex-direction: column;
  animation: slideInRight 0.25s ease-out;
}

@keyframes slideInRight {
  from { transform: translateX(100%); opacity: 0; }
  to { transform: translateX(0); opacity: 1; }
}

/* 头部 */
.tutor-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 16px;
  border-bottom: 1px solid #f0f0f0;
  flex-shrink: 0;
  background: #fafafa;
}

.tutor-header-left {
  display: flex;
  align-items: center;
  gap: 10px;
}

.tutor-avatar-icon {
  font-size: 20px;
  color: #168653;
  background: #eaf6ef;
  padding: 8px;
  border-radius: 10px;
}

.tutor-title {
  font-size: 15px;
  font-weight: 600;
  color: #1a1a1a;
}

.tutor-context {
  font-size: 12px;
  color: #888;
  max-width: 260px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 消息区 */
.tutor-body {
  flex: 1;
  overflow-y: auto;
  padding: 16px;
  background: #f9fafb;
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
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  font-size: 14px;
}

.msg-ai .msg-avatar {
  background: #eaf6ef;
  color: #168653;
}

.msg-me .msg-avatar {
  background: #168653;
  color: #fff;
}

.msg-bubble {
  max-width: 80%;
  padding: 10px 14px;
  border-radius: 14px;
  font-size: 13px;
  line-height: 1.65;
  word-break: break-word;
}

.msg-ai .msg-bubble {
  background: #fff;
  color: #333;
  border: 1px solid #f0f0f0;
  border-top-left-radius: 4px;
}

.msg-me .msg-bubble {
  background: #168653;
  color: #fff;
  border-top-right-radius: 4px;
}

.msg-content :deep(p) { margin: 0 0 6px; }
.msg-content :deep(pre) {
  background: #1e1e1e;
  color: #d4d4d4;
  padding: 8px 10px;
  border-radius: 6px;
  overflow-x: auto;
  font-size: 12px;
  line-height: 1.5;
  margin: 6px 0;
}
.msg-content :deep(code) {
  font-size: 12px;
  background: #f0f0f0;
  padding: 1px 4px;
  border-radius: 3px;
}
.msg-content :deep(pre code) {
  background: transparent;
  padding: 0;
}
.msg-content :deep(ul), .msg-content :deep(ol) { padding-left: 18px; margin: 4px 0; }
.msg-content :deep(li) { margin: 2px 0; }
.msg-content :deep(blockquote) {
  border-left: 3px solid #168653;
  padding-left: 8px;
  margin: 6px 0;
  color: #888;
}

.msg-content-plain {
  white-space: pre-wrap;
}

/* 引用来源 */
.msg-sources {
  margin-top: 6px;
  padding-top: 6px;
  border-top: 1px solid #f0f0f0;
}

.sources-panel {
  margin-top: 4px;
}

.source-line {
  font-size: 11px;
  color: #888;
  padding: 4px 0;
  border-bottom: 1px dashed #f0f0f0;
}

/* 打字动画 */
.typing-dots {
  display: flex;
  gap: 4px;
  padding: 12px 14px;
}
.typing-dots span {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #bbb;
  animation: blink 1.4s infinite;
}
.typing-dots span:nth-child(2) { animation-delay: 0.2s; }
.typing-dots span:nth-child(3) { animation-delay: 0.4s; }
@keyframes blink {
  0%, 60%, 100% { opacity: 0.3; transform: scale(1); }
  30% { opacity: 1; transform: scale(1.2); }
}

/* 快捷提问 */
.tutor-quick {
  padding: 8px 16px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  border-top: 1px solid #f0f0f0;
  flex-shrink: 0;
}

.quick-hint {
  font-size: 11px;
  color: #bbb;
}

/* 输入区 */
.tutor-input-bar {
  padding: 10px 16px 14px;
  display: flex;
  align-items: flex-end;
  gap: 8px;
  border-top: 1px solid #f0f0f0;
  flex-shrink: 0;
  background: #fff;
}

.tutor-input {
  flex: 1;
  border-radius: 10px;
  font-size: 13px;
}
</style>
