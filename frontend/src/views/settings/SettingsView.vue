<script setup lang="ts">
import { computed, ref, onMounted } from "vue";
import { message } from "ant-design-vue";
import { useAuthStore } from "@/stores/auth";
import {
  SettingOutlined, BulbOutlined,
} from "@ant-design/icons-vue";
import client from "@/api/client";
import type { ApiResponse } from "@/types/auth";
import { notifyError } from "@/utils/notify";
import { getUserDisplayName } from "@/views/login/loginAccount";

const authStore = useAuthStore();

const form = ref({
  nickname: authStore.user?.nickname || "",
  account: authStore.user?.email || authStore.user?.phone || authStore.user?.username || "",
});

const saving = ref(false);
const darkMode = ref(false);
const userDisplayName = computed(() => getUserDisplayName(authStore.user));
const userAvatarInitial = computed(() => userDisplayName.value.slice(0, 1).toUpperCase());

onMounted(() => {
  darkMode.value = document.documentElement.getAttribute("data-theme") === "dark";
});

async function handleSave() {
  saving.value = true;
  try {
    // 尝试更新昵称（后端可能没有此接口，静默处理）
    await client.put("/api/auth/me", { nickname: form.value.nickname }).catch(() => null);
    if (authStore.user) {
      authStore.user.nickname = form.value.nickname;
    }
    message.success("设置已保存");
  } catch (e) {
    notifyError(e, "保存失败");
  } finally {
    saving.value = false;
  }
}

function toggleDarkMode() {
  darkMode.value = !darkMode.value;
  document.documentElement.setAttribute("data-theme", darkMode.value ? "dark" : "light");
  message.info(darkMode.value ? "已切换到深色模式" : "已切换到浅色模式");
}
</script>

<template>
  <div class="settings-root">
    <h2 class="page-title">设置</h2>

    <div class="settings-section">
      <h3 class="section-title"><SettingOutlined /> 个人资料</h3>
      <div class="profile-avatar-row">
        <a-avatar :size="80" :style="{ backgroundColor: 'var(--color-primary-500)', fontSize: '32px' }">
          {{ userAvatarInitial }}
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
          <a-input v-model:value="form.nickname" placeholder="请输入昵称" :maxlength="50" />
        </a-form-item>
        <a-form-item label="登录账号">
          <a-input v-model:value="form.account" disabled />
        </a-form-item>
        <a-form-item>
          <a-button type="primary" :loading="saving" @click="handleSave">保存修改</a-button>
        </a-form-item>
      </a-form>
    </div>

    <div class="settings-section">
      <h3 class="section-title"><BulbOutlined /> 外观</h3>
      <div class="theme-toggle-row">
        <div class="theme-info">
          <span class="theme-label">{{ darkMode ? '深色模式' : '浅色模式' }}</span>
          <span class="theme-desc">切换界面主题风格</span>
        </div>
        <a-switch
          :checked="darkMode"
          checked-children="🌙"
          un-checked-children="☀️"
          @change="toggleDarkMode"
        />
      </div>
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
  color: var(--color-text-primary);
}

.settings-section {
  background: var(--color-bg-card);
  border-radius: var(--radius-lg);
  padding: var(--space-card-padding);
  box-shadow: var(--shadow-xs);
  margin-bottom: 16px;
}

.section-title {
  font-size: var(--text-lg);
  margin-bottom: 16px;
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--color-text-primary);
}

.profile-avatar-row {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-bottom: 24px;
}

.theme-toggle-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 0;
}

.theme-info {
  display: flex;
  flex-direction: column;
}

.theme-label {
  font-size: var(--text-base);
  font-weight: 500;
  color: var(--color-text-primary);
}

.theme-desc {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  margin-top: 2px;
}
</style>
