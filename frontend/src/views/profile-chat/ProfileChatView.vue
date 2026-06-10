<script setup lang="ts">
defineOptions({ name: "ProfileChatView" });

import { ref, nextTick, onMounted, watch, computed } from "vue";
import { message, Modal } from "ant-design-vue";
import { notifyError } from "@/utils/notify";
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
} from "@ant-design/icons-vue";
import { useAuthStore } from "@/stores/auth";
import { useProfileStore } from "@/stores/profile";
import { useChatStore, type ConversationItem } from "@/stores/chat";
import { streamChat, type ProfileData } from "@/api/chat";

const authStore = useAuthStore();
const profileStore = useProfileStore();
const chatStore = useChatStore();
const router = useRouter();

const inputText = ref("");
const streaming = ref(false);
const chatDone = ref(false);
const chatContainer = ref<HTMLElement | null>(null);
const currentController = ref<AbortController | null>(null);

// 内联对话气泡（未持久化到后端的临时展示，兼容旧的 ProfileChatView 场景）
const localBubbles = ref<{ role: string; content: string }[]>([]);

const displayMessages = computed(() => {
  if (chatStore.messages.length > 0) return chatStore.messages;
  return localBubbles.value.map((b, i) => ({
    id: i,
    role: b.role,
    content: b.content,
    created_at: null,
  }));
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
    localBubbles.value = []; // 已从数据库加载，清除本地临时气泡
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
    // 有历史对话，加载最近一个
    await chatStore.loadConversation(chatStore.conversations[0].id);
  } else {
    // 无对话：创建一个新对话（后端自动附带欢迎语），然后加载
    const newId = await chatStore.createConversation();
    if (newId) {
      await chatStore.loadConversation(newId);
    }
  }
  scrollToBottom();
});

/** 发送消息 */
async function sendMessage() {
  const text = inputText.value.trim();
  if (!text || streaming.value || chatDone.value) return;

  inputText.value = "";
  streaming.value = true;

  // 本地添加用户气泡
  const userBubble = { role: "user", content: text };
  localBubbles.value.push(userBubble);

  // 本地添加 AI 占位
  const aiBubble = { role: "assistant", content: "" };
  localBubbles.value.push(aiBubble);
  scrollToBottom();

  // 构建历史消息
  const history = displayMessages.value
    .filter((m) => m.role === "user" || m.role === "assistant")
    .slice(0, -1) // 去掉刚加的 AI 占位
    .map((m) => ({ role: m.role, content: m.content }));

  const controller = streamChat(
    {
      message: text,
      history,
      conversationId: chatStore.currentConversationId,
    },
    {
      onToken(token: string) {
        aiBubble.content += token;
        scrollToBottom();
      },
      onDone(text: string) {
        if (!aiBubble.content) aiBubble.content = text;
        streaming.value = false;
        // 流式结束后从数据库重新加载，确保消息持久化展示
        if (chatStore.currentConversationId) {
          chatStore.loadConversation(chatStore.currentConversationId);
        }
      },
      onStatus(text: string) {
        localBubbles.value.push({ role: "assistant", content: text });
      },
      onProfile(data: ProfileData) {
        profileStore.setProfile(data);
        chatDone.value = true;
        localBubbles.value.push({
          role: "assistant",
          content: "🎉 学习画像已生成！点击下方查看你的专属学习画像。",
        });
        // 更新对话状态
        if (chatStore.currentConversationId) {
          chatStore.updateConversationInfo(chatStore.currentConversationId, { status: "profile_generated" });
        }
      },
      onConversationId(id: number) {
        chatStore.setCurrentConversation(id);
        // 刷新对话列表
        chatStore.fetchConversations();
      },
      onError(err: string) {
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
    streaming.value = false;
  }
  chatDone.value = false;
  localBubbles.value = [];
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
const renameModalOpen = ref(false);
const renameTarget = ref<ConversationItem | null>(null);
const renameValue = ref("");
const renameLoading = ref(false);

function handleRenameConversation(conv: ConversationItem, e: Event) {
  e.stopPropagation();
  renameTarget.value = conv;
  renameValue.value = conv.title;
  renameModalOpen.value = true;
}

async function confirmRename() {
  if (!renameTarget.value || !renameValue.value.trim()) return;
  renameLoading.value = true;
  try {
    const client = (await import("@/api/client")).default;
    await client.patch(`/api/chat/conversations/${renameTarget.value.id}`, { title: renameValue.value.trim() });
    chatStore.updateConversationInfo(renameTarget.value.id, { title: renameValue.value.trim() });
    renameModalOpen.value = false;
  } catch (err) { notifyError(err, "重命名失败"); } finally { renameLoading.value = false; }
}

function goToProfile() {
  router.push("/profile/card");
}
</script>

<template>
  <div class="chat-root">
    <div class="chat-panel">
      <!-- ═══════ 左侧：对话列表 ═══════ -->
      <div class="chat-sidebar">
        <div class="sidebar-header">
          <a-button type="primary" block @click="handleNewConversation" :disabled="streaming">
            <PlusOutlined /> 新对话
          </a-button>
        </div>

        <div class="conversation-list">
          <div v-if="chatStore.loadingConversations" class="sidebar-loading">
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
                <span class="conv-date">{{ conv.updated_at ? new Date(conv.updated_at).toLocaleDateString() : '' }}</span>
                <span class="conv-count">{{ conv.message_count }} 条消息</span>
              </div>
            </div>
            <div class="conv-status">
              <CheckCircleFilled v-if="conv.status === 'profile_generated'" style="color: var(--color-success); font-size: 14px;" />
            </div>
            <div class="conv-actions">
              <a-button type="text" size="small" @click="(e: Event) => handleRenameConversation(conv, e)">
                <EditOutlined style="font-size: 12px;" />
              </a-button>
              <a-button type="text" size="small" danger @click="(e: Event) => handleDeleteConversation(conv, e)">
                <DeleteOutlined style="font-size: 12px;" />
              </a-button>
            </div>
          </div>

          <div v-if="!chatStore.loadingConversations && chatStore.conversations.length === 0" class="sidebar-empty">
            <MessageOutlined style="font-size: 32px; color: #d9d9d9; margin-bottom: 12px;" />
            <span>暂无对话记录</span>
            <span style="font-size: 12px; color: #bbb;">点击「新对话」开始</span>
          </div>
        </div>
      </div>

      <!-- ═══════ 右侧：对话区 ═══════ -->
      <div class="chat-main">
        <!-- 消息列表 -->
        <div ref="chatContainer" class="msg-list">
          <div class="msg-inner">
            <div
              v-for="(item, idx) in displayMessages"
              :key="idx"
              :class="['msg', item.role === 'assistant' ? 'msg-ai' : 'msg-me']"
            >
              <div v-if="item.role === 'assistant'" class="msg-avatar">
                <RobotOutlined />
              </div>
              <div class="msg-bubble">{{ item.content }}</div>
              <div v-if="item.role === 'user'" class="msg-avatar user-avatar">
                <UserOutlined />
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
          <div class="input-row">
            <a-textarea
              v-model:value="inputText"
              :disabled="streaming"
              placeholder="输入你的回答..."
              :rows="1"
              :auto-size="{ minRows: 1, maxRows: 4 }"
              class="input-field"
              @press-enter="sendMessage"
            />
            <a-button
              type="primary"
              shape="circle"
              size="small"
              :loading="streaming"
              :disabled="!inputText.trim()"
              @click="sendMessage"
              class="send-btn"
            >
              <ArrowUpOutlined style="font-size: 14px;" />
            </a-button>
          </div>
        </div>
      </div>
    </div>

    <!-- 重命名 Modal -->
    <a-modal
      v-model:open="renameModalOpen"
      title="重命名对话"
      :confirm-loading="renameLoading"
      @ok="confirmRename"
    >
      <a-input
        v-model:value="renameValue"
        placeholder="请输入新标题"
        :maxlength="200"
        @keyup.enter="confirmRename"
      />
    </a-modal>
  </div>
</template>

<style scoped>
/* ═══════ 整体布局 ═══════ */
.chat-root {
  height: calc(100vh - 120px);
  margin: -24px;
  overflow: hidden;
}

.chat-panel {
  height: 100%;
  display: flex;
  background: var(--color-bg-card);
  overflow: hidden;
}

/* ═══════ 左侧对话列表 ═══════ */
.chat-sidebar {
  width: 280px;
  flex-shrink: 0;
  border-right: 1px solid var(--color-border);
  display: flex;
  flex-direction: column;
  background: var(--color-bg-hover);
}

.sidebar-header {
  padding: 16px;
  border-bottom: 1px solid var(--color-border);
}

.conversation-list {
  flex: 1;
  overflow-y: auto;
  padding: 8px;
}

.sidebar-loading { display: flex; justify-content: center; padding: 32px 0; }

.sidebar-empty {
  display: flex; flex-direction: column; align-items: center;
  padding: 40px 16px; color: var(--color-text-muted); font-size: var(--text-sm); text-align: center;
}

/* 对话列表项 */
.conv-item {
  display: flex; align-items: center; gap: 10px; padding: 10px 12px;
  border-radius: var(--radius-md); cursor: pointer; transition: all var(--transition-fast);
  position: relative; margin-bottom: 1px;
}
.conv-item:hover { background: var(--color-bg-hover); }
.conv-item.active { background: var(--color-primary-50); }
.conv-item:hover .conv-actions { opacity: 1; }

.conv-icon {
  width: 36px; height: 36px; border-radius: var(--radius-md);
  background: var(--color-primary-50); color: var(--color-primary-500);
  display: flex; align-items: center; justify-content: center;
  flex-shrink: 0; font-size: var(--text-md);
}
.conv-item.active .conv-icon { background: var(--color-primary-100); }

.conv-info { flex: 1; min-width: 0; }
.conv-title {
  font-size: var(--text-sm); font-weight: 500;
  color: var(--color-text-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.conv-meta { display: flex; gap: 8px; font-size: var(--text-xs); color: var(--color-text-muted); margin-top: 2px; }
.conv-status { flex-shrink: 0; }

.conv-actions {
  display: flex; opacity: 0; transition: opacity var(--transition-fast);
  position: absolute; right: 8px; top: 50%; transform: translateY(-50%);
  background: var(--color-bg-card); border-radius: var(--radius-sm); box-shadow: var(--shadow-sm);
}

/* ═══════ 右侧对话区 ═══════ */
.chat-main { flex: 1; display: flex; flex-direction: column; min-width: 0; }

.msg-list { flex: 1; overflow-y: auto; padding: 24px 0; }

.msg-inner { max-width: 720px; margin: 0 auto; padding: 0 32px; }

.msg { display: flex; align-items: flex-start; gap: 10px; margin-bottom: 20px; }
.msg-me { justify-content: flex-end; }

.msg-avatar {
  width: 34px; height: 34px; border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  flex-shrink: 0; font-size: 15px;
  background: var(--color-primary-50); color: var(--color-primary-500);
}
.user-avatar { background: var(--color-primary-500); color: #fff; }

.msg-bubble {
  max-width: 72%; padding: 12px 18px; border-radius: var(--bubble-radius);
  font-size: var(--text-base); line-height: 1.7; white-space: pre-wrap; word-break: break-word;
}

.msg-ai .msg-bubble {
  background: var(--color-bg-page); color: var(--color-text-primary); border-bottom-left-radius: var(--bubble-tail-radius);
}
.msg-me .msg-bubble {
  background: var(--color-primary-500); color: #fff; border-bottom-right-radius: var(--bubble-tail-radius);
}

/* ═══════ 输入区 ═══════ */
.input-bar { flex-shrink: 0; padding: 12px 0 20px; }

.input-row {
  display: flex; align-items: flex-end; gap: 8px;
  background: var(--color-bg-page); border: var(--input-border-width) solid var(--color-border);
  border-radius: var(--bubble-radius); padding: 8px 8px 8px 18px;
  max-width: 720px; margin: 0 auto; transition: all var(--transition-fast);
}
.input-row:focus-within {
  border-color: var(--color-primary-400); background: var(--color-bg-card);
  box-shadow: var(--focus-ring);
}

.input-field {
  flex: 1; border: none !important; background: transparent !important;
  box-shadow: none !important; resize: none;
  font-size: var(--text-base); font-family: var(--font-sans);
  line-height: 1.5; padding: 2px 0; min-height: 24px;
}

.send-btn { flex-shrink: 0; width: 36px; height: 36px; min-width: 36px; }

/* ═══════ 画像完成卡片 ═══════ */
.profile-done-card {
  margin-top: 40px; text-align: center; padding: 32px 24px;
  background: linear-gradient(135deg, var(--color-primary-50), var(--color-primary-100));
  border-radius: var(--bubble-radius);
}
.done-icon { font-size: 48px; color: var(--color-success); margin-bottom: 12px; }
.profile-done-card h3 { font-size: var(--text-lg); margin: 0 0 8px 0; }
.profile-done-card p { font-size: var(--text-sm); color: var(--color-text-secondary); margin: 0 0 20px 0; }
</style>
