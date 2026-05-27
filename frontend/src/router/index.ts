import { createRouter, createWebHistory } from "vue-router";
import { getToken } from "@/utils/token";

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
      redirect: "/profile/chat",
      children: [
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
          component: () => import("@/views/knowledge/KnowledgeView.vue"),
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
          path: "learning/:courseId/node/:nodeId",
          name: "node-study",
          component: () => import("@/views/learning/NodeStudyView.vue"),
        },
        {
          path: "tutor",
          name: "tutor",
          component: () => import("@/views/tutor/TutorView.vue"),
        },
      ],
    },
  ],
});

router.beforeEach((to, _from, next) => {
  const token = getToken();

  if (to.meta.requiresAuth && !token) {
    next("/login");
  } else if (to.meta.guest && token) {
    next("/profile/chat");
  } else {
    next();
  }
});

export default router;
