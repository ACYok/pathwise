<script setup lang="ts">
defineOptions({ name: "ProfileChatView" });

import { ref, nextTick, onMounted, watch } from "vue";
import { message } from "ant-design-vue";
import { useRouter } from "vue-router";
import { useAuthStore } from "@/stores/auth";
import { useProfileStore } from "@/stores/profile";
import { streamChat, type ProfileData } from "@/api/chat";

const authStore = useAuthStore();
const profileStore = useProfileStore();
const router = useRouter();

const chatList = ref<{ role: string; content: string }[]>([]);
const inputText = ref("");
const streaming = ref(false);
const chatDone = ref(false);
const chatContainer = ref<HTMLElement | null>(null);
const history = ref<{ role: string; content: string }[]>([]);

function scrollToBottom() {
  nextTick(() => {
    if (chatContainer.value) {
      chatContainer.value.scrollTop = chatContainer.value.scrollHeight;
    }
  });
}

watch(chatList, () => scrollToBottom(), { deep: true });

onMounted(async () => {
  if (!authStore.user) await authStore.fetchUser();
  if (!authStore.user) {
    router.push("/login");
    return;
  }
  chatList.value.push({
    role: "assistant",
    content: "你好！我是你的 AI 学习导师。为了更好地为你规划个性化学习路径，我先简单了解下你的学习背景。\n\n首先，你是学什么专业的？目前大几了？有机器学习的基础吗？",
  });
  scrollToBottom();
});

async function sendMessage() {
  const text = inputText.value.trim();
  if (!text || streaming.value || chatDone.value) return;

  chatList.value.push({ role: "user", content: text });
  inputText.value = "";
  streaming.value = true;

  const assistantMsg = { role: "assistant", content: "" };
  chatList.value.push(assistantMsg);
  scrollToBottom();

  streamChat(text, history.value, {
    onToken(token: string) {
      assistantMsg.content += token;
      scrollToBottom();
    },
    onDone(text: string) {
      if (!assistantMsg.content) assistantMsg.content = text;
      history.value.push({ role: "user", content: text });
      history.value.push({ role: "assistant", content: assistantMsg.content });
      streaming.value = false;
    },
    onStatus(text: string) {
      chatList.value.push({ role: "assistant", content: text });
    },
    onProfile(data: ProfileData) {
      profileStore.setProfile(data);
      chatDone.value = true;
      chatList.value.push({
        role: "assistant",
        content: "画像已生成！点击下方按钮查看你的学习画像。",
      });
    },
    onError(err: string) {
      message.error(err);
      streaming.value = false;
    },
  });
}

function goToProfile() {
  router.push("/profile/card");
}
</script>

<template>
  <div class="chat-root">
    <div class="chat-panel">
      <!-- 消息列表 -->
      <div ref="chatContainer" class="msg-list">
        <div class="msg-inner">
          <div
            v-for="(item, idx) in chatList"
            :key="idx"
            :class="['msg', item.role === 'assistant' ? 'msg-ai' : 'msg-me']"
          >
            <div class="msg-bubble">{{ item.content }}</div>
          </div>

          <!-- 画像完成提示 -->
          <div v-if="chatDone" class="done-banner">
            <a-result
              status="success"
              title="学习画像采集完成"
              sub-title="AI 导师已充分了解你的学习背景，可以查看并确认你的学习画像。"
            >
              <template #extra>
                <a-button type="primary" size="large" @click="goToProfile">
                  查看学习画像
                </a-button>
              </template>
            </a-result>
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
            <span style="font-size:14px;line-height:1">↑</span>
          </a-button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.chat-root {
  height: calc(100vh - 112px);
  margin: -24px;
}
.chat-panel {
  height: 100%;
  display: flex;
  flex-direction: column;
  background: #fff;
}
.msg-list {
  flex: 1;
  overflow-y: auto;
  padding: 24px 0;
}
.msg-inner {
  max-width: 768px;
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
  max-width: 80%;
  padding: 10px 16px;
  border-radius: 12px;
  font-size: 14px;
  line-height: 1.7;
  white-space: pre-wrap;
  word-break: break-word;
}
.msg-ai .msg-bubble {
  background: #f5f5f5;
  color: #1a1a1a;
}
.msg-me .msg-bubble {
  background: #667eea;
  color: #fff;
}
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
  max-width: 768px;
  margin: 0 auto;
  transition: border-color 0.2s;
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
  width: 30px;
  height: 30px;
  min-width: 30px;
}
.done-banner {
  margin-top: 40px;
}
</style>
