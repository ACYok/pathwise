<script setup lang="ts">
import { ref, reactive } from "vue";
import { useRouter } from "vue-router";
import { message } from "ant-design-vue";
import { login, register } from "@/api/auth";
import { setToken } from "@/utils/token";
import { useAuthStore } from "@/stores/auth";
import { useOnboardingStore } from "@/stores/onboarding";
import { useCourseStore } from "@/stores/course";
import type { LoginRequest, RegisterRequest } from "@/types/auth";
import { getAccountType, getAuthErrorMessage, normalizeAccount } from "./loginAccount";

const router = useRouter();
const authStore = useAuthStore();
const onboardingStore = useOnboardingStore();
const courseStore = useCourseStore();
const isLogin = ref(true);
const loading = ref(false);

interface RegisterForm extends RegisterRequest {
  confirmPassword: string;
}

const loginForm = reactive<LoginRequest>({ account: "", password: "" });
const registerForm = reactive<RegisterForm>({ account: "", password: "", confirmPassword: "", nickname: "" });

function validateRegisterAccount(account: string): string | null {
  if (!account.trim()) return "请填写手机号或邮箱";
  if (getAccountType(account) === "invalid") return "请输入有效的手机号或邮箱";
  return null;
}

async function completeLogin(account: string, password: string) {
  const { data } = await login({ account: normalizeAccount(account), password });
  if (data.code === 0 && data.data) {
    setToken(data.data.access_token, data.data.refresh_token);
    await authStore.fetchUser();
    // 清除上个会话的引导状态与课程上下文，由守卫为当前用户重新拉取并分流
    onboardingStore.reset();
    courseStore.reset();
    message.success("登录成功");
    router.push("/");
  }
}

async function handleLogin() {
  if (!loginForm.account.trim()) { message.warning("请填写手机号或邮箱"); return; }
  if (!loginForm.password) { message.warning("请填写密码"); return; }
  loading.value = true;
  try {
    await completeLogin(loginForm.account, loginForm.password);
  } catch (err: unknown) { message.error(getAuthErrorMessage(err, "登录失败")); }
  finally { loading.value = false; }
}

async function handleRegister() {
  const accountError = validateRegisterAccount(registerForm.account);
  if (accountError) { message.warning(accountError); return; }
  if (!registerForm.password) { message.warning("请填写密码"); return; }
  if (registerForm.password.length < 6) { message.warning("密码至少 6 位"); return; }
  if (registerForm.password !== registerForm.confirmPassword) { message.warning("两次输入的密码不一致"); return; }
  loading.value = true;
  try {
    const payload = {
      account: normalizeAccount(registerForm.account),
      password: registerForm.password,
      nickname: registerForm.nickname?.trim() || undefined,
    };
    const { data } = await register(payload);
    if (data.code === 0) {
      await completeLogin(payload.account, payload.password);
    }
  } catch (err: unknown) { message.error(getAuthErrorMessage(err, "注册失败")); }
  finally { loading.value = false; }
}
</script>

<template>
  <div class="login-page">
    <!-- 背景装饰 -->
    <div class="bg-decor">
      <div class="decor-circle c1" />
      <div class="decor-circle c2" />
      <div class="decor-circle c3" />
    </div>

    <div class="login-card">
      <!-- Logo -->
      <div class="logo-area">
        <div class="logo-icon">
          <svg viewBox="0 0 48 48" width="48" height="48">
            <rect x="4" y="8" width="40" height="32" rx="4" fill="none" stroke="#2d8c5e" stroke-width="2.5"/>
            <path d="M14 20 L22 28 L34 16" fill="none" stroke="#2d8c5e" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
            <line x1="16" y1="36" x2="32" y2="36" stroke="#2d8c5e" stroke-width="2" stroke-linecap="round" opacity="0.5"/>
          </svg>
        </div>
        <h1 class="sys-name">智径课堂</h1>
        <p class="sys-desc">基于知识图谱与强化学习的自适应学习系统</p>
      </div>

      <!-- 登录 -->
      <a-form v-if="isLogin" layout="vertical" @submit.prevent="handleLogin" class="login-form">
        <a-form-item>
          <a-input v-model:value="loginForm.account" placeholder="手机号 / 邮箱" size="large" class="clean-input" />
        </a-form-item>
        <a-form-item>
          <a-input-password v-model:value="loginForm.password" placeholder="密码" size="large" class="clean-input" />
        </a-form-item>
        <a-form-item>
          <a-button type="primary" html-type="submit" :loading="loading" block size="large" class="submit-btn">登 录</a-button>
        </a-form-item>
      </a-form>

      <!-- 注册 -->
      <a-form v-else layout="vertical" @submit.prevent="handleRegister" class="login-form">
        <a-form-item>
          <a-input v-model:value="registerForm.account" placeholder="手机号 / 邮箱" size="large" class="clean-input" />
        </a-form-item>
        <a-form-item>
          <a-input v-model:value="registerForm.nickname" placeholder="昵称（选填）" size="large" class="clean-input" />
        </a-form-item>
        <a-form-item>
          <a-input-password v-model:value="registerForm.password" placeholder="密码（至少6位）" size="large" class="clean-input" />
        </a-form-item>
        <a-form-item>
          <a-input-password v-model:value="registerForm.confirmPassword" placeholder="确认密码" size="large" class="clean-input" />
        </a-form-item>
        <a-form-item>
          <a-button type="primary" html-type="submit" :loading="loading" block size="large" class="submit-btn">注 册</a-button>
        </a-form-item>
      </a-form>

      <div class="switch-link">
        <a-button type="link" @click="isLogin = !isLogin">
          {{ isLogin ? "没有账号？点击注册" : "已有账号？点击登录" }}
        </a-button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.login-page {
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 100vh;
  background: linear-gradient(150deg, #2d8c5e 0%, #1b6340 40%, #0d3823 100%);
  position: relative;
  overflow: hidden;
}

/* 背景装饰圆 */
.bg-decor { position: absolute; inset: 0; pointer-events: none; }
.decor-circle {
  position: absolute; border-radius: 50%;
  background: rgba(255,255,255,0.04);
}
.c1 { width: 500px; height: 500px; top: -200px; right: -150px; }
.c2 { width: 300px; height: 300px; bottom: -100px; left: -80px; }
.c3 { width: 200px; height: 200px; top: 50%; left: 50%; }

/* 卡片 */
.login-card {
  width: 400px;
  padding: 48px 40px 36px;
  background: #fff;
  border-radius: 12px;
  box-shadow: 0 12px 40px rgba(0,0,0,0.18);
  position: relative;
  z-index: 1;
}

/* Logo */
.logo-area { text-align: center; margin-bottom: 32px; }
.logo-icon { margin-bottom: 12px; }
.sys-name {
  font-size: 26px; font-weight: 700; color: #1a1a1a;
  margin: 0 0 6px; letter-spacing: 4px;
}
.sys-desc {
  font-size: 13px; color: #999; margin: 0 auto; line-height: 1.6; max-width: 260px;
}

/* 表单 */
.login-form { margin-bottom: 0; }
.login-form :deep(.ant-form-item) { margin-bottom: 16px; }
.login-form :deep(.ant-form-item:last-child) { margin-bottom: 0; }

.clean-input :deep(.ant-input),
.clean-input :deep(.ant-input-affix-wrapper) {
  border-radius: 6px;
  border: 1px solid #e8e8e8;
  transition: all .2s;
}
.clean-input :deep(.ant-input:focus),
.clean-input :deep(.ant-input-affix-wrapper-focused) {
  border-color: #2d8c5e;
  box-shadow: 0 0 0 2px rgba(45,140,94,0.1);
}

.submit-btn {
  height: 44px;
  border-radius: 6px;
  font-size: 16px;
  font-weight: 500;
  letter-spacing: 4px;
  background: #2d8c5e;
  border-color: #2d8c5e;
}
.submit-btn:hover { background: #247a4f !important; border-color: #247a4f !important; }

.switch-link { text-align: center; margin-top: 16px; }
.switch-link :deep(.ant-btn-link) { color: #2d8c5e; font-size: 13px; }
</style>
