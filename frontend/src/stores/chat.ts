/** 对话管理 Store — 画像采集对话持久化 */
import { defineStore } from "pinia";
import { ref, computed } from "vue";
import client from "@/api/client";
import type { ApiResponse } from "@/types/auth";

export interface ConversationItem {
  id: number;
  title: string;
  status: string;
  message_count: number;
  created_at: string | null;
  updated_at: string | null;
}

export interface ChatMessageData {
  id: number;
  role: string;
  content: string;
  created_at: string | null;
}

export interface ConversationDetail {
  id: number;
  title: string;
  status: string;
  messages: ChatMessageData[];
  created_at: string | null;
}

export const useChatStore = defineStore("chat", () => {
  const conversations = ref<ConversationItem[]>([]);
  const currentConversationId = ref<number | null>(null);
  const messages = ref<ChatMessageData[]>([]);
  const loadingConversations = ref(false);
  const loadingMessages = ref(false);

  const currentConversation = computed(() =>
    conversations.value.find((c) => c.id === currentConversationId.value) ?? null
  );

  /** 获取对话列表 */
  async function fetchConversations() {
    loadingConversations.value = true;
    try {
      const { data } = await client.get<ApiResponse<ConversationItem[]>>(
        "/api/chat/conversations"
      );
      if (data.code === 0 && data.data) {
        conversations.value = data.data;
      }
    } catch {
      /* ignore */
    } finally {
      loadingConversations.value = false;
    }
  }

  /** 创建新对话 */
  async function createConversation(): Promise<number | null> {
    try {
      const { data } = await client.post<ApiResponse<{ id: number; title: string; status: string }>>(
        "/api/chat/conversations"
      );
      if (data.code === 0 && data.data) {
        conversations.value.unshift({
          id: data.data.id,
          title: data.data.title,
          status: data.data.status,
          message_count: 0,
          created_at: null,
          updated_at: null,
        });
        return data.data.id;
      }
    } catch {
      /* ignore */
    }
    return null;
  }

  /** 加载对话历史消息 */
  async function loadConversation(conversationId: number) {
    loadingMessages.value = true;
    try {
      const { data } = await client.get<ApiResponse<ConversationDetail>>(
        `/api/chat/conversations/${conversationId}`
      );
      if (data.code === 0 && data.data) {
        messages.value = data.data.messages;
        currentConversationId.value = conversationId;
      }
    } catch {
      /* ignore */
    } finally {
      loadingMessages.value = false;
    }
  }

  /** 设置当前对话 */
  function setCurrentConversation(id: number | null) {
    currentConversationId.value = id;
    if (id === null) {
      messages.value = [];
    }
  }

  /** 新对话（清空当前） */
  async function newConversation() {
    setCurrentConversation(null);
    messages.value = [];
  }

  /** 添加本地消息（用于流式过程中） */
  function appendMessage(role: string, content: string) {
    messages.value.push({
      id: Date.now(),
      role,
      content,
      created_at: new Date().toISOString(),
    });
  }

  /** 更新最后一条消息内容（用于流式打字） */
  function updateLastMessage(content: string) {
    const last = messages.value[messages.value.length - 1];
    if (last) {
      last.content = content;
    }
  }

  /** 删除对话 */
  async function deleteConversation(id: number) {
    try {
      await client.delete(`/api/chat/conversations/${id}`);
      conversations.value = conversations.value.filter((c) => c.id !== id);
      if (currentConversationId.value === id) {
        setCurrentConversation(null);
        messages.value = [];
      }
    } catch {
      /* ignore */
    }
  }

  /** 从列表中更新对话信息 */
  function updateConversationInfo(id: number, updates: Partial<ConversationItem>) {
    const idx = conversations.value.findIndex((c) => c.id === id);
    if (idx !== -1) {
      conversations.value[idx] = { ...conversations.value[idx], ...updates };
    }
  }

  return {
    conversations,
    currentConversationId,
    messages,
    loadingConversations,
    loadingMessages,
    currentConversation,
    fetchConversations,
    createConversation,
    loadConversation,
    setCurrentConversation,
    newConversation,
    appendMessage,
    updateLastMessage,
    deleteConversation,
    updateConversationInfo,
  };
});
