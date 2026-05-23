<script setup lang="ts">
import { onMounted } from "vue";
import { useRouter } from "vue-router";
import { useAuthStore } from "@/stores/auth";
import { useProfileStore } from "@/stores/profile";

const authStore = useAuthStore();
const profileStore = useProfileStore();
const router = useRouter();

onMounted(async () => {
  if (!authStore.user) await authStore.fetchUser();
  if (!authStore.user) {
    router.push("/login");
  }
});
</script>

<template>
  <div class="card-root">
    <a-card v-if="profileStore.profile" title="我的学习画像" class="profile-card">
      <a-descriptions :column="2" size="small" bordered>
        <a-descriptions-item label="专业背景">{{ profileStore.profile.major || "—" }}</a-descriptions-item>
        <a-descriptions-item label="年级">{{ profileStore.profile.grade || "—" }}</a-descriptions-item>
        <a-descriptions-item label="知识基础">{{ profileStore.profile.knowledge_base || "—" }}</a-descriptions-item>
        <a-descriptions-item label="学习目标">{{ profileStore.profile.learning_goal || "—" }}</a-descriptions-item>
        <a-descriptions-item label="学习节奏">{{ profileStore.profile.learning_pace || "—" }}</a-descriptions-item>
        <a-descriptions-item label="认知风格">{{ profileStore.profile.cognitive_style || "—" }}</a-descriptions-item>
        <a-descriptions-item label="薄弱点">{{ profileStore.profile.weak_points || "—" }}</a-descriptions-item>
        <a-descriptions-item label="资源偏好">{{ profileStore.profile.resource_preference || "—" }}</a-descriptions-item>
      </a-descriptions>
      <a-divider />
      <div class="summary">
        <strong>画像总结：</strong>{{ profileStore.profile.summary || "暂无" }}
      </div>
      <div class="actions">
        <a-button @click="router.push('/profile/chat')">重新采集</a-button>
        <a-button type="primary" @click="router.push('/knowledge-graph')">开始学习</a-button>
      </div>
    </a-card>

    <a-card v-else title="学习画像">
      <a-empty description="尚未完成画像采集">
        <a-button type="primary" @click="router.push('/profile/chat')">前往画像采集</a-button>
      </a-empty>
    </a-card>
  </div>
</template>

<style scoped>
.card-root {
  max-width: 800px;
  margin: 0 auto;
}
.profile-card {
  border-radius: 8px;
}
.summary {
  padding: 12px;
  background: #f6f8fa;
  border-radius: 6px;
  font-size: 14px;
  line-height: 1.7;
}
.actions {
  margin-top: 20px;
  display: flex;
  gap: 12px;
  justify-content: flex-end;
}
</style>
