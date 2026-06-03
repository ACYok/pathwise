<script setup lang="ts">
import { ref, computed, onMounted } from "vue";
import { useRouter } from "vue-router";
import {
  CrownOutlined,
  UserOutlined,
  BookOutlined,
  ApartmentOutlined,
  PlayCircleOutlined,
  FireOutlined,
  CalendarOutlined,
  RiseOutlined,
  TrophyOutlined,
  RightOutlined,
} from "@ant-design/icons-vue";
import client from "@/api/client";
import type { ApiResponse } from "@/types/auth";
import { useAuthStore } from "@/stores/auth";
import { useProfileStore } from "@/stores/profile";
import { getCurrentPath, getCourseProgress, type CourseProgress } from "@/api/path";
import { getCourseAssessment, type CourseAssessmentResult } from "@/api/assessment";
import { listMaterials } from "@/api/knowledge";
import { getGraphData } from "@/api/knowledgeGraph";

const router = useRouter();
const authStore = useAuthStore();
const profileStore = useProfileStore();

const loading = ref(true);
const progress = ref<CourseProgress | null>(null);
const assessment = ref<CourseAssessmentResult | null>(null);
const materialCount = ref(0);
const hasGraph = ref(false);
const hasProfile = computed(() => profileStore.hasProfile);

// 学习日历 mock 数据（后端 API 就绪后替换）
const calendarData = ref<{ date: string; count: number }[]>([]);

// 连续学习天数
const streakDays = ref(0);
const totalStudyDays = ref(0);

const isNewUser = computed(() => {
  return !hasProfile.value && !progress.value;
});

// 引导步骤
const guideSteps = computed(() => [
  {
    title: "采集画像",
    icon: UserOutlined,
    desc: "与 AI 导师对话，生成你的个性化学习画像",
    path: "/profile/chat",
    done: hasProfile.value,
  },
  {
    title: "上传教材",
    icon: BookOutlined,
    desc: "上传课程教材，自动解析为结构化知识点",
    path: "/knowledge",
    done: materialCount.value > 0,
  },
  {
    title: "构建图谱",
    icon: ApartmentOutlined,
    desc: "基于教材自动构建知识图谱，理清知识结构",
    path: "/knowledge-graph",
    done: hasGraph.value,
  },
  {
    title: "开始学习",
    icon: PlayCircleOutlined,
    desc: "生成个性化学习路径，开始你的学习之旅",
    path: "/learning/1",
    done: progress.value !== null,
  },
]);

const progressPercent = computed(() => {
  if (!progress.value || progress.value.total_nodes_count === 0) return 0;
  return Math.round((progress.value.completed_nodes_count / progress.value.total_nodes_count) * 100);
});

const greeting = computed(() => {
  const hour = new Date().getHours();
  if (hour < 12) return "早上好";
  if (hour < 18) return "下午好";
  return "晚上好";
});

onMounted(async () => {
  if (!authStore.user) await authStore.fetchUser();

  // 从 API 加载画像数据（刷新不丢失）
  if (!profileStore.profile) {
    try {
      const profileRes = await client.get<ApiResponse<any>>("/api/profile/me");
      if (profileRes.data.code === 0 && profileRes.data.data) {
        profileStore.setProfile(profileRes.data.data);
      }
    } catch { /* ignore */ }
  }

  try {
    // 并行加载数据
    const [pathRes, assessmentRes, materialsRes, graphRes] = await Promise.allSettled([
      getCurrentPath(1).catch(() => null),
      getCourseAssessment(1).catch(() => null),
      listMaterials().catch(() => null),
      getGraphData().catch(() => null),
    ]);

    if (pathRes.status === "fulfilled" && pathRes.value?.data?.code === 0) {
      const pathData = pathRes.value.data.data;
      if (pathData) {
        const progRes = await getCourseProgress(1).catch(() => null);
        if (progRes?.data?.code === 0) {
          progress.value = progRes.data.data;
        }
      }
    }

    if (assessmentRes.status === "fulfilled" && assessmentRes.value?.data?.code === 0) {
      assessment.value = assessmentRes.value.data.data;
    }

    if (materialsRes.status === "fulfilled" && materialsRes.value?.data?.code === 0) {
      materialCount.value = (materialsRes.value.data.data || []).length;
    }

    if (graphRes.status === "fulfilled" && graphRes.value?.data?.code === 0) {
      hasGraph.value = (graphRes.value.data.data?.nodes || []).length > 0;
    }
  } finally {
    loading.value = false;
  }
});
</script>

<template>
  <div class="dashboard-root">
    <a-spin :spinning="loading">
      <!-- ═══════ 问候栏 ═══════ -->
      <div class="greeting-section">
        <div class="greeting-text">
          <h1 class="greeting-title">
            {{ greeting }}，{{ authStore.user?.nickname || authStore.user?.username || "同学" }}！
          </h1>
          <p class="greeting-subtitle">
            <FireOutlined v-if="streakDays > 0" style="color: #f59e0b; margin-right: 4px;" />
            <span v-if="streakDays > 0">连续学习 {{ streakDays }} 天，继续保持！</span>
            <span v-else>准备好今天的学习了吗？</span>
          </p>
        </div>
      </div>

      <!-- ═══════ 状态 A：新用户引导 ═══════ -->
      <template v-if="isNewUser">
        <div class="welcome-card">
          <div class="welcome-icon">
            <CrownOutlined />
          </div>
          <h2>欢迎来到智学</h2>
          <p class="welcome-desc">
            这是一个基于 AI 多智能体的个性化学习平台。<br />
            完成以下四个步骤，开启你的专属学习之旅。
          </p>
        </div>

        <div class="guide-steps">
          <div
            v-for="(step, idx) in guideSteps"
            :key="step.title"
            class="guide-step"
            :class="{ done: step.done, current: !step.done && (idx === 0 || guideSteps[idx - 1].done) }"
          >
            <div class="step-number">
              <component :is="step.icon" v-if="step.done" />
              <span v-else>{{ idx + 1 }}</span>
            </div>
            <div class="step-info">
              <h3 class="step-title">{{ step.title }}</h3>
              <p class="step-desc">{{ step.desc }}</p>
            </div>
            <div class="step-action">
              <a-tag v-if="step.done" color="success">已完成</a-tag>
              <a-tag v-else-if="idx > 0 && !guideSteps[idx - 1].done" color="default">待解锁</a-tag>
              <a-button
                v-else
                type="primary"
                size="small"
                @click="router.push(step.path)"
              >
                开始 <RightOutlined />
              </a-button>
            </div>
          </div>
        </div>
      </template>

      <!-- ═══════ 状态 B：用户数据概览 ═══════ -->
      <template v-else>
        <!-- 统计卡片 -->
        <div class="stats-grid">
          <div class="stat-card">
            <div class="stat-icon" style="background: #eff3ff;">
              <PlayCircleOutlined style="color: #4f6ef6; font-size: 22px;" />
            </div>
            <div class="stat-info">
              <span class="stat-value">{{ progressPercent }}%</span>
              <span class="stat-label">学习进度</span>
            </div>
            <div class="stat-bar">
              <div class="stat-bar-fill" :style="{ width: progressPercent + '%' }" />
            </div>
          </div>

          <div class="stat-card">
            <div class="stat-icon" style="background: #fef3c7;">
              <BookOutlined style="color: #f59e0b; font-size: 22px;" />
            </div>
            <div class="stat-info">
              <span class="stat-value">
                {{ progress?.completed_nodes_count ?? 0 }} / {{ progress?.total_nodes_count ?? 0 }}
              </span>
              <span class="stat-label">完成节点</span>
            </div>
            <div class="stat-bar">
              <div class="stat-bar-fill warning" :style="{ width: progressPercent + '%' }" />
            </div>
          </div>

          <div class="stat-card">
            <div class="stat-icon" style="background: #f0fdf4;">
              <TrophyOutlined style="color: #22c55e; font-size: 22px;" />
            </div>
            <div class="stat-info">
              <span class="stat-value">{{ assessment?.overall_score ?? '--' }}<span v-if="assessment" class="stat-unit">分</span></span>
              <span class="stat-label">掌握度</span>
            </div>
            <div v-if="assessment" class="stat-bar">
              <div class="stat-bar-fill success" :style="{ width: (assessment.overall_score ?? 0) + '%' }" />
            </div>
          </div>

          <div class="stat-card">
            <div class="stat-icon" style="background: #fce7f3;">
              <CalendarOutlined style="color: #ec4899; font-size: 22px;" />
            </div>
            <div class="stat-info">
              <span class="stat-value">{{ totalStudyDays || '--' }}</span>
              <span class="stat-label">学习天数</span>
            </div>
          </div>
        </div>

        <!-- 继续学习 + 推荐 -->
        <div class="main-grid">
          <!-- 继续学习 -->
          <div class="continue-card" v-if="progress" @click="router.push('/learning/1')">
            <div class="continue-bg" />
            <div class="continue-content">
              <div class="continue-icon">
                <PlayCircleOutlined />
              </div>
              <div class="continue-info">
                <span class="continue-label">继续学习</span>
                <span class="continue-course">机器学习</span>
                <span class="continue-progress">
                  已完成 {{ progress.completed_nodes_count }} / {{ progress.total_nodes_count }} 个节点
                </span>
              </div>
              <RightOutlined class="continue-arrow" />
            </div>
          </div>

          <!-- 推荐复习（有评估数据时显示） -->
          <div v-if="assessment?.weakness_areas?.length" class="review-card">
            <h4>需要复习</h4>
            <div class="review-tags">
              <a-tag
                v-for="(item, idx) in assessment.weakness_areas"
                :key="idx"
                color="warning"
                style="cursor: pointer; margin: 4px;"
              >
                {{ item }}
              </a-tag>
            </div>
          </div>
        </div>

        <!-- 最近活动 -->
        <div class="activity-card" v-if="progress">
          <div class="card-header">
            <h4>最近活动</h4>
            <a-button type="link" size="small" @click="router.push('/statistics')">
              查看全部 <RightOutlined />
            </a-button>
          </div>
          <div v-if="progress.completed_nodes_count > 0" class="activity-list">
            <div class="activity-item">
              <div class="activity-dot success" />
              <span class="activity-text">
                已完成 <strong>{{ progress.completed_nodes_count }}</strong> 个学习节点
              </span>
              <span class="activity-time" v-if="progress.completed_at">
                {{ new Date(progress.completed_at).toLocaleDateString() }}
              </span>
            </div>
            <div class="activity-item" v-if="assessment">
              <div class="activity-dot primary" />
              <span class="activity-text">
                课程评估得分 <strong>{{ assessment.overall_score }} 分</strong>
              </span>
            </div>
          </div>
          <a-empty
            v-else
            description="开始学习后，这里会显示你的最近活动"
            :image-style="{ height: '48px' }"
          />
        </div>
      </template>
    </a-spin>
  </div>
</template>

<style scoped>
.dashboard-root {
  max-width: var(--space-content-max-width);
  margin: 0 auto;
}

/* ═══════ 问候栏 ═══════ */
.greeting-section {
  margin-bottom: 32px;
}

.greeting-title {
  font-size: var(--text-2xl);
  font-weight: 700;
  margin: 0 0 4px 0;
  color: var(--color-text-primary);
}

.greeting-subtitle {
  font-size: var(--text-base);
  color: var(--color-text-secondary);
  margin: 0;
}

/* ═══════ 新用户欢迎 ═══════ */
.welcome-card {
  text-align: center;
  padding: 48px 24px;
  background: linear-gradient(135deg, #eff3ff 0%, #dce5ff 100%);
  border-radius: var(--radius-xl);
  margin-bottom: 32px;
}

.welcome-icon {
  width: 72px;
  height: 72px;
  border-radius: var(--radius-full);
  background: linear-gradient(135deg, var(--color-primary-500), var(--color-primary-600));
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 32px;
  color: #fff;
  margin: 0 auto 20px;
  box-shadow: 0 8px 24px rgba(79, 110, 246, 0.3);
}

.welcome-card h2 {
  font-size: var(--text-2xl);
  margin: 0 0 8px 0;
}

.welcome-desc {
  color: var(--color-text-secondary);
  line-height: 1.8;
  margin: 0;
}

/* ═══════ 引导步骤 ═══════ */
.guide-steps {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.guide-step {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 20px;
  background: var(--color-bg-card);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-xs);
  border: 1.5px solid var(--color-border-light);
  transition: all var(--transition-fast);
}

.guide-step.current {
  border-color: var(--color-primary-300);
  box-shadow: var(--shadow-sm), 0 0 0 3px rgba(79, 110, 246, 0.08);
}

.guide-step.done {
  opacity: 0.7;
}

.step-number {
  width: 44px;
  height: 44px;
  border-radius: var(--radius-full);
  background: var(--color-border-light);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: var(--text-lg);
  font-weight: 700;
  color: var(--color-text-muted);
  flex-shrink: 0;
}

.guide-step.done .step-number {
  background: var(--color-success-light);
  color: var(--color-success);
  font-size: 18px;
}

.guide-step.current .step-number {
  background: var(--color-primary-500);
  color: #fff;
}

.step-info {
  flex: 1;
}

.step-title {
  font-size: var(--text-base);
  font-weight: 600;
  margin: 0 0 2px 0;
}

.step-desc {
  font-size: var(--text-sm);
  color: var(--color-text-muted);
  margin: 0;
}

.step-action {
  flex-shrink: 0;
}

/* ═══════ 统计卡片 ═══════ */
.stats-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
  margin-bottom: 24px;
}

.stat-card {
  background: var(--color-bg-card);
  border-radius: var(--radius-md);
  padding: 20px;
  box-shadow: var(--shadow-xs);
}

.stat-icon {
  width: 44px;
  height: 44px;
  border-radius: var(--radius-md);
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 12px;
}

.stat-info {
  margin-bottom: 12px;
}

.stat-value {
  font-size: var(--text-2xl);
  font-weight: 700;
  color: var(--color-text-primary);
  display: block;
}

.stat-unit {
  font-size: var(--text-base);
  font-weight: 500;
  color: var(--color-text-secondary);
}

.stat-label {
  font-size: var(--text-sm);
  color: var(--color-text-muted);
  margin-top: 2px;
  display: block;
}

.stat-bar {
  height: 4px;
  background: var(--color-border-light);
  border-radius: var(--radius-full);
  overflow: hidden;
}

.stat-bar-fill {
  height: 100%;
  background: var(--color-primary-500);
  border-radius: var(--radius-full);
  transition: width var(--transition-slow);
}

.stat-bar-fill.warning {
  background: var(--color-warning);
}

.stat-bar-fill.success {
  background: var(--color-success);
}

/* ═══════ 主网格 ═══════ */
.main-grid {
  display: grid;
  grid-template-columns: 1.5fr 1fr;
  gap: 16px;
  margin-bottom: 24px;
}

/* 继续学习卡片 */
.continue-card {
  position: relative;
  border-radius: var(--radius-lg);
  overflow: hidden;
  cursor: pointer;
  box-shadow: var(--shadow-sm);
  transition: all var(--transition-fast);
}

.continue-card:hover {
  box-shadow: var(--shadow-md);
  transform: translateY(-2px);
}

.continue-bg {
  position: absolute;
  inset: 0;
  background: linear-gradient(135deg, var(--color-primary-500), var(--color-primary-600));
  opacity: 0.06;
}

.continue-content {
  position: relative;
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 24px;
  background: var(--color-bg-card);
}

.continue-icon {
  width: 52px;
  height: 52px;
  border-radius: var(--radius-md);
  background: linear-gradient(135deg, var(--color-primary-500), var(--color-primary-600));
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 22px;
  color: #fff;
  flex-shrink: 0;
}

.continue-info {
  flex: 1;
}

.continue-label {
  font-size: var(--text-xs);
  color: var(--color-primary-500);
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 1px;
}

.continue-course {
  display: block;
  font-size: var(--text-lg);
  font-weight: 600;
  color: var(--color-text-primary);
  margin: 2px 0;
}

.continue-progress {
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}

.continue-arrow {
  font-size: 18px;
  color: var(--color-text-muted);
  flex-shrink: 0;
}

/* 推荐复习 */
.review-card {
  background: var(--color-warning-light);
  border-radius: var(--radius-lg);
  padding: 20px;
  box-shadow: var(--shadow-xs);
}

.review-card h4 {
  font-size: var(--text-base);
  margin: 0 0 12px 0;
  color: #92400e;
}

/* 活动卡片 */
.activity-card {
  background: var(--color-bg-card);
  border-radius: var(--radius-lg);
  padding: 20px;
  box-shadow: var(--shadow-xs);
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.card-header h4 {
  font-size: var(--text-base);
  margin: 0;
}

.activity-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.activity-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 0;
  border-bottom: 1px solid var(--color-border-light);
}

.activity-item:last-child {
  border-bottom: none;
}

.activity-dot {
  width: 8px;
  height: 8px;
  border-radius: var(--radius-full);
  flex-shrink: 0;
}

.activity-dot.success {
  background: var(--color-success);
}

.activity-dot.primary {
  background: var(--color-primary-500);
}

.activity-text {
  flex: 1;
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}

.activity-time {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

/* ═══════ 响应式 ═══════ */
@media (max-width: 900px) {
  .stats-grid {
    grid-template-columns: repeat(2, 1fr);
  }

  .main-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 600px) {
  .stats-grid {
    grid-template-columns: 1fr;
  }
}
</style>
