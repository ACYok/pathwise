<script setup lang="ts">
import { ref, computed, watch, onMounted, onBeforeUnmount } from "vue";
import { useRouter, useRoute } from "vue-router";
import {
  DashboardOutlined,
  MessageOutlined,
  IdcardOutlined,
  BookOutlined,
  ApartmentOutlined,
  PlayCircleOutlined,
  CustomerServiceOutlined,
  BarChartOutlined,
  SettingOutlined,
  LogoutOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  SearchOutlined,
  BellOutlined,
  DoubleRightOutlined,
  DoubleLeftOutlined,
  UserOutlined,
  CrownOutlined,
} from "@ant-design/icons-vue";
import { useAuthStore } from "@/stores/auth";
import { useAgentStore } from "@/stores/agents";
import { useCourseStore } from "@/stores/course";
import AgentStatusPanel from "@/components/agents/AgentStatusPanel.vue";

const router = useRouter();
const route = useRoute();
const authStore = useAuthStore();
const agentStore = useAgentStore();
const courseStore = useCourseStore();

const collapsed = ref(false);
const agentPanelOpen = ref(false);

// 全局搜索
const searchOpen = ref(false);
const searchQuery = ref("");
const searchRef = ref<HTMLInputElement | null>(null);

// 通知
const notificationCount = ref(0);

// 用户下拉
const userMenuOpen = ref(false);

// 快捷键 Ctrl+K 打开搜索
function handleGlobalKeydown(e: KeyboardEvent) {
  if ((e.ctrlKey || e.metaKey) && e.key === "k") {
    e.preventDefault();
    searchOpen.value = true;
  }
}

onMounted(() => {
  window.addEventListener("keydown", handleGlobalKeydown);
});

onBeforeUnmount(() => {
  window.removeEventListener("keydown", handleGlobalKeydown);
});

watch(searchOpen, (val) => {
  if (val) {
    setTimeout(() => searchRef.value?.focus(), 100);
  }
});

const currentKey = computed(() => {
  const p = route.path;
  if (p === "/dashboard") return "dashboard";
  if (p.startsWith("/profile/chat")) return "profile-chat";
  if (p.startsWith("/profile/card")) return "profile-card";
  if (p.startsWith("/knowledge-graph")) return "knowledge-graph";
  if (p.startsWith("/knowledge")) return "knowledge";
  if (p.startsWith("/learning")) return "learning";
  if (p.startsWith("/tutor")) return "tutor";
  if (p.startsWith("/statistics")) return "statistics";
  if (p.startsWith("/settings")) return "settings";
  return "dashboard";
});

interface MenuItem {
  key: string;
  icon: any;
  label: string;
  path: string | (() => string);
}

const menuItems: MenuItem[] = [
  { key: "dashboard", icon: DashboardOutlined, label: "首页", path: "/dashboard" },
  { key: "profile-chat", icon: MessageOutlined, label: "画像采集", path: "/profile/chat" },
  { key: "profile-card", icon: IdcardOutlined, label: "学习画像", path: "/profile/card" },
  { key: "knowledge", icon: BookOutlined, label: "课程知识库", path: "/knowledge" },
  { key: "knowledge-graph", icon: ApartmentOutlined, label: "知识图谱", path: "/knowledge-graph" },
  { key: "learning", icon: PlayCircleOutlined, label: "课程学习", path: () => `/learning/${courseStore.activeCourseId}` },
  { key: "tutor", icon: CustomerServiceOutlined, label: "智能辅导", path: "/tutor" },
  { key: "statistics", icon: BarChartOutlined, label: "学习统计", path: "/statistics" },
];

function handleMenuClick(info: { key: string }) {
  const item = menuItems.find((m) => m.key === info.key);
  if (item) {
    const p = typeof item.path === 'function' ? item.path() : item.path;
    router.push(p);
  }
}

function handleLogout() {
  authStore.logout();
  router.push("/login");
}

function handleSearch() {
  if (searchQuery.value.trim()) {
    router.push(`/knowledge?search=${encodeURIComponent(searchQuery.value.trim())}`);
    searchOpen.value = false;
    searchQuery.value = "";
  }
}

function handleUserMenuClick({ key }: { key: string }) {
  if (key === "logout") handleLogout();
  else if (key === "profile") router.push("/profile/card");
  else if (key === "settings") router.push("/settings");
}
</script>

<template>
  <a-layout class="app-layout">
    <!-- ═══════ 侧边栏 ═══════ -->
    <a-layout-sider
      v-model:collapsed="collapsed"
      :trigger="null"
      collapsible
      theme="light"
      :width="220"
      :collapsed-width="64"
      class="app-sider"
    >
      <!-- Logo -->
      <div class="sider-logo">
        <div class="logo-icon">
          <CrownOutlined />
        </div>
        <transition name="fade">
          <span v-if="!collapsed" class="logo-text">智学</span>
        </transition>
      </div>

      <!-- Menu -->
      <a-menu
        theme="light"
        mode="inline"
        :selected-keys="[currentKey]"
        :inline-collapsed="collapsed"
        class="sider-menu"
        @click="handleMenuClick"
      >
        <a-menu-item v-for="item in menuItems" :key="item.key">
          <template #icon>
            <component :is="item.icon" />
          </template>
          <span>{{ item.label }}</span>
        </a-menu-item>
      </a-menu>

      <!-- 底部设置 + 折叠 -->
      <div class="sider-footer">
        <div class="sider-footer-item" @click="router.push('/settings')">
          <SettingOutlined />
          <span v-if="!collapsed" class="footer-label">设置</span>
        </div>
        <div class="sider-footer-item collapse-trigger" @click="collapsed = !collapsed">
          <component :is="collapsed ? MenuUnfoldOutlined : MenuFoldOutlined" />
        </div>
      </div>
    </a-layout-sider>

    <!-- ═══════ 主区域 ═══════ -->
    <a-layout class="main-area">
      <!-- 顶部 Header -->
      <a-layout-header class="app-header">
        <div class="header-inner">
          <!-- 全局搜索 -->
          <div class="header-search" :class="{ focused: searchOpen }">
            <SearchOutlined class="search-icon" />
            <input
              ref="searchRef"
              v-model="searchQuery"
              class="search-input"
              placeholder="搜索知识点、课程内容..."
              @focus="searchOpen = true"
              @blur="searchOpen = false"
              @keyup.enter="handleSearch"
            />
            <kbd class="search-kbd">Ctrl+K</kbd>
          </div>

          <div class="header-right">
            <!-- 通知 -->
            <a-badge :count="notificationCount" :overflow-count="99" :number-style="{ backgroundColor: '#ef4444' }">
              <a-button type="text" shape="circle" class="header-icon-btn" @click="router.push('/notifications')">
                <BellOutlined style="font-size: 18px;" />
              </a-button>
            </a-badge>

            <!-- 用户 -->
            <a-dropdown trigger="click">
              <div class="user-trigger">
                <a-avatar :size="32" :style="{ backgroundColor: '#4f6ef6' }">
                  {{ (authStore.user?.nickname || authStore.user?.username || "?")[0].toUpperCase() }}
                </a-avatar>
                <span class="user-name">{{ authStore.user?.nickname || authStore.user?.username }}</span>
              </div>
              <template #overlay>
                <a-menu @click="handleUserMenuClick">
                  <a-menu-item key="profile">
                    <IdcardOutlined /> 学习画像
                  </a-menu-item>
                  <a-menu-item key="settings">
                    <SettingOutlined /> 设置
                  </a-menu-item>
                  <a-menu-divider />
                  <a-menu-item key="logout" danger>
                    <LogoutOutlined /> 退出登录
                  </a-menu-item>
                </a-menu>
              </template>
            </a-dropdown>
          </div>
        </div>
      </a-layout-header>

      <!-- 内容区 -->
      <a-layout-content class="app-content">
        <router-view v-slot="{ Component }">
          <transition name="slide-up" mode="out-in">
            <keep-alive :include="['ProfileChatView']">
              <component :is="Component" />
            </keep-alive>
          </transition>
        </router-view>
      </a-layout-content>
    </a-layout>

    <!-- ═══════ 右侧 Agent 状态面板 ═══════ -->
    <div class="agent-panel-wrapper" :class="{ open: agentPanelOpen }">
      <div v-if="agentPanelOpen" class="agent-panel-content">
        <AgentStatusPanel />
      </div>
      <div class="agent-panel-trigger" @click="agentPanelOpen = !agentPanelOpen">
        <div class="trigger-icon">
          <component :is="agentPanelOpen ? DoubleRightOutlined : DoubleLeftOutlined" />
        </div>
        <div class="trigger-label">M-A</div>
        <div v-if="agentStore.hasActiveAgents" class="trigger-dot" />
      </div>
    </div>
  </a-layout>
</template>

<style scoped>
/* ═══════ 全局布局 ═══════ */
.app-layout {
  height: 100vh;
  overflow: hidden;
}

/* ═══════ 侧边栏 ═══════ */
.app-sider {
  border-right: 1px solid var(--color-border-light) !important;
  box-shadow: var(--shadow-xs) !important;
  z-index: 15;
  background: var(--color-bg-card) !important;
  overflow-y: auto;
  height: 100vh;
  position: sticky;
  top: 0;
  left: 0;
}

.app-sider :deep(.ant-layout-sider-children) {
  display: flex;
  flex-direction: column;
}

.sider-logo {
  height: var(--sider-logo-height);
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  border-bottom: 1px solid var(--color-border-light);
  flex-shrink: 0;
}

.logo-icon {
  width: 36px;
  height: 36px;
  border-radius: var(--radius-md);
  background: linear-gradient(135deg, var(--color-primary-500), var(--color-primary-700));
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-size: 18px;
  flex-shrink: 0;
}

.logo-text {
  font-size: var(--text-xl);
  font-weight: 700;
  color: var(--color-text-primary);
  white-space: nowrap;
  letter-spacing: 2px;
}

/* 菜单 */
.sider-menu {
  flex: 1;
  border-inline-end: none !important;
  padding: 8px;
  overflow-y: auto;
}

.sider-menu :deep(.ant-menu-item) {
  border-radius: var(--radius-md);
  margin: 3px 0;
  height: 44px;
  line-height: 44px;
  transition: all var(--transition-fast);
}

.sider-menu :deep(.ant-menu-item-selected) {
  background: var(--color-primary-50) !important;
  color: var(--color-primary-600) !important;
  font-weight: 500;
}

.sider-menu :deep(.ant-menu-item-selected::after) {
  display: none !important;
}

.sider-menu :deep(.ant-menu-item:hover) {
  color: var(--color-text-primary) !important;
}

/* 侧边栏底部 */
.sider-footer {
  padding: 12px 8px;
  border-top: 1px solid var(--color-border-light);
  flex-shrink: 0;
}

.sider-footer-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  transition: all var(--transition-fast);
}

.sider-footer-item:hover {
  color: var(--color-text-primary);
  background: var(--color-bg-hover);
}

.collapse-trigger {
  justify-content: center;
  font-size: 16px;
}

.footer-label {
  white-space: nowrap;
}

/* ═══════ Header ═══════ */
.main-area {
  height: 100vh;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.app-header {
  height: var(--header-height) !important;
  line-height: var(--header-height) !important;
  padding: 0 var(--space-page-padding) !important;
  background: var(--header-bg) !important;
  box-shadow: var(--shadow-xs) !important;
  z-index: 10;
  display: flex;
  align-items: center;
  position: sticky;
  top: 0;
}

.header-inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  gap: 24px;
}

/* 搜索框 */
.header-search {
  display: flex;
  align-items: center;
  gap: 8px;
  background: var(--color-bg-page);
  border: 1.5px solid transparent;
  border-radius: var(--radius-full);
  padding: 0 16px;
  height: 38px;
  width: 320px;
  transition: all var(--transition-fast);
}

.header-search.focused {
  border-color: var(--color-primary-400);
  background: var(--color-bg-card);
  box-shadow: var(--focus-ring);
}

.search-icon {
  font-size: 16px;
  color: var(--color-text-muted);
  flex-shrink: 0;
}

.search-input {
  flex: 1;
  border: none;
  outline: none;
  background: transparent;
  font-size: var(--text-sm);
  color: var(--color-text-primary);
  font-family: var(--font-sans);
}

.search-input::placeholder {
  color: var(--color-text-muted);
}

.search-kbd {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 22px;
  min-width: 22px;
  padding: 0 6px;
  background: var(--color-border-light);
  border-radius: 4px;
  font-size: 11px;
  font-family: var(--font-mono);
  color: var(--color-text-muted);
  flex-shrink: 0;
}

/* 右侧操作 */
.header-right {
  display: flex;
  align-items: center;
  gap: 4px;
}

.header-icon-btn {
  color: var(--color-text-secondary) !important;
  transition: all var(--transition-fast) !important;
}

.header-icon-btn:hover {
  color: var(--color-text-primary) !important;
  background: var(--color-bg-hover) !important;
}

.user-trigger {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 4px 12px 4px 4px;
  border-radius: var(--radius-full);
  cursor: pointer;
  transition: all var(--transition-fast);
}

.user-trigger:hover {
  background: var(--color-bg-hover);
}

.user-name {
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--color-text-primary);
  max-width: 100px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* ═══════ 内容区 ═══════ */
.app-content {
  padding: var(--space-page-padding);
  background: var(--color-bg-page);
  overflow-y: auto;
  height: calc(100vh - var(--header-height));
}

/* ═══════ Agent 面板 ═══════ */
.agent-panel-wrapper {
  position: relative;
  flex-shrink: 0;
  width: 40px;
  transition: width var(--transition-normal);
  background: var(--color-bg-card);
  border-left: 1px solid var(--color-border-light);
  display: flex;
  flex-direction: row;
  z-index: 20;
}

.agent-panel-wrapper.open {
  width: 360px;
}

.agent-panel-content {
  flex: 1;
  min-width: 0;
  overflow: hidden;
}

.agent-panel-trigger {
  width: 40px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  cursor: pointer;
  border-left: 1px solid var(--color-border-light);
  flex-shrink: 0;
  position: relative;
  transition: background var(--transition-fast);
}

.agent-panel-trigger:hover {
  background: var(--color-bg-hover);
}

.trigger-icon {
  font-size: 14px;
  color: var(--color-text-muted);
}

.trigger-label {
  font-size: 10px;
  color: var(--color-text-muted);
  writing-mode: vertical-rl;
  letter-spacing: 2px;
}

.trigger-dot {
  position: absolute;
  top: 8px;
  right: 8px;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--color-primary-500);
  animation: trigger-pulse 1.5s ease-in-out infinite;
}

@keyframes trigger-pulse {
  0%, 100% { box-shadow: 0 0 0 0 var(--focus-ring-color); }
  50% { box-shadow: 0 0 0 8px transparent; }
}
</style>
