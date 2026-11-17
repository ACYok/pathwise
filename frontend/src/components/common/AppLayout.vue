<script setup lang="ts">
import { ref, computed, watch, onMounted, onBeforeUnmount } from "vue";
import type { Component } from "vue";
import { useRouter, useRoute } from "vue-router";
import {
  MessageOutlined,
  IdcardOutlined,
  BookOutlined,
  ApartmentOutlined,
  PlayCircleOutlined,
  BarChartOutlined,
  FileSearchOutlined,
  BranchesOutlined,
  SettingOutlined,
  LogoutOutlined,
  SearchOutlined,
  BellOutlined,
  CrownOutlined,
  AppstoreOutlined,
  DownOutlined,
  CheckOutlined,
} from "@ant-design/icons-vue";
import { useAuthStore } from "@/stores/auth";
import { useCourseStore } from "@/stores/course";
import { useTutorContextStore } from "@/stores/tutor";
import { useOnboardingStore } from "@/stores/onboarding";
import { resolveTutorContext } from "@/lib/tutorContext";
import TutorChatWidget from "@/components/tutor/TutorChatWidget.vue";
import { getUserDisplayName } from "@/views/login/loginAccount";

const router = useRouter();
const route = useRoute();
const authStore = useAuthStore();
const courseStore = useCourseStore();
const tutorContextStore = useTutorContextStore();
const onboardingStore = useOnboardingStore();

// 全局搜索
const searchOpen = ref(false);
const searchQuery = ref("");
const searchRef = ref<HTMLInputElement | null>(null);

// 通知
const notificationCount = ref(0);

// 快捷键 Ctrl+K 打开搜索
function handleGlobalKeydown(e: KeyboardEvent) {
  if ((e.ctrlKey || e.metaKey) && e.key === "k") {
    e.preventDefault();
    searchOpen.value = true;
  }
}

onMounted(() => {
  window.addEventListener("keydown", handleGlobalKeydown);
  void courseStore.fetchCourses();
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
  if (p.startsWith("/profile/chat")) return "profile-chat";
  if (p.startsWith("/profile/card")) return "profile-card";
  if (p.startsWith("/courses")) return "course-center";
  if (p.startsWith("/knowledge-graph")) return "knowledge-graph";
  if (p.startsWith("/knowledge")) return "knowledge";
  if (p.startsWith("/learning") || p.startsWith("/study-center")) return "learning";
  if (p.startsWith("/statistics")) return "statistics";
  if (p.startsWith("/assessments")) return "assessments";
  if (p.startsWith("/agents/workflow")) return "agent-workflow";
  if (p.startsWith("/settings")) return "settings";
  return "";
});

interface MenuItem {
  key: string;
  icon: Component;
  label: string;
  path: string;
}

const menuItems: MenuItem[] = [
  { key: "profile-chat", icon: MessageOutlined, label: "画像采集", path: "/profile/chat" },
  { key: "profile-card", icon: IdcardOutlined, label: "学习画像", path: "/profile/card" },
  { key: "course-center", icon: AppstoreOutlined, label: "课程中心", path: "/courses" },
  { key: "knowledge", icon: BookOutlined, label: "课程知识库", path: "/knowledge" },
  { key: "knowledge-graph", icon: ApartmentOutlined, label: "知识图谱", path: "/knowledge-graph" },
  { key: "learning", icon: PlayCircleOutlined, label: "课程学习", path: "/study-center" },
  { key: "statistics", icon: BarChartOutlined, label: "学习统计", path: "/statistics" },
  { key: "assessments", icon: FileSearchOutlined, label: "评估记录", path: "/assessments" },
  { key: "agent-workflow", icon: BranchesOutlined, label: "多智能体流程", path: "/agents/workflow" },
];

interface TopNavItem {
  key: string;
  label: string;
  path: string;
}

const topNavItems: TopNavItem[] = [
  { key: "home", label: "首页", path: "/dashboard" },
  { key: "courses", label: "课程中心", path: "/courses" },
  { key: "learning", label: "智径课堂", path: "/study-center" },
  { key: "knowledge", label: "课程知识库", path: "/knowledge" },
  { key: "profile", label: "个人中心", path: "/profile/card" },
];

const tutorContext = computed(() => resolveTutorContext(
  {
    name: route.name,
    path: route.path,
    params: route.params,
  },
  courseStore.activeCourseId,
  courseStore.activeCourse?.name || "",
  tutorContextStore.activeNodeContext,
));
const currentTopKey = computed(() => {
  const p = route.path;
  if (p === "/dashboard") return "home";
  if (p.startsWith("/courses")) return "courses";
  if (p.startsWith("/study-center") || route.name === "node-study") return "learning";
  if (p.startsWith("/knowledge")) return "knowledge";
  if (p.startsWith("/profile/card") || p.startsWith("/settings")) return "profile";
  return "";
});
const userDisplayName = computed(() => getUserDisplayName(authStore.user));
const userAvatarInitial = computed(() => userDisplayName.value.slice(0, 1).toUpperCase());

async function handleMenuClick(info: { key: string }) {
  const item = menuItems.find((m) => m.key === info.key);
  if (!item) return;
  if (item.key === "learning") {
    const courseId = await courseStore.ensureActiveCourseId();
    router.push(courseId ? `/learning/${courseId}` : item.path);
    return;
  }
  router.push(item.path);
}

function handleTopNavClick(item: TopNavItem) {
  if (route.path !== item.path) router.push(item.path);
}

function handleAssessmentTutoringConsumed(eventId: string) {
  tutorContextStore.clearAssessmentTutoringEvent(eventId);
}

function handleLogout() {
  authStore.logout();
  onboardingStore.reset();
  courseStore.reset();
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

/* ─── 课程切换器（顶栏，只列我的课程） ─── */
const activeCourseLabel = computed(() => courseStore.activeCourse?.name || "选择课程");

function handleCourseMenuClick({ key }: { key: string }) {
  if (key === "course-browse") {
    router.push("/courses");
    return;
  }
  const courseId = Number(key);
  if (!Number.isInteger(courseId) || courseId <= 0) return;
  if (courseId === courseStore.activeCourseId) return;
  courseStore.setActiveCourse(courseId);
  // 学习页的课程上下文来自路由参数，切换后导航到新课程学习页，避免与 store 不一致
  if (route.name === "learning" || route.name === "node-study") {
    router.push(`/learning/${courseId}`);
  }
}
</script>

<template>
  <div class="app-layout">
    <!-- ═══════ 顶部导航栏（通栏 100%，全局固定） ═══════ -->
    <header class="top-header">
      <!-- Logo -->
      <div class="header-logo" @click="router.push('/dashboard')">
        <div class="logo-icon">
          <CrownOutlined />
        </div>
        <span class="logo-text">智径课堂</span>
      </div>

      <nav class="top-nav" aria-label="主导航">
        <button
          v-for="item in topNavItems"
          :key="item.key"
          type="button"
          class="top-nav-item"
          :class="{ active: currentTopKey === item.key }"
          :aria-current="currentTopKey === item.key ? 'page' : undefined"
          @click="handleTopNavClick(item)"
        >
          {{ item.label }}
        </button>
      </nav>

      <div class="header-spacer" />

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
        <!-- 课程切换器 -->
        <a-dropdown trigger="click" placement="bottomRight">
          <div class="course-switcher" :title="activeCourseLabel">
            <BookOutlined class="switcher-icon" />
            <span class="switcher-name">{{ activeCourseLabel }}</span>
            <DownOutlined class="switcher-arrow" />
          </div>
          <template #overlay>
            <a-menu
              class="course-switcher-menu"
              :selected-keys="[String(courseStore.activeCourseId)]"
              @click="handleCourseMenuClick"
            >
              <a-menu-item v-for="course in courseStore.courses" :key="course.id" :title="course.name">
                <CheckOutlined v-if="course.id === courseStore.activeCourseId" class="switcher-check" />
                <span class="switcher-option">{{ course.name }}</span>
              </a-menu-item>
              <a-menu-item v-if="!courseStore.courses.length" key="course-none" disabled>
                暂无课程，先去创建或选课
              </a-menu-item>
              <a-menu-divider />
              <a-menu-item key="course-browse">
                <AppstoreOutlined /> 浏览更多课程
              </a-menu-item>
            </a-menu>
          </template>
        </a-dropdown>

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
              {{ userAvatarInitial }}
            </a-avatar>
            <span class="user-name">{{ userDisplayName }}</span>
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
    </header>

    <!-- ═══════ 下方：左侧栏 + 内容区 ═══════ -->
    <div class="app-body">
      <!-- 左侧栏（全局固定） -->
      <aside class="app-sider">
        <a-menu
          theme="light"
          mode="inline"
          :selected-keys="[currentKey]"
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

        <div class="sider-footer">
          <div class="sider-footer-item" @click="router.push('/settings')">
            <SettingOutlined />
            <span class="footer-label">设置</span>
          </div>
        </div>
      </aside>

      <!-- 内容区 -->
      <main class="app-content">
        <router-view v-slot="{ Component }">
          <transition name="slide-up" mode="out-in">
            <Suspense>
              <template #default>
                <keep-alive :include="['ProfileChatView']">
                  <component :is="Component" :key="$route.fullPath" />
                </keep-alive>
              </template>
              <template #fallback>
                <div class="route-loading">
                  <a-spin size="large" tip="页面加载中..." />
                </div>
              </template>
            </Suspense>
          </transition>
        </router-view>
      </main>
    </div>

    <TutorChatWidget
      :node-id="tutorContext.nodeId"
      :node-name="tutorContext.nodeName"
      :course-id="tutorContext.courseId"
      :context-label="tutorContext.label"
      :mode="tutorContext.mode"
      :assessment-tutoring-event="tutorContextStore.assessmentTutoringEvent"
      @assessment-tutoring-consumed="handleAssessmentTutoringConsumed"
    />
  </div>
</template>

<style scoped>
/* ═══════ 全局布局 ═══════ */
.app-layout {
  height: 100vh;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: var(--color-bg-page);
}

/* ═══════ 顶部导航栏 ═══════ */
.top-header {
  height: var(--header-height);
  display: flex;
  align-items: center;
  gap: 20px;
  padding: 0 24px;
  background: var(--color-bg-card);
  border-bottom: 1px solid var(--color-border-light);
  box-shadow: var(--shadow-xs);
  z-index: 100;
  flex-shrink: 0;
  position: sticky;
  top: 0;
}

.header-logo {
  display: flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
  flex-shrink: 0;
  user-select: none;
}

.logo-icon {
  width: 34px;
  height: 34px;
  border-radius: var(--radius-md);
  background: linear-gradient(135deg, #2d8c5e, #1b6340);
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-size: 17px;
  flex-shrink: 0;
}

.logo-text {
  font-size: var(--text-xl);
  font-weight: 700;
  color: var(--color-text-primary);
  white-space: nowrap;
  letter-spacing: 2px;
}

.top-nav {
  align-self: stretch;
  display: flex;
  align-items: stretch;
  gap: 4px;
  margin-left: 72px;
  flex-shrink: 0;
}

.top-nav-item {
  position: relative;
  min-width: 72px;
  padding: 0 14px;
  border: 0;
  background: transparent;
  color: var(--color-text-secondary);
  font-family: inherit;
  font-size: var(--text-sm);
  font-weight: 500;
  white-space: nowrap;
  cursor: pointer;
  transition:
    color var(--transition-fast),
    background var(--transition-fast);
}

.top-nav-item::after {
  content: "";
  position: absolute;
  right: 14px;
  bottom: 0;
  left: 14px;
  height: 3px;
  border-radius: 3px 3px 0 0;
  background: var(--color-primary-500);
  opacity: 0;
  transform: scaleX(0.45);
  transition:
    opacity var(--transition-fast),
    transform var(--transition-fast);
}

.top-nav-item:hover {
  color: var(--color-primary-600);
  background: var(--color-primary-50);
}

.top-nav-item.active {
  color: var(--color-primary-700);
  background: linear-gradient(180deg, transparent 0%, var(--color-primary-50) 100%);
  font-weight: 600;
}

.top-nav-item.active::after {
  opacity: 1;
  transform: scaleX(1);
}

.top-nav-item:focus-visible {
  outline: 2px solid var(--color-primary-400);
  outline-offset: -4px;
}

.header-spacer {
  flex: 1;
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
  height: 36px;
  width: 300px;
  transition: all var(--transition-fast);
}

.header-search.focused {
  border-color: var(--color-primary-400);
  background: #fff;
  box-shadow: 0 0 0 3px rgba(45, 140, 94, 0.08);
}

.search-icon {
  font-size: 15px;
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
  height: 20px;
  min-width: 20px;
  padding: 0 5px;
  background: var(--color-border-light);
  border-radius: 4px;
  font-size: 10px;
  font-family: var(--font-mono);
  color: var(--color-text-muted);
  flex-shrink: 0;
}

/* 课程切换器 */
.course-switcher {
  display: flex;
  align-items: center;
  gap: 8px;
  height: 36px;
  max-width: 220px;
  padding: 0 12px;
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-full);
  background: var(--color-bg-page);
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  cursor: pointer;
  user-select: none;
  transition: all var(--transition-fast);
}

.course-switcher:hover {
  border-color: var(--color-primary-400);
  background: #fff;
  color: var(--color-primary-600);
}

.switcher-icon {
  color: var(--color-primary-500);
  flex-shrink: 0;
}

.switcher-name {
  max-width: 130px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 500;
}

.switcher-arrow {
  font-size: 10px;
  color: var(--color-text-muted);
  flex-shrink: 0;
}

.switcher-option {
  display: inline-block;
  max-width: 250px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  vertical-align: middle;
}

.switcher-check {
  margin-right: 4px;
  color: var(--color-primary-500);
}

/* 下拉菜单渲染在 body 下，需全局穿透 */
:global(.course-switcher-menu) {
  min-width: 230px;
  max-width: 340px;
}

:global(.course-switcher-menu .ant-dropdown-menu-item) {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

/* 右侧操作 */
.header-right {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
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

/* ═══════ 下方：侧边栏 + 内容区 ═══════ */
.app-body {
  flex: 1;
  display: flex;
  min-height: 0;
  overflow: hidden;
}

/* ═══════ 左侧栏 ═══════ */
.app-sider {
  width: 200px;
  flex-shrink: 0;
  background: var(--color-bg-card);
  border-right: 1px solid var(--color-border-light);
  display: flex;
  flex-direction: column;
  overflow-y: auto;
  z-index: 10;
}

.sider-menu {
  flex: 1;
  border-inline-end: none !important;
  padding: 8px;
}

.sider-menu :deep(.ant-menu-item) {
  border-radius: var(--radius-sm);
  margin: 2px 0;
  height: 40px;
  line-height: 40px;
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

.footer-label {
  white-space: nowrap;
}

/* ═══════ 内容区 ═══════ */
.app-content {
  flex: 1;
  min-width: 0;
  padding: 0;
  background: var(--color-bg-page);
  overflow-y: auto;
}

.route-loading {
  min-height: calc(100vh - var(--header-height));
  display: grid;
  place-items: center;
  background: var(--color-bg-page);
}

@media (max-width: 1180px) {
  .top-header {
    gap: 12px;
    padding-inline: 16px;
  }

  .top-nav {
    margin-left: 4px;
  }

  .top-nav-item {
    min-width: auto;
    padding-inline: 10px;
  }

  .top-nav-item::after {
    right: 10px;
    left: 10px;
  }

  .header-search {
    width: 240px;
  }
}

@media (max-width: 960px) {
  .header-search {
    width: 180px;
  }

  .search-kbd,
  .user-name {
    display: none;
  }
}
</style>
