<script setup lang="ts">
import { ref, reactive } from "vue";
import { useRouter } from "vue-router";
import { message } from "ant-design-vue";
import { login, register } from "@/api/auth";
import { setToken } from "@/utils/token";
import { useAuthStore } from "@/stores/auth";
import type { LoginRequest, RegisterRequest } from "@/types/auth";

const router = useRouter();
const authStore = useAuthStore();

const isLogin = ref(true);
const loading = ref(false);

const loginForm = reactive<LoginRequest>({
  username: "",
  password: "",
});

const registerForm = reactive<RegisterRequest>({
  username: "",
  password: "",
  nickname: "",
});

async function handleLogin() {
  if (!loginForm.username || !loginForm.password) {
    message.warning("请填写用户名和密码");
    return;
  }
  loading.value = true;
  try {
    const { data } = await login(loginForm);
    if (data.code === 0 && data.data) {
      setToken(data.data.access_token, data.data.refresh_token);
      await authStore.fetchUser();
      message.success("登入成功");
      router.push("/");
    }
  } catch (err: any) {
    message.error(err.response?.data?.message || "登入失败");
  } finally {
    loading.value = false;
  }
}

async function handleRegister() {
  if (!registerForm.username || !registerForm.password) {
    message.warning("请填写用户名和密码");
    return;
  }
  if (registerForm.password.length < 6) {
    message.warning("密码至少 6 位");
    return;
  }
  loading.value = true;
  try {
    const { data } = await register(registerForm);
    if (data.code === 0) {
      message.success("注册成功，请登入");
      isLogin.value = true;
      loginForm.username = registerForm.username;
    }
  } catch (err: any) {
    message.error(err.response?.data?.message || "注册失败");
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <div class="login-container">
    <div class="login-card">
      <h1 class="login-title">个性化学习系统</h1>
      <p class="login-subtitle">基于大模型的多智能体协同学习平台</p>

      <!-- 登入表单 -->
      <a-form v-if="isLogin" layout="vertical" @submit.prevent="handleLogin">
        <a-form-item label="用户名">
          <a-input v-model:value="loginForm.username" placeholder="请输入用户名" size="large" />
        </a-form-item>
        <a-form-item label="密码">
          <a-input-password v-model:value="loginForm.password" placeholder="请输入密码" size="large" />
        </a-form-item>
        <a-form-item>
          <a-button type="primary" html-type="submit" :loading="loading" block size="large">
            登入
          </a-button>
        </a-form-item>
      </a-form>

      <!-- 注册表单 -->
      <a-form v-else layout="vertical" @submit.prevent="handleRegister">
        <a-form-item label="用户名" required>
          <a-input v-model:value="registerForm.username" placeholder="请输入用户名" size="large" />
        </a-form-item>
        <a-form-item label="昵称">
          <a-input v-model:value="registerForm.nickname" placeholder="请输入昵称（选填）" size="large" />
        </a-form-item>
        <a-form-item label="密码" required>
          <a-input-password v-model:value="registerForm.password" placeholder="密码至少 6 位" size="large" />
        </a-form-item>
        <a-form-item>
          <a-button type="primary" html-type="submit" :loading="loading" block size="large">
            注册
          </a-button>
        </a-form-item>
      </a-form>

      <div class="login-switch">
        <a-button type="link" @click="isLogin = !isLogin">
          {{ isLogin ? "没有账号？点击注册" : "已有账号？点击登入" }}
        </a-button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.login-container {
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 100vh;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
}

.login-card {
  width: 400px;
  padding: 40px;
  background: #fff;
  border-radius: 12px;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.15);
}

.login-title {
  text-align: center;
  font-size: 24px;
  font-weight: 600;
  color: #1a1a2e;
  margin-bottom: 4px;
}

.login-subtitle {
  text-align: center;
  font-size: 14px;
  color: #888;
  margin-bottom: 32px;
}

.login-switch {
  text-align: center;
}
</style>
