<script setup lang="ts">
import { ref } from "vue";
import { message } from "ant-design-vue";
import { useAuthStore } from "@/stores/auth";
import { SettingOutlined } from "@ant-design/icons-vue";

const authStore = useAuthStore();

const form = ref({
  nickname: authStore.user?.nickname || "",
  username: authStore.user?.username || "",
});

function handleSave() {
  message.success("设置已保存（功能开发中）");
}
</script>

<template>
  <div class="settings-root">
    <h2 class="page-title">设置</h2>

    <div class="settings-section">
      <h3 class="section-title">个人资料</h3>
      <div class="profile-avatar-row">
        <a-avatar :size="80" :style="{ backgroundColor: '#4f6ef6', fontSize: '32px' }">
          {{ (authStore.user?.nickname || authStore.user?.username || "?")[0].toUpperCase() }}
        </a-avatar>
        <div>
          <a-button size="small" disabled>更换头像</a-button>
          <p style="color: var(--color-text-muted); font-size: var(--text-xs); margin-top: 4px;">
            支持 JPG、PNG，最大 2MB
          </p>
        </div>
      </div>

      <a-form layout="vertical" style="max-width: 400px;">
        <a-form-item label="昵称">
          <a-input v-model:value="form.nickname" placeholder="请输入昵称" />
        </a-form-item>
        <a-form-item label="用户名">
          <a-input v-model:value="form.username" disabled />
        </a-form-item>
        <a-form-item>
          <a-button type="primary" @click="handleSave">保存修改</a-button>
        </a-form-item>
      </a-form>
    </div>

    <div class="settings-section">
      <h3 class="section-title">账号安全</h3>
      <p style="color: var(--color-text-muted); margin-bottom: 16px;">修改密码功能开发中。</p>
      <a-button disabled>修改密码</a-button>
    </div>
  </div>
</template>

<style scoped>
.settings-root {
  max-width: 700px;
  margin: 0 auto;
}

.page-title {
  font-size: var(--text-2xl);
  margin-bottom: 32px;
}

.settings-section {
  background: var(--color-bg-card);
  border-radius: var(--radius-md);
  padding: var(--space-card-padding);
  box-shadow: var(--shadow-xs);
  margin-bottom: 16px;
}

.section-title {
  font-size: var(--text-lg);
  margin-bottom: 16px;
}

.profile-avatar-row {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-bottom: 24px;
}
</style>
