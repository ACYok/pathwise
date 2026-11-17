import { createRouter, createWebHistory } from "vue-router";
import { getToken } from "@/utils/token";
import { clearRouteLoadRecoveryMarker, recoverFromRouteLoadError } from "@/lib/routeLoadRecovery";
import { useOnboardingStore } from "@/stores/onboarding";
import { resolveGuardRedirectWithRefresh, type RouteGuardInput } from "@/lib/onboardingRoute";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: "/login",
      name: "login",
      component: () => import("@/views/login/LoginView.vue"),
      meta: { guest: true },
    },
    {
      path: "/",
      component: () => import("@/components/common/AppLayout.vue"),
      meta: { requiresAuth: true },
      redirect: "/dashboard",
      children: [
        {
          path: "dashboard",
          name: "dashboard",
          component: () => import("@/views/dashboard/DashboardView.vue"),
        },
        {
          path: "profile/chat",
          name: "profile-chat",
          component: () => import("@/views/profile-chat/ProfileChatView.vue"),
        },
        {
          path: "profile/card",
          name: "profile-card",
          component: () => import("@/views/profile-card/ProfileCardView.vue"),
        },
        {
          path: "knowledge",
          name: "knowledge",
          component: () => import("@/views/knowledge/KnowledgeWorkspaceView.vue"),
        },
        {
          path: "knowledge/resource/:resourceId",
          name: "knowledge-resource",
          component: () => import("@/views/knowledge/KnowledgeResourceView.vue"),
        },
        {
          path: "knowledge-graph",
          name: "knowledge-graph",
          component: () => import("@/views/knowledge-graph/KnowledgeGraphView.vue"),
        },
        {
          path: "learning/:courseId",
          name: "learning",
          component: () => import("@/views/learning/LearningView.vue"),
        },
        {
          path: "study-center",
          name: "study-center",
          component: () => import("@/views/learning/StudyCenterEntryView.vue"),
        },
        {
          path: "courses",
          name: "course-center",
          component: () => import("@/views/courses/CourseCenterView.vue"),
        },
        {
          path: "courses/:courseId",
          name: "course-detail",
          component: () => import("@/views/courses/CourseDetailView.vue"),
        },
        {
          path: "learning/:courseId/node/:nodeId",
          name: "node-study",
          component: () => import("@/views/learning/NodeStudyView.vue"),
        },
        {
          path: "tutor",
          redirect: "/dashboard",
        },
        {
          path: "statistics",
          name: "statistics",
          component: () => import("@/views/statistics/StatisticsView.vue"),
        },
        {
          path: "assessments",
          name: "assessments",
          component: () => import("@/views/assessment/AssessmentHistoryView.vue"),
        },
        {
          path: "agents/workflow",
          name: "agent-workflow",
          component: () => import("@/views/agents/AgentWorkflowView.vue"),
        },
        {
          path: "settings",
          name: "settings",
          component: () => import("@/views/settings/SettingsView.vue"),
        },
        {
          path: "notifications",
          name: "notifications",
          component: () => import("@/views/notifications/NotificationsView.vue"),
        },
      ],
    },
    {
      path: "/:pathMatch(.*)*",
      name: "not-found",
      component: () => import("@/views/not-found/NotFoundView.vue"),
    },
  ],
});

router.beforeEach(async (to, _from, next) => {
  const token = getToken();
  const onboardingStore = useOnboardingStore();
  const guardInput: RouteGuardInput = {
    token,
    requiresAuth: to.meta.requiresAuth === true,
    guest: to.meta.guest === true,
    targetPath: to.path,
    status: onboardingStore.status,
  };

  // 状态未知先拉取；引导重定向基于 store 缓存（可能陈旧）时刷新重算一次；
  // 每次导航最多刷新一次，网络失败不阻塞导航
  const redirect = await resolveGuardRedirectWithRefresh(guardInput, () => onboardingStore.refresh());
  if (redirect !== null) {
    next(redirect);
  } else {
    next();
  }
});

router.afterEach(() => {
  clearRouteLoadRecoveryMarker();
});

router.onError((error, to) => {
  if (recoverFromRouteLoadError(error, window, to.fullPath)) return;
  console.error("[router] navigation failed", error);
});

export default router;
