<script setup lang="ts">
defineOptions({ name: "ProfileChatView" });

import { ref, reactive, nextTick, onMounted, onBeforeUnmount, watch, computed } from "vue";
import { message, Modal } from "ant-design-vue";
import { useRouter } from "vue-router";
import {
  PlusOutlined,
  DeleteOutlined,
  EditOutlined,
  MessageOutlined,
  UserOutlined,
  RobotOutlined,
  CheckCircleFilled,
  ArrowUpOutlined,
  BookOutlined,
  TrophyOutlined,
  BulbOutlined,
  RocketOutlined,
  LoadingOutlined,
  FileTextOutlined,
  FormOutlined,
  ApartmentOutlined,
  CodeOutlined,
  VideoCameraOutlined,
  AuditOutlined,
  ToolOutlined,
  BarChartOutlined,
  CustomerServiceOutlined,
  CloseCircleFilled,
  SyncOutlined,
} from "@ant-design/icons-vue";
import { useAuthStore } from "@/stores/auth";
import { useProfileStore } from "@/stores/profile";
import { useChatStore, type ConversationItem } from "@/stores/chat";
import { useAgentStore } from "@/stores/agents";
import { streamChat, type ProfileData } from "@/api/chat";
import { createTypewriter, type Typewriter } from "@/utils/typewriter";

const authStore = useAuthStore();
const profileStore = useProfileStore();
const chatStore = useChatStore();
const agentStore = useAgentStore();
const router = useRouter();

const inputText = ref("");
const inputFocused = ref(false);
const streaming = ref(false);

// 打字动画：流式中且最后一条 AI 消息还没内容
const showTyping = computed(() => {
  if (!streaming.value) return false;
  const msgs = displayMessages.value;
  const last = msgs[msgs.length - 1];
  return last?.role === "assistant" && !last.content;
});

function handleKeydown(e: KeyboardEvent) {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendMessage();
  }
}
const chatDone = ref(false);
const chatContainer = ref<HTMLElement | null>(null);
const currentController = ref<AbortController | null>(null);

// 格式化时间
function formatTime(dateStr: string | null): string {
  if (!dateStr) {
    const now = new Date();
    return `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
  }
  const d = new Date(dateStr);
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

// 画像维度关键词检测
const dimensionKeywords: Record<string, string[]> = {
  major: ["专业", "学科", "领域", "方向"],
  grade: ["年级", "大一", "大二", "大三", "大四", "研一", "研二", "研三"],
  knowledge_base: ["基础", "编程", "数学", "统计", "概率", "线性代数", "微积分"],
  learning_goal: ["目标", "考研", "就业", "兴趣", "深入", "入门", "掌握"],
  learning_pace: ["节奏", "速度", "快", "慢", "时间", "安排", "每天", "每周"],
  cognitive_style: ["风格", "实践", "理论", "例子", "动手", "阅读", "视频"],
  weak_points: ["薄弱", "难点", "困难", "不会", "不懂", "挑战", "弱"],
  resource_preference: ["资源", "视频", "文档", "书籍", "代码", "练习", "偏好"],
};

function detectDimensions(text: string) {
  for (const [key, keywords] of Object.entries(dimensionKeywords)) {
    const dim = profileDimensions.value.find(d => d.key === key);
    if (dim && !dim.collected) {
      if (keywords.some(kw => text.includes(kw))) {
        dim.collected = true;
      }
    }
  }
}

// 画像采集维度进度
const profileDimensions = ref([
  { key: "major", label: "专业背景", icon: BookOutlined, collected: false },
  { key: "grade", label: "年级信息", icon: TrophyOutlined, collected: false },
  { key: "knowledge_base", label: "知识基础", icon: BulbOutlined, collected: false },
  { key: "learning_goal", label: "学习目标", icon: RocketOutlined, collected: false },
  { key: "learning_pace", label: "学习节奏", icon: LoadingOutlined, collected: false },
  { key: "cognitive_style", label: "认知风格", icon: BulbOutlined, collected: false },
  { key: "weak_points", label: "薄弱环节", icon: BookOutlined, collected: false },
  { key: "resource_preference", label: "资源偏好", icon: RocketOutlined, collected: false },
]);

const collectedCount = computed(() => profileDimensions.value.filter(d => d.collected).length);
const progressPercent = computed(() => Math.round((collectedCount.value / profileDimensions.value.length) * 100));

// Agent 图标映射
const iconMap: Record<string, unknown> = {
  "deployment-unit": RobotOutlined,
  "file-text": FileTextOutlined,
  form: FormOutlined,
  apartment: ApartmentOutlined,
  code: CodeOutlined,
  "video-camera": VideoCameraOutlined,
  audit: AuditOutlined,
  tool: ToolOutlined,
  "bar-chart": BarChartOutlined,
  "customer-service": CustomerServiceOutlined,
};

function getAgentIcon(icon: string) {
  return iconMap[icon] || RobotOutlined;
}

// 按 pipeline_order 排序的 agent 列表
const sortedAgents = computed(() => {
  return Array.from(agentStore.agents.values())
    .sort((a, b) => a.pipeline_order - b.pipeline_order);
});

// 内联对话气泡（未持久化到后端的临时展示）
const localBubbles = ref<{ role: string; content: string }[]>([]);

const displayMessages = computed(() => {
  const base = chatStore.messages.length > 0
    ? chatStore.messages.map(m => ({ ...m }))
    : [];
  const locals = localBubbles.value.map((b, i) => ({
    id: `local-${i}`,
    role: b.role,
    content: b.content,
    created_at: null as string | null,
  }));
  return [...base, ...locals];
});

function scrollToBottom() {
  nextTick(() => {
    if (chatContainer.value) {
      chatContainer.value.scrollTop = chatContainer.value.scrollHeight;
    }
  });
}

watch(() => chatStore.messages.length, () => {
  if (chatStore.messages.length > 0) {
    localBubbles.value = [];
  }
  scrollToBottom();
});
watch(localBubbles, () => scrollToBottom(), { deep: true });

onMounted(async () => {
  if (!authStore.user) await authStore.fetchUser();
  if (!authStore.user) {
    router.push("/login");
    return;
  }

  await chatStore.fetchConversations();

  if (chatStore.conversations.length > 0) {
    await chatStore.loadConversation(chatStore.conversations[0].id);
  } else {
    const newId = await chatStore.createConversation();
    if (newId) {
      await chatStore.loadConversation(newId);
    }
  }
  scrollToBottom();

  // 连接 Agent SSE
  agentStore.init();
});

onBeforeUnmount(() => {
  cancelTyping();
  agentStore.destroy();
});

let currentTypewriter: Typewriter | null = null;

function cancelTyping() {
  currentTypewriter?.cancel();
  currentTypewriter = null;
}

/** 发送消息 */
async function sendMessage() {
  const text = inputText.value.trim();
  if (!text || streaming.value || chatDone.value) return;

  inputText.value = "";

  const userBubble = { role: "user", content: text };
  localBubbles.value.push(userBubble);

  const aiBubble = reactive({ role: "assistant", content: "" });
  localBubbles.value.push(aiBubble);
  streaming.value = true;
  scrollToBottom();

  const typewriter = createTypewriter((char) => {
    aiBubble.content += char;
    detectDimensions(aiBubble.content);
    scrollToBottom();
  });
  currentTypewriter = typewriter;

  const history = displayMessages.value
    .filter((m) => m.role === "user" || m.role === "assistant")
    .slice(0, -1)
    .map((m) => ({ role: m.role, content: m.content }));

  const controller = streamChat(
    {
      message: text,
      history,
      conversationId: chatStore.currentConversationId,
    },
    {
      onToken(token: string) {
        typewriter.push(token);
      },
      onDone(text: string) {
        if (!aiBubble.content && typewriter.pending === 0) {
          typewriter.push(text);
        }
        typewriter.finish(() => {
          detectDimensions(aiBubble.content);
          streaming.value = false;
          currentTypewriter = null;
          if (chatStore.currentConversationId) {
            chatStore.loadConversation(chatStore.currentConversationId);
          }
        });
      },
      onStatus(text: string) {
        localBubbles.value.push({ role: "assistant", content: text });
      },
      onProfile(data: ProfileData) {
        profileStore.setProfile(data);
        chatDone.value = true;
        profileDimensions.value.forEach(d => d.collected = true);
        localBubbles.value.push({
          role: "assistant",
          content: "🎉 学习画像已生成！点击下方查看你的专属学习画像。",
        });
        if (chatStore.currentConversationId) {
          chatStore.updateConversationInfo(chatStore.currentConversationId, { status: "profile_generated" });
        }
      },
      onConversationId(id: number) {
        chatStore.setCurrentConversation(id);
        chatStore.fetchConversations();
      },
      onError(err: string) {
        cancelTyping();
        message.error(err);
        streaming.value = false;
      },
    }
  );

  currentController.value = controller;
}

/** 点击对话列表项 */
async function selectConversation(conv: ConversationItem) {
  if (streaming.value) {
    currentController.value?.abort();
    cancelTyping();
    streaming.value = false;
  }
  chatDone.value = false;
  localBubbles.value = [];
  await chatStore.loadConversation(conv.id);
  scrollToBottom();
}

/** 新建对话 */
async function handleNewConversation() {
  if (streaming.value) {
    currentController.value?.abort();
    cancelTyping();
    streaming.value = false;
  }
  chatDone.value = false;
  localBubbles.value = [];
  profileDimensions.value.forEach(d => d.collected = false);
  chatStore.setCurrentConversation(null);
  const newId = await chatStore.createConversation();
  if (newId) {
    await chatStore.loadConversation(newId);
  }
  scrollToBottom();
}

/** 删除对话 */
function handleDeleteConversation(conv: ConversationItem, e: Event) {
  e.stopPropagation();
  Modal.confirm({
    title: "确认删除",
    content: `确定要删除对话「${conv.title}」吗？`,
    okText: "删除",
    okType: "danger",
    cancelText: "取消",
    onOk: () => chatStore.deleteConversation(conv.id),
  });
}

/** 重命名对话 */
function handleRenameConversation(conv: ConversationItem, e: Event) {
  e.stopPropagation();
  Modal.confirm({
    title: "重命名对话",
    content: "",
    okText: "确定",
    cancelText: "取消",
    onOk: async () => {
      const newTitle = window.prompt("请输入新标题：", conv.title);
      if (newTitle?.trim() && newTitle.trim() !== conv.title) {
        const client = (await import("@/api/client")).default;
        await client.patch(`/api/chat/conversations/${conv.id}`, { title: newTitle.trim() });
        chatStore.updateConversationInfo(conv.id, { title: newTitle.trim() });
      }
    },
  });
}

function goToProfile() {
  router.push("/profile/card");
}

function agentStatusLabel(status: string) {
  switch (status) {
    case "running": return "运行中";
    case "done": return "已完成";
    case "error": return "错误";
    default: return "空闲";
  }
}

function agentStatusColor(status: string) {
  switch (status) {
    case "running": return "processing";
    case "done": return "success";
    case "error": return "error";
    default: return "default";
  }
}
</script>

<template>
  <div class="chat-root">
    <!-- ═══════ 对话列表区 ═══════ -->
    <aside class="panel panel-list">
      <div class="panel-header">
        <a-button type="primary" block size="small" @click="handleNewConversation" :disabled="streaming">
          <PlusOutlined /> 新对话
        </a-button>
      </div>

      <div class="conv-scroll">
        <div v-if="chatStore.loadingConversations" class="panel-loading">
          <a-spin size="small" />
        </div>

        <div
          v-for="conv in chatStore.conversations"
          :key="conv.id"
          class="conv-item"
          :class="{ active: conv.id === chatStore.currentConversationId }"
          @click="selectConversation(conv)"
        >
          <div class="conv-icon">
            <MessageOutlined />
          </div>
          <div class="conv-info">
            <div class="conv-title">{{ conv.title }}</div>
            <div class="conv-meta">
              <span>{{ conv.updated_at ? new Date(conv.updated_at).toLocaleDateString() : '' }}</span>
              <span>{{ conv.message_count }} 条</span>
            </div>
          </div>
          <CheckCircleFilled v-if="conv.status === 'profile_generated'" class="conv-done" />
          <div class="conv-actions">
            <a-button type="text" size="small" @click="(e: Event) => handleRenameConversation(conv, e)">
              <EditOutlined />
            </a-button>
            <a-button type="text" size="small" danger @click="(e: Event) => handleDeleteConversation(conv, e)">
              <DeleteOutlined />
            </a-button>
          </div>
        </div>

        <div v-if="!chatStore.loadingConversations && chatStore.conversations.length === 0" class="panel-empty">
          <MessageOutlined style="font-size: 28px; color: #d9d9d9; margin-bottom: 8px;" />
          <span>暂无对话</span>
        </div>
      </div>
    </aside>

    <!-- ═══════ 对话详情区 ═══════ -->
    <main class="panel panel-chat">
      <!-- 消息列表 -->
      <div ref="chatContainer" class="msg-list">
        <div class="msg-inner">
          <template v-for="(item, idx) in displayMessages" :key="idx">
            <div
              v-if="item.role === 'user' || item.content"
              :class="['msg', item.role === 'assistant' ? 'msg-ai' : 'msg-me']"
            >
              <div v-if="item.role === 'assistant'" class="msg-avatar">
                <RobotOutlined />
              </div>
              <div class="msg-content">
                <div class="msg-bubble">{{ item.content }}</div>
                <div class="msg-time" :class="{ 'time-right': item.role === 'user' }">{{ formatTime(item.created_at) }}</div>
              </div>
              <div v-if="item.role === 'user'" class="msg-avatar user-avatar">
                <UserOutlined />
              </div>
            </div>
          </template>

          <!-- 打字动画 -->
          <div v-if="showTyping" class="msg msg-ai">
            <div class="msg-avatar">
              <RobotOutlined />
            </div>
            <div class="typing-indicator">
              <span class="dot" /><span class="dot" /><span class="dot" />
            </div>
          </div>

          <!-- 画像完成卡片 -->
          <div v-if="chatDone" class="profile-done-card">
            <div class="done-icon">
              <CheckCircleFilled />
            </div>
            <h3>学习画像采集完成</h3>
            <p>AI 导师已充分了解你的学习背景，可以查看并确认你的学习画像。</p>
            <a-button type="primary" size="large" @click="goToProfile">
              查看学习画像
            </a-button>
          </div>
        </div>
      </div>

      <!-- 输入区 -->
      <div class="input-bar" v-if="!chatDone">
        <div class="input-wrapper" :class="{ focused: inputFocused }">
          <a-textarea
            v-model:value="inputText"
            :disabled="streaming"
            placeholder="输入你的回答..."
            :rows="1"
            :auto-size="{ minRows: 2, maxRows: 6 }"
            class="input-field"
            @focus="inputFocused = true"
            @blur="inputFocused = false"
            @keydown="handleKeydown"
          />
          <div class="input-footer">
            <span class="input-hint">Enter 发送，Shift+Enter 换行</span>
            <a-button
              type="primary"
              shape="circle"
              size="small"
              :loading="streaming"
              :disabled="!inputText.trim()"
              @click="sendMessage"
              class="send-btn"
              :class="{ active: inputText.trim() && !streaming }"
            >
              <ArrowUpOutlined style="font-size: 14px;" />
            </a-button>
          </div>
        </div>
      </div>
    </main>

    <!-- ═══════ Agent 工作流区 ═══════ -->
    <aside class="panel panel-workflow">
      <div class="wf-header">
        <span class="wf-title">Agent 工作流</span>
        <div class="wf-conn">
          <span class="conn-dot" :class="agentStore.connectionStatus" />
          <span class="conn-label">{{ agentStore.connectionStatus === 'connected' ? '已连接' : agentStore.connectionStatus === 'connecting' ? '连接中' : '未连接' }}</span>
        </div>
      </div>

      <!-- Agent 列表 -->
      <div class="agent-list">
        <div v-if="sortedAgents.length === 0" class="panel-empty" style="padding: 24px 12px;">
          <RobotOutlined style="font-size: 24px; color: #d9d9d9; margin-bottom: 6px;" />
          <span style="font-size: 12px;">等待 Agent 就绪...</span>
        </div>

        <div
          v-for="agent in sortedAgents"
          :key="agent.agent_id"
          class="agent-row"
          :class="[`st-${agent.status}`]"
        >
          <div class="agent-icon" :class="[`st-${agent.status}`]">
            <component :is="getAgentIcon(agent.icon)" />
          </div>
          <div class="agent-info">
            <div class="agent-name">{{ agent.name }}</div>
            <div v-if="agent.message" class="agent-msg">{{ agent.message }}</div>
            <div v-if="agent.status === 'running' && agent.percent != null" class="agent-progress">
              <a-progress :percent="agent.percent" :show-info="false" size="small" :stroke-color="'#2d8c5e'" />
            </div>
          </div>
          <a-tag :color="agentStatusColor(agent.status)" size="small" class="agent-tag">
            {{ agentStatusLabel(agent.status) }}
          </a-tag>
        </div>
      </div>

      <!-- 采集进度 -->
      <div class="wf-section">
        <div class="wf-section-title">
          <span>画像维度采集</span>
          <span class="wf-progress-text">{{ collectedCount }}/{{ profileDimensions.length }}</span>
        </div>
        <a-progress
          :percent="progressPercent"
          :show-info="false"
          :stroke-color="{ '0%': '#2d8c5e', '100%': '#4db380' }"
          size="small"
          style="margin-bottom: 10px;"
        />
        <div class="dim-grid">
          <div
            v-for="dim in profileDimensions"
            :key="dim.key"
            class="dim-item"
            :class="{ collected: dim.collected }"
          >
            <component :is="dim.icon" class="dim-icon" />
            <span class="dim-label">{{ dim.label }}</span>
            <CheckCircleFilled v-if="dim.collected" class="dim-check" />
          </div>
        </div>
      </div>
    </aside>
  </div>
</template>

<style scoped>
/* ═══════ 整体三栏布局 ═══════ */
.chat-root {
  height: 100%;
  display: grid;
  grid-template-columns: 220px 1fr 300px;
  gap: 14px;
  padding: 14px;
  background: var(--color-bg-page);
  overflow: hidden;
  box-sizing: border-box;
}

/* ═══════ 面板通用 ═══════ */
.panel {
  background: var(--color-bg-card);
  border: 1px solid var(--color-border-light);
  border-radius: 10px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.panel-header {
  padding: 12px;
  border-bottom: 1px solid var(--color-border-light);
  flex-shrink: 0;
}

.panel-loading {
  display: flex;
  justify-content: center;
  padding: 32px 0;
}

.panel-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 32px 12px;
  color: var(--color-text-muted);
  font-size: var(--text-sm);
}

/* ═══════ 左栏：对话列表 ═══════ */
.panel-list {
  min-width: 0;
}

.conv-scroll {
  flex: 1;
  overflow-y: auto;
  padding: 6px;
}

.conv-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  border-radius: 8px;
  cursor: pointer;
  transition: all var(--transition-fast);
  position: relative;
  margin-bottom: 2px;
}
.conv-item:hover {
  background: var(--color-bg-hover);
}
.conv-item.active {
  background: var(--color-primary-50);
}
.conv-item:hover .conv-actions {
  opacity: 1;
}

.conv-icon {
  width: 32px;
  height: 32px;
  border-radius: 8px;
  background: var(--color-primary-50);
  color: var(--color-primary-500);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  font-size: 13px;
}
.conv-item.active .conv-icon {
  background: var(--color-primary-100);
}

.conv-info {
  flex: 1;
  min-width: 0;
}

.conv-title {
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.conv-meta {
  display: flex;
  gap: 6px;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  margin-top: 1px;
}

.conv-done {
  color: var(--color-success);
  font-size: 13px;
  flex-shrink: 0;
}

.conv-actions {
  display: flex;
  opacity: 0;
  transition: opacity var(--transition-fast);
  position: absolute;
  right: 6px;
  top: 50%;
  transform: translateY(-50%);
  background: var(--color-bg-card);
  border-radius: 6px;
  box-shadow: var(--shadow-sm);
}

/* ═══════ 中栏：对话详情 ═══════ */
.panel-chat {
  min-width: 0;
}

.msg-list {
  flex: 1;
  overflow-y: auto;
  padding: 20px 0;
}

.msg-inner {
  padding: 0 20px;
}

.msg {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin-bottom: 16px;
}
.msg-me {
  justify-content: flex-end;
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
  background: var(--color-primary-50);
  color: var(--color-primary-500);
}
.user-avatar {
  background: var(--color-primary-500);
  color: #fff;
}

.msg-bubble {
  padding: 10px 16px;
  border-radius: 12px;
  font-size: var(--text-base);
  line-height: 1.7;
  white-space: pre-wrap;
  word-break: break-word;
}

.msg-ai .msg-bubble {
  background: #f5f6f7;
  color: var(--color-text-primary);
  border-bottom-left-radius: 4px;
}
.msg-me .msg-bubble {
  background: var(--color-primary-500);
  color: #fff;
  border-bottom-right-radius: 4px;
}

/* 消息内容容器 */
.msg-content {
  display: flex;
  flex-direction: column;
  max-width: 75%;
}
.msg-me .msg-content {
  align-items: flex-end;
}

.msg-time {
  font-size: 11px;
  color: var(--color-text-muted);
  margin-top: 4px;
  padding: 0 4px;
}
.msg-time.time-right {
  text-align: right;
}

/* 打字动画 */
.typing-indicator {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 14px 18px;
  background: #f5f6f7;
  border-radius: 12px;
  border-bottom-left-radius: 4px;
}

.typing-indicator .dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #b0b0b0;
  animation: dot-bounce 1.4s ease-in-out infinite;
}
.typing-indicator .dot:nth-child(2) {
  animation-delay: 0.2s;
}
.typing-indicator .dot:nth-child(3) {
  animation-delay: 0.4s;
}

@keyframes dot-bounce {
  0%, 60%, 100% { transform: translateY(0); opacity: 0.4; }
  30% { transform: translateY(-6px); opacity: 1; }
}

/* ═══════ 输入区 ═══════ */
.input-bar {
  flex-shrink: 0;
  padding: 12px 16px 16px;
}

.input-wrapper {
  background: #fff;
  border: 1.5px solid var(--color-border);
  border-radius: 12px;
  padding: 12px 14px 8px;
  transition: border-color 0.25s ease, box-shadow 0.25s ease, transform 0.2s ease;
}
.input-wrapper.focused {
  border-color: var(--color-primary-400);
  box-shadow: 0 0 0 3px rgba(45, 140, 94, 0.08), 0 2px 12px rgba(45, 140, 94, 0.06);
  transform: translateY(-1px);
}

.input-field {
  border: none !important;
  background: transparent !important;
  box-shadow: none !important;
  resize: none;
  font-size: var(--text-base);
  font-family: var(--font-sans);
  line-height: 1.6;
  padding: 0;
  min-height: 44px;
}

.input-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 6px;
}

.input-hint {
  font-size: 11px;
  color: var(--color-text-muted);
}

.send-btn {
  flex-shrink: 0;
  width: 34px;
  height: 34px;
  min-width: 34px;
  transition: all 0.2s ease;
}
.send-btn.active {
  transform: scale(1.05);
  box-shadow: 0 2px 8px rgba(45, 140, 94, 0.3);
}
.send-btn.active:hover {
  transform: scale(1.1);
  box-shadow: 0 4px 12px rgba(45, 140, 94, 0.4);
}
.send-btn.active:active {
  transform: scale(0.95);
}

/* ═══════ 画像完成卡片 ═══════ */
.profile-done-card {
  margin-top: 32px;
  text-align: center;
  padding: 28px 20px;
  background: linear-gradient(135deg, var(--color-primary-50), #c8e6d4);
  border-radius: 12px;
}

.done-icon {
  font-size: 44px;
  color: var(--color-success);
  margin-bottom: 10px;
}

.profile-done-card h3 {
  font-size: var(--text-lg);
  margin: 0 0 6px 0;
}

.profile-done-card p {
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  margin: 0 0 16px 0;
}

/* ═══════ 右栏：Agent 工作流 ═══════ */
.panel-workflow {
  min-width: 0;
}

.wf-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 14px;
  border-bottom: 1px solid var(--color-border-light);
  flex-shrink: 0;
}

.wf-title {
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--color-text-primary);
}

.wf-conn {
  display: flex;
  align-items: center;
  gap: 5px;
}

.conn-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #d9d9d9;
}
.conn-dot.connected {
  background: #52c41a;
}
.conn-dot.connecting {
  background: #faad14;
  animation: blink 1s ease-in-out infinite;
}
@keyframes blink {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.3; }
}

.conn-label {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

/* Agent 列表 */
.agent-list {
  flex: 0 1 auto;
  overflow-y: auto;
  padding: 6px;
}

.agent-row {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 8px 10px;
  border-radius: 8px;
  margin-bottom: 2px;
  transition: background var(--transition-fast);
}
.agent-row:hover {
  background: var(--color-bg-hover);
}
.agent-row.st-running {
  background: rgba(45, 140, 94, 0.04);
}

.agent-icon {
  width: 30px;
  height: 30px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  font-size: 14px;
  background: var(--color-bg-hover);
  color: var(--color-text-muted);
  border: 1px solid var(--color-border-light);
}
.agent-icon.st-running {
  background: var(--color-primary-50);
  color: var(--color-primary-500);
  border-color: var(--color-primary-200);
  animation: agent-pulse 1.5s ease-in-out infinite;
}
.agent-icon.st-done {
  background: var(--color-primary-50);
  color: var(--color-primary-500);
  border-color: var(--color-primary-200);
}
.agent-icon.st-error {
  background: var(--color-error-light);
  color: var(--color-error);
  border-color: #f5c6c2;
}
@keyframes agent-pulse {
  0%, 100% { box-shadow: 0 0 0 0 rgba(45, 140, 94, 0.3); }
  50% { box-shadow: 0 0 0 5px rgba(45, 140, 94, 0); }
}

.agent-info {
  flex: 1;
  min-width: 0;
}

.agent-name {
  font-size: var(--text-xs);
  font-weight: 500;
  color: var(--color-text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.agent-msg {
  font-size: 11px;
  color: var(--color-text-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  margin-top: 1px;
}

.agent-progress {
  margin-top: 4px;
}
.agent-progress :deep(.ant-progress-bg) {
  height: 3px !important;
}

.agent-tag {
  flex-shrink: 0;
  font-size: 11px;
  line-height: 18px;
  margin: 0;
}

/* 采集维度 */
.wf-section {
  padding: 8px 14px 12px;
  border-top: 1px solid var(--color-border-light);
  flex-shrink: 0;
}

.wf-section-title {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--color-text-primary);
  margin-bottom: 6px;
}

.wf-progress-text {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  font-weight: 400;
}

.dim-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4px;
}

.dim-item {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 4px 6px;
  border-radius: 5px;
  background: var(--color-bg-hover);
  transition: all var(--transition-fast);
}

.dim-item.collected {
  background: var(--color-primary-50);
}

.dim-icon {
  font-size: 11px;
  color: var(--color-text-muted);
}
.dim-item.collected .dim-icon {
  color: var(--color-primary-500);
}

.dim-label {
  flex: 1;
  font-size: 11px;
  color: var(--color-text-secondary);
  white-space: nowrap;
}
.dim-item.collected .dim-label {
  color: var(--color-text-primary);
  font-weight: 500;
}

.dim-check {
  font-size: 10px;
  color: var(--color-success);
}
</style>
