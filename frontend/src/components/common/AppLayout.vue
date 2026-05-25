<script setup lang="ts">
import { ref, computed } from "vue";
import { useRouter, useRoute } from "vue-router";
import {
  FormOutlined,
  IdcardOutlined,
  BookOutlined,
  BranchesOutlined,
  PlayCircleOutlined,
  CustomerServiceOutlined,
  LogoutOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
} from "@ant-design/icons-vue";
import { useAuthStore } from "@/stores/auth";

const router = useRouter();
const route = useRoute();
const authStore = useAuthStore();

const collapsed = ref(false);

const currentKey = computed(() => {
  const p = route.path;
  if (p.startsWith("/profile/chat")) return "profile-chat";
  if (p.startsWith("/profile/card")) return "profile-card";
  if (p.startsWith("/knowledge-graph")) return "knowledge-graph";
  if (p.startsWith("/knowledge")) return "knowledge";
  if (p.startsWith("/learning")) return "learning";
  if (p.startsWith("/tutor")) return "tutor";
  return "profile-chat";
});

const menuItems = [
  { key: "profile-chat", icon: () => FormOutlined, label: "画像采集", path: "/profile/chat" },
  { key: "profile-card", icon: () => IdcardOutlined, label: "学习画像", path: "/profile/card" },
  { key: "knowledge", icon: () => BookOutlined, label: "课程知识库", path: "/knowledge" },
  { key: "knowledge-graph", icon: () => BranchesOutlined, label: "知识图谱", path: "/knowledge-graph" },
  { key: "learning", icon: () => PlayCircleOutlined, label: "课程学习", path: "/learning/1" },
  { key: "tutor", icon: () => CustomerServiceOutlined, label: "智能辅导", path: "/tutor" },
];

function handleMenuClick({ key }: { key: string }) {
  const item = menuItems.find((m) => m.key === key);
  if (item) router.push(item.path);
}

function handleLogout() {
  authStore.logout();
  router.push("/login");
}
</script>

<template>
  <a-layout class="app-layout">
    <!-- 侧边栏 -->
    <a-layout-sider
      v-model:collapsed="collapsed"
      collapsible
      :trigger="null"
      theme="dark"
      width="200"
    >
      <div class="sider-logo">
        <span v-if="!collapsed">个性化学习系统</span>
        <span v-else>学习</span>
      </div>
      <a-menu
        theme="dark"
        mode="inline"
        :selected-keys="[currentKey]"
        @click="handleMenuClick"
      >
        <a-menu-item v-for="item in menuItems" :key="item.key">
          <component :is="item.icon()" />
          <span>{{ item.label }}</span>
        </a-menu-item>
      </a-menu>
    </a-layout-sider>

    <a-layout>
      <!-- 顶部 Header -->
      <a-layout-header class="app-header">
        <div class="header-left">
          <component
            :is="collapsed ? MenuUnfoldOutlined : MenuFoldOutlined"
            class="collapse-btn"
            @click="collapsed = !collapsed"
          />
        </div>
        <div class="header-right">
          <a-space>
            <a-avatar size="small" :style="{ backgroundColor: '#667eea' }">
              {{ (authStore.user?.nickname || authStore.user?.username || "?")[0] }}
            </a-avatar>
            <span class="user-name">{{ authStore.user?.nickname || authStore.user?.username }}</span>
            <a-button type="text" @click="handleLogout">
              <LogoutOutlined /> 退出
            </a-button>
          </a-space>
        </div>
      </a-layout-header>

      <!-- 内容区 -->
      <a-layout-content class="app-content">
        <router-view v-slot="{ Component }">
          <keep-alive :include="['ProfileChatView']">
            <component :is="Component" />
          </keep-alive>
        </router-view>
      </a-layout-content>
    </a-layout>
  </a-layout>
</template>

<style scoped>
.app-layout {
  min-height: 100vh;
}
.sider-logo {
  height: 64px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-size: 16px;
  font-weight: 600;
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
  overflow: hidden;
  white-space: nowrap;
}
.app-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  background: #fff;
  padding: 0 24px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
  z-index: 10;
}
.collapse-btn {
  font-size: 18px;
  cursor: pointer;
  color: #666;
}
.collapse-btn:hover {
  color: #1a1a2e;
}
.user-name {
  font-size: 14px;
  color: #333;
}
.app-content {
  padding: 24px;
  background: #f0f2f5;
  overflow-y: auto;
}
</style>
