<script setup lang="ts">
defineOptions({ name: "TutorView" });

import { ref, nextTick, onMounted, onBeforeUnmount, watch, computed } from "vue";
import { message } from "ant-design-vue";
import { useAuthStore } from "@/stores/auth";
import { renderMarkdown } from "@/utils/markdown";
import { streamTutorChat, getConversations, type ConversationItem, type TutorAttachment } from "@/api/tutor";
import { buildTutorAttachmentFromFile } from "@/lib/tutorAttachments";
import { getCurrentPath, type PathNode } from "@/api/path";
import { listCourses, type CourseItem } from "@/api/courses";
import { BookOutlined, UploadOutlined } from "@ant-design/icons-vue";

const authStore = useAuthStore();

// 课程选择
const courses = ref<CourseItem[]>([]);
const selectedCourseId = ref(0);

interface ChatMsg {
  role: string;
  content: string;
  sources?: { chunk_id: number; content: string; score: number }[];
  attachments?: TutorAttachment[];
}

const chatList = ref<ChatMsg[]>([]);
const inputText = ref("");
const pendingAttachments = ref<TutorAttachment[]>([]);
const fileInputRef = ref<HTMLInputElement | null>(null);
const streaming = ref(false);
const chatContainer = ref<HTMLElement | null>(null);
const history = ref<{ role: string; content: string }[]>([]);

const currentNodes = ref<PathNode[]>([]);
const selectedNodeId = ref<number | null>(null);
const showSources = ref<Set<number>>(new Set());
const abortController = ref<AbortController | null>(null);

const selectedNode = computed(() => {
  return currentNodes.value.find((n) => n.id === selectedNodeId.value) || null;
});

const quickQuestions = [
  "请解释一下这个概念",
  "能给我举个例子吗？",
  "这个概念和其他知识点有什么关联？",
  "学习这个知识点需要什么前置知识？",
  "这个知识点在实际中怎么应用？",
];

function scrollToBottom() {
  nextTick(() => {
    if (chatContainer.value) {
      chatContainer.value.scrollTop = chatContainer.value.scrollHeight;
    }
  });
}

watch(chatList, () => scrollToBottom(), { deep: true });

async function fetchCourseList() {
  try {
    const { data } = await listCourses();
    if (data.code === 0 && data.data) {
      courses.value = data.data;
      if (courses.value.length > 0) {
        selectedCourseId.value = courses.value[0].id;
      }
    }
  } catch { /* ignore */ }
}

async function loadPathForCourse() {
  try {
    const pathRes = await getCurrentPath(selectedCourseId.value);
    if (pathRes.data.code === 0 && pathRes.data.data) {
      currentNodes.value = pathRes.data.data.nodes || [];
    } else {
      currentNodes.value = [];
    }
  } catch {
    currentNodes.value = [];
  }
}

watch(selectedCourseId, () => loadPathForCourse());

onMounted(async () => {
  if (!authStore.user) await authStore.fetchUser();
  if (!authStore.user) return;

  await fetchCourseList();
  await loadPathForCourse();

  // 加载最近对话历史
  try {
    if (!selectedCourseId.value) return;
    const convRes = await getConversations(selectedCourseId.value, null, 20);
    if (convRes.data.code === 0 && convRes.data.data) {
      const convs = convRes.data.data.conversations;
      if (convs.length > 0) {
        for (const c of convs) {
          chatList.value.push({ role: c.role, content: c.content });
          history.value.push({ role: c.role, content: c.content });
        }
        scrollToBottom();
        return;
      }
    }
  } catch {
    // 非关键
  }

  // 默认欢迎消息
  chatList.value.push({
    role: "assistant",
    content:
      "你好！我是你的 AI 学习导师。你可以随时向我提问课程相关的问题，我会基于课程教材为你解答。\n\n你可以选择下方当前学习路径中的一个节点作为上下文，让解答更聚焦于你正在学习的内容。",
  });
  scrollToBottom();
});

onBeforeUnmount(() => {
  abortController.value?.abort();
});

function selectNode(nodeId: number) {
  selectedNodeId.value = nodeId;
}

async function sendMessage() {
  const text = inputText.value.trim();
  if ((!text && pendingAttachments.value.length === 0) || streaming.value) return;
  if (!selectedCourseId.value) {
    message.warning("请先选择课程");
    return;
  }

  const attachments = [...pendingAttachments.value];
  chatList.value.push({ role: "user", content: text || "请根据我上传的附件进行辅导", attachments });
  inputText.value = "";
  pendingAttachments.value = [];
  streaming.value = true;

  const assistantMsg: ChatMsg = { role: "assistant", content: "" };
  chatList.value.push(assistantMsg);
  scrollToBottom();

  abortController.value = streamTutorChat(text || "请根据我上传的附件进行辅导", selectedCourseId.value, selectedNodeId.value, history.value, {
    onToken(token: string) {
      assistantMsg.content += token;
      scrollToBottom();
    },
    onDone(fullText: string) {
      if (!assistantMsg.content) assistantMsg.content = fullText;
      history.value.push({ role: "user", content: text });
      history.value.push({ role: "assistant", content: assistantMsg.content });
      streaming.value = false;
      abortController.value = null;
    },
    onSources(sources: { chunk_id: number; content: string; score: number }[]) {
      assistantMsg.sources = sources;
    },
    onError(err: string) {
      message.error(err);
      streaming.value = false;
      abortController.value = null;
      if (!assistantMsg.content) {
        chatList.value.pop();
      }
    },
  }, {
    modalities: Array.from(new Set(["text", ...attachments.map((item) => item.modality || "file")])),
    attachments,
  });
}

function toggleSources(idx: number) {
  if (showSources.value.has(idx)) {
    showSources.value.delete(idx);
  } else {
    showSources.value.add(idx);
  }
}

function useQuickQuestion(q: string) {
  inputText.value = q;
  sendMessage();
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
  const attachments = await Promise.all(files.slice(0, remaining).map((file) => buildTutorAttachmentFromFile(file)));
  pendingAttachments.value = [...pendingAttachments.value, ...attachments];
  message.success(`已添加 ${attachments.length} 个附件`);
}

function removeAttachment(index: number) {
  pendingAttachments.value.splice(index, 1);
}

function attachmentLabel(attachment: TutorAttachment) {
  const labels: Record<string, string> = {
    image: "图片",
    audio: "语音",
    video: "视频",
    code: "代码",
    file: "文件",
  };
  return labels[attachment.modality || "file"] || attachment.modality || "文件";
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendMessage();
  }
}

function stopStreaming() {
  abortController.value?.abort();
  streaming.value = false;
}
</script>

<template>
  <div class="tutor-root">
    <!-- 左侧：节点上下文选择 -->
    <div class="tutor-sidebar">
      <div class="sidebar-header">
        <a-select
          v-model:value="selectedCourseId"
          size="small"
          style="width:100%;margin-bottom:8px;"
        >
          <a-select-option v-for="c in courses" :key="c.id" :value="c.id">
            <BookOutlined style="margin-right:4px;" />{{ c.name }}
          </a-select-option>
        </a-select>
        <div>学习上下文</div>
      </div>
      <div class="sidebar-body">
        <div v-if="currentNodes.length === 0" class="sidebar-empty">
          暂无学习路径，<br />去学习页面生成路径后，可以在这里选择当前学习节点作为辅导上下文。
        </div>
        <div
          v-for="node in currentNodes"
          :key="node.id"
          :class="['node-item', { active: selectedNodeId === node.id }]"
          @click="selectNode(node.id)"
        >
          <div class="node-name">{{ node.knowledge_node_name }}</div>
          <a-tag v-if="node.category" size="small" color="blue">{{ node.category }}</a-tag>
          <a-tag v-if="node.status === 'active'" size="small" color="green">当前学习</a-tag>
        </div>
      </div>
      <div class="sidebar-quick">
        <div class="quick-title">快捷提问</div>
        <div
          v-for="q in quickQuestions"
          :key="q"
          class="quick-item"
          @click="useQuickQuestion(q)"
        >
          {{ q }}
        </div>
      </div>
    </div>

    <!-- 右侧：聊天区 -->
    <div class="tutor-chat">
      <div class="chat-header">
        <span>AI 辅导对话</span>
        <a-tag v-if="selectedNode" color="purple">
          上下文：{{ selectedNode.knowledge_node_name }}
        </a-tag>
        <a-tag v-else>全局模式</a-tag>
      </div>

      <div ref="chatContainer" class="msg-list">
        <div class="msg-inner">
          <div
            v-for="(item, idx) in chatList"
            :key="idx"
            :class="['msg', item.role === 'assistant' ? 'msg-ai' : 'msg-me']"
          >
            <div class="msg-bubble">
              <div v-if="item.role === 'assistant'" v-html="renderMarkdown(item.content)"></div>
              <div v-else>{{ item.content }}</div>
              <div v-if="item.role !== 'assistant' && item.attachments?.length" class="input-attachments">
                <span v-for="attachment in item.attachments" :key="`${attachment.name}-${attachment.size}`">
                  {{ attachment.name }} · {{ attachmentLabel(attachment) }}
                </span>
              </div>

              <!-- 引用来源 -->
              <div v-if="item.sources && item.sources.length > 0" class="sources-area">
                <a-button type="link" size="small" @click="toggleSources(idx)">
                  {{ showSources.has(idx) ? '收起' : '查看' }}参考资料 ({{ item.sources.length }})
                </a-button>
                <div v-if="showSources.has(idx)" class="sources-list">
                  <div v-for="s in item.sources" :key="s.chunk_id" class="source-item">
                    <div class="source-score">相关度: {{ (s.score * 100).toFixed(0) }}%</div>
                    <div class="source-text">{{ s.content }}</div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- 流式加载指示器 -->
          <div v-if="streaming && chatList.length && chatList[chatList.length - 1].content === ''" class="msg msg-ai">
            <div class="msg-bubble typing-dots">
              <span></span><span></span><span></span>
            </div>
          </div>
        </div>
      </div>

      <!-- 输入区 -->
      <div class="input-bar">
        <div v-if="pendingAttachments.length" class="pending-attachments">
          <button
            v-for="(attachment, index) in pendingAttachments"
            :key="`${attachment.name}-${attachment.size}`"
            type="button"
            @click="removeAttachment(index)"
          >
            {{ attachment.name }} · {{ attachmentLabel(attachment) }} ×
          </button>
        </div>
        <div class="input-row">
          <input
            ref="fileInputRef"
            type="file"
            multiple
            class="sr-only-file"
            accept="image/*,audio/*,video/*,.txt,.md,.markdown,.csv,.json,.yaml,.yml,.log,.py,.js,.ts,.tsx,.vue,.sql,.pdf"
            @change="onAttachmentSelected"
          />
          <a-button size="small" shape="circle" class="attach-btn" @click="fileInputRef?.click()">
            <UploadOutlined />
          </a-button>
          <a-textarea
            v-model:value="inputText"
            :disabled="false"
            placeholder="输入问题，也可以上传截图、语音、视频或代码文件..."
            :rows="1"
            :auto-size="{ minRows: 1, maxRows: 4 }"
            class="input-field"
            @keydown="onKeydown"
          />
          <a-button
            v-if="!streaming"
            type="primary"
            shape="circle"
            size="small"
            :disabled="!inputText.trim() && pendingAttachments.length === 0"
            @click="sendMessage"
            class="send-btn"
          >
            <span style="font-size:14px;line-height:1">↑</span>
          </a-button>
          <a-button
            v-else
            type="primary"
            shape="circle"
            size="small"
            danger
            @click="stopStreaming"
            class="send-btn"
          >
            <span style="font-size:14px;line-height:1">■</span>
          </a-button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tutor-root {
  display: flex;
  height: 100%;
  background: #fff;
  gap: 0;
}

/* 侧边栏 */
.tutor-sidebar {
  width: 260px;
  flex-shrink: 0;
  border-right: 1px solid #f0f0f0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.sidebar-header {
  padding: 16px;
  font-size: 15px;
  font-weight: 600;
  border-bottom: 1px solid #f0f0f0;
}

.sidebar-body {
  flex: 1;
  overflow-y: auto;
  padding: 8px;
}

.sidebar-empty {
  padding: 16px 8px;
  font-size: 12px;
  color: #999;
  line-height: 1.6;
}

.node-item {
  padding: 10px 12px;
  border-radius: 8px;
  cursor: pointer;
  margin-bottom: 4px;
  transition: background 0.15s;
}

.node-item:hover {
  background: #f5f5f5;
}

.node-item.active {
  background: #eef0ff;
  border: 1px solid #667eea;
}

.node-name {
  font-size: 13px;
  font-weight: 500;
  margin-bottom: 4px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sidebar-quick {
  border-top: 1px solid #f0f0f0;
  padding: 12px;
}

.quick-title {
  font-size: 12px;
  font-weight: 600;
  color: #999;
  margin-bottom: 8px;
}

.quick-item {
  font-size: 12px;
  color: #667eea;
  padding: 6px 8px;
  border-radius: 6px;
  cursor: pointer;
  transition: background 0.15s;
}

.quick-item:hover {
  background: #f0f0ff;
}

/* 聊天区 */
.tutor-chat {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.chat-header {
  padding: 12px 24px;
  border-bottom: 1px solid #f0f0f0;
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 15px;
  font-weight: 500;
  flex-shrink: 0;
}

.msg-list {
  flex: 1;
  overflow-y: auto;
  padding: 24px 0;
}

.msg-inner {
  max-width: 800px;
  margin: 0 auto;
  padding: 0 32px;
}

.msg {
  display: flex;
  margin-bottom: 20px;
}

.msg-ai {
  justify-content: flex-start;
}

.msg-me {
  justify-content: flex-end;
}

.msg-bubble {
  max-width: 85%;
  padding: 10px 16px;
  border-radius: 12px;
  font-size: 14px;
  line-height: 1.7;
  word-break: break-word;
}

.msg-ai .msg-bubble {
  background: #f5f5f5;
  color: #1a1a1a;
}

.msg-ai .msg-bubble :deep(p) {
  margin: 0 0 8px;
}

.msg-ai .msg-bubble :deep(pre) {
  background: #1a1a2e;
  color: #e0e0e0;
  padding: 12px;
  border-radius: 6px;
  overflow-x: auto;
  font-size: 13px;
}

.msg-ai .msg-bubble :deep(code) {
  font-size: 13px;
}

.msg-me .msg-bubble {
  background: #667eea;
  color: #fff;
}

.input-attachments,
.pending-attachments {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}

.input-attachments span,
.pending-attachments button {
  min-height: 24px;
  padding: 3px 8px;
  border: 1px solid #d8def8;
  border-radius: 6px;
  color: #4659b5;
  background: #f1f3ff;
  font-size: 12px;
  line-height: 1.35;
}

.pending-attachments {
  max-width: 800px;
  margin: 0 auto 8px;
}

.pending-attachments button {
  cursor: pointer;
}

/* 引用来源 */
.sources-area {
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid #e0e0e0;
}

.sources-list {
  margin-top: 8px;
}

.source-item {
  background: #fafafa;
  border-radius: 6px;
  padding: 8px 10px;
  margin-bottom: 6px;
  font-size: 12px;
}

.source-score {
  color: #667eea;
  font-weight: 500;
  margin-bottom: 4px;
}

.source-text {
  color: #666;
  line-height: 1.5;
  max-height: 60px;
  overflow: hidden;
}

/* 打字动画 */
.typing-dots {
  display: flex;
  gap: 4px;
  padding: 12px 16px;
}

.typing-dots span {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #999;
  animation: typing 1.4s infinite;
}

.typing-dots span:nth-child(2) {
  animation-delay: 0.2s;
}

.typing-dots span:nth-child(3) {
  animation-delay: 0.4s;
}

@keyframes typing {
  0%, 60%, 100% {
    opacity: 0.3;
    transform: scale(1);
  }
  30% {
    opacity: 1;
    transform: scale(1.2);
  }
}

/* 输入区 */
.input-bar {
  flex-shrink: 0;
  padding: 12px 0 20px;
}

.input-row {
  display: flex;
  align-items: flex-end;
  gap: 8px;
  background: #f5f5f5;
  border: 1px solid #e5e5e5;
  border-radius: 12px;
  padding: 6px 6px 6px 16px;
  max-width: 800px;
  margin: 0 auto;
  transition: border-color 0.2s;
}

.sr-only-file {
  position: absolute;
  width: 1px;
  height: 1px;
  opacity: 0;
  pointer-events: none;
}

.attach-btn {
  flex-shrink: 0;
  width: 32px;
  height: 32px;
  min-width: 32px;
}

.input-row:focus-within {
  border-color: #667eea;
  background: #fff;
}

.input-field {
  flex: 1;
  border: none !important;
  background: transparent !important;
  box-shadow: none !important;
  resize: none;
  font-size: 14px;
  line-height: 1.5;
  padding: 2px 0;
}

.send-btn {
  flex-shrink: 0;
  width: 32px;
  height: 32px;
  min-width: 32px;
}
</style>
