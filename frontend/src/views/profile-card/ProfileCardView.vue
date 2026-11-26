<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import type { Component } from "vue";
import { useRouter } from "vue-router";
import { Modal, message } from "ant-design-vue";
import VChart from "vue-echarts";
import { use } from "echarts/core";
import { RadarChart } from "echarts/charts";
import { TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import type { EChartsOption } from "echarts";
import {
  AimOutlined,
  BookOutlined,
  BulbOutlined,
  CalendarOutlined,
  CheckCircleFilled,
  ClockCircleFilled,
  ClockCircleOutlined,
  DeleteOutlined,
  EditOutlined,
  ExperimentOutlined,
  EyeOutlined,
  IdcardOutlined,
  InfoCircleOutlined,
  MinusCircleFilled,
  PlusOutlined,
  RiseOutlined,
  RocketOutlined,
  StarFilled,
  ThunderboltOutlined,
  UserOutlined,
  WarningOutlined,
} from "@ant-design/icons-vue";
import { useAuthStore } from "@/stores/auth";
import { useProfileStore } from "@/stores/profile";
import { useCourseStore } from "@/stores/course";
import {
  createLearningGoal,
  deleteLearningGoal,
  getMyProfile,
  getProfileDashboard,
  updateLearningGoal,
  type LearningGoalStatus,
  type MyProfileData,
  type ProfileDashboardData,
  type ProfileDashboardGoal,
} from "@/api/profile";
import { getUserDisplayName } from "@/views/login/loginAccount";
import { isLearningProfileComplete } from "@/lib/profileCompletionGate";
import { resolveProfileCourseId } from "@/lib/profileCourseView";

use([RadarChart, TooltipComponent, CanvasRenderer]);

const authStore = useAuthStore();
const profileStore = useProfileStore();
const courseStore = useCourseStore();
const router = useRouter();

const loading = ref(true);
const loadError = ref("");
const myProfile = ref<MyProfileData | null>(null);
const selectedCourseId = ref<number | null>(null);
const courseLoadError = ref("");
const courseLoading = ref(false);
const dashboard = ref<ProfileDashboardData | null>(null);
const radarFilter = ref("all");
const goalModalOpen = ref(false);
const goalSaving = ref(false);
const goalForm = reactive({
  title: "",
  note: "",
  deadline: "",
});

let dashboardRequestSeq = 0;

const profile = computed(() => myProfile.value ?? profileStore.profile);
const profileReady = computed(() => isLearningProfileComplete(profile.value));
const courseOptions = computed(() =>
  courseStore.courses.map((course) => ({ value: course.id, label: course.name || "未命名课程" })),
);
const hasCourses = computed(() => courseStore.courses.length > 0);
const displayName = computed(() => getUserDisplayName(authStore.user) || "同学");
const avatarLetter = computed(() => displayName.value.slice(0, 1).toUpperCase());
const joinedAt = computed(() => {
  const date = profile.value?.created_at || authStore.user?.created_at;
  return date ? new Date(date).toLocaleDateString("zh-CN") : "暂无记录";
});
const overallScore = computed(() => dashboard.value?.summary.overall_score ?? null);

interface ProfileItem {
  icon: Component;
  label: string;
  value: string;
  tone: "green" | "violet" | "blue" | "amber" | "red";
  wide?: boolean;
}

const overviewItems = computed<ProfileItem[]>(() => [
  {
    icon: BookOutlined,
    label: "专业",
    value: profile.value?.major || "未设置",
    tone: "green",
  },
  {
    icon: UserOutlined,
    label: "年级",
    value: profile.value?.grade || "未设置",
    tone: "violet",
  },
  {
    icon: EyeOutlined,
    label: "学习风格",
    value: profile.value?.cognitive_style || "未设置",
    tone: "blue",
  },
  {
    icon: ClockCircleOutlined,
    label: "学习安排",
    value: profile.value?.learning_pace || "未设置",
    tone: "amber",
  },
  {
    icon: ExperimentOutlined,
    label: "实践水平",
    value: dashboard.value
      ? dashboard.value.summary.practice_level || "待评估"
      : "选择课程后查看",
    tone: "violet",
  },
  {
    icon: StarFilled,
    label: "综合评估",
    value:
      overallScore.value !== null
        ? `${overallScore.value} 分`
        : dashboard.value
          ? "待评估"
          : "选择课程后查看",
    tone: "red",
  },
]);

const detailItems = computed<ProfileItem[]>(() => [
  {
    icon: BulbOutlined,
    label: "知识基础",
    value: profile.value?.knowledge_base || "未设置",
    tone: "green",
    wide: true,
  },
  {
    icon: RiseOutlined,
    label: "认知风格",
    value: profile.value?.cognitive_style || "未设置",
    tone: "violet",
  },
  {
    icon: AimOutlined,
    label: "学习目标",
    value: profile.value?.learning_goal || "未设置",
    tone: "blue",
    wide: true,
  },
  {
    icon: WarningOutlined,
    label: "易错点",
    value: profile.value?.weak_points || "暂无数据",
    tone: "red",
  },
  {
    icon: ThunderboltOutlined,
    label: "资源偏好",
    value: profile.value?.resource_preference || "未设置",
    tone: "amber",
  },
  {
    icon: ClockCircleOutlined,
    label: "学习节奏",
    value: profile.value?.learning_pace || "未设置",
    tone: "green",
  },
  {
    icon: CalendarOutlined,
    label: "活跃天数",
    value: dashboard.value
      ? dashboard.value.summary.study_days
        ? `${dashboard.value.summary.study_days} 天`
        : "暂无记录"
      : "选择课程后查看",
    tone: "blue",
  },
  {
    icon: ExperimentOutlined,
    label: "实践水平",
    value: dashboard.value
      ? dashboard.value.summary.practice_level || "待评估"
      : "选择课程后查看",
    tone: "violet",
  },
]);

const RADAR_CATEGORY_KEYS = ["concept", "theory", "algorithm", "technique", "tool"] as const;

const filteredRadarData = computed(() => {
  const radarData = dashboard.value?.radar;
  if (!radarData?.dimensions.length) return null;

  if (radarFilter.value === "all") return radarData;

  const idx = RADAR_CATEGORY_KEYS.indexOf(radarFilter.value as typeof RADAR_CATEGORY_KEYS[number]);
  if (idx === -1) return radarData;

  return {
    dimensions: [radarData.dimensions[idx]],
    requirement: [radarData.requirement[idx]],
    mastery: [radarData.mastery[idx]],
    sample_counts: [radarData.sample_counts[idx]],
    max: radarData.max,
  };
});

const radarOption = computed<EChartsOption>(() => {
  const radarData = filteredRadarData.value;
  if (!radarData?.dimensions.length) return {};

  const isSingle = radarData.dimensions.length === 1;

  return {
    animationDuration: 650,
    tooltip: { trigger: "item" },
    radar: {
      indicator: radarData.dimensions.map((name) => ({ name, max: radarData.max })),
      center: ["50%", "51%"],
      radius: isSingle ? "55%" : "68%",
      splitNumber: 5,
      shape: "polygon",
      axisName: {
        color: "#667085",
        fontSize: isSingle ? 14 : 12,
        lineHeight: 18,
      },
      axisLine: { lineStyle: { color: "#dce6e0" } },
      splitLine: { lineStyle: { color: "#dce6e0" } },
      splitArea: {
        areaStyle: {
          color: Array.from({ length: 5 }, (_, i) =>
            `rgba(45, 140, 94, ${0.015 * (i + 1)})`,
          ),
        },
      },
    },
    series: [
      {
        type: "radar",
        symbolSize: isSingle ? 8 : 5,
        data: [
          {
            value: radarData.mastery,
            name: "当前掌握",
            lineStyle: { color: "#2d8c5e", width: 2.2 },
            itemStyle: { color: "#2d8c5e" },
            areaStyle: { color: "rgba(45, 140, 94, 0.18)" },
          },
          {
            value: radarData.requirement,
            name: "课程要求",
            lineStyle: { color: "#f0ad4e", width: 1.8, type: "dashed" },
            itemStyle: { color: "#f0ad4e" },
            areaStyle: { color: "rgba(240, 173, 78, 0.05)" },
          },
        ],
      },
    ],
  };
});

const hasRadarData = computed(() => {
  const data = filteredRadarData.value;
  return !!data && (data.sample_counts || []).some((count) => count > 0);
});
const weaknessList = computed(() =>
  (dashboard.value?.weaknesses || []).slice(0, 4).map((item, index) => ({
    ...item,
    rank: index + 1,
  })),
);
const goals = computed(() => dashboard.value?.goals || []);

const goalStatusConfig: Record<
  LearningGoalStatus,
  { color: string; bg: string; icon: Component; label: string }
> = {
  completed: {
    color: "#2d8c5e",
    bg: "#e8f5ee",
    icon: CheckCircleFilled,
    label: "已完成",
  },
  in_progress: {
    color: "#3b82f6",
    bg: "#edf5ff",
    icon: ClockCircleFilled,
    label: "进行中",
  },
  not_started: {
    color: "#98a2b3",
    bg: "#f2f4f7",
    icon: MinusCircleFilled,
    label: "未开始",
  },
};

const patternVisuals: Record<string, { color: string; icon: Component }> = {
  concept: { color: "#ef5b78", icon: BulbOutlined },
  detail: { color: "#f59e0b", icon: ExperimentOutlined },
  transfer: { color: "#8b5cf6", icon: ThunderboltOutlined },
  application: { color: "#3b82f6", icon: RiseOutlined },
};
const errorPatterns = computed(() =>
  (dashboard.value?.error_patterns || []).map((item) => ({
    ...item,
    color: patternVisuals[item.key]?.color || "#2d8c5e",
    icon: patternVisuals[item.key]?.icon || WarningOutlined,
  })),
);
const aiSuggestion = computed(
  () => dashboard.value?.suggestion.summary || "完成评估后生成学习建议。",
);
const suggestionActions = computed(() => dashboard.value?.suggestion.action_items || []);
const learningProgress = computed(() => dashboard.value?.summary.progress_percent || 0);

function masteryBarColor(value: number) {
  if (value < 35) return "#ef5b78";
  if (value < 60) return "#f59e0b";
  return "#2d8c5e";
}

async function loadUserProfile() {
  loadError.value = "";
  if (!authStore.user) await authStore.fetchUser();
  if (!authStore.user) {
    router.push("/login");
    return;
  }

  try {
    const response = await getMyProfile();
    if (response.data.code !== 0) throw new Error(response.data.message || "学习画像加载失败");
    myProfile.value = response.data.data;
    if (myProfile.value && isLearningProfileComplete(myProfile.value)) {
      profileStore.setProfile(myProfile.value);
    } else {
      profileStore.clearProfile();
    }
  } catch (error) {
    myProfile.value = null;
    loadError.value = error instanceof Error ? error.message : "学习画像加载失败";
  }
}

async function loadCourseDashboard(courseId: number) {
  const seq = ++dashboardRequestSeq;
  courseLoadError.value = "";
  courseLoading.value = true;
  dashboard.value = null;
  try {
    const response = await getProfileDashboard(courseId);
    if (seq !== dashboardRequestSeq) return;
    if (response.data.code !== 0 || !response.data.data) {
      throw new Error(response.data.message || "课程学习表现加载失败");
    }
    dashboard.value = response.data.data;
    if (isLearningProfileComplete(response.data.data.profile)) {
      profileStore.setProfile(response.data.data.profile);
    }
  } catch (error) {
    if (seq !== dashboardRequestSeq) return;
    dashboard.value = null;
    courseLoadError.value =
      error instanceof Error ? error.message : "课程学习表现加载失败";
  } finally {
    if (seq === dashboardRequestSeq) courseLoading.value = false;
  }
}

function goToCourses() {
  router.push("/courses");
}

async function reloadDashboard() {
  if (!selectedCourseId.value) return;
  await loadCourseDashboard(selectedCourseId.value);
}

async function retryLoad() {
  loading.value = true;
  try {
    await courseStore.fetchCourses();
    await loadUserProfile();
    if (selectedCourseId.value === null) {
      selectedCourseId.value = resolveProfileCourseId(
        courseStore.courses,
        courseStore.activeCourseId,
      );
    }
    if (selectedCourseId.value) await loadCourseDashboard(selectedCourseId.value);
  } finally {
    loading.value = false;
  }
}

function openGoalModal() {
  goalForm.title = "";
  goalForm.note = "";
  goalForm.deadline = "";
  goalModalOpen.value = true;
}

async function submitGoal() {
  if (!goalForm.title.trim()) {
    message.warning("请输入学习目标");
    return;
  }
  if (!selectedCourseId.value) return;
  goalSaving.value = true;
  try {
    const response = await createLearningGoal(selectedCourseId.value, {
      title: goalForm.title.trim(),
      note: goalForm.note.trim() || null,
      deadline: goalForm.deadline
        ? new Date(`${goalForm.deadline}T23:59:59`).toISOString()
        : null,
    });
    if (response.data.code !== 0) throw new Error(response.data.message);
    await reloadDashboard();
    goalModalOpen.value = false;
    message.success("学习目标已创建");
  } catch (error) {
    message.error(error instanceof Error ? error.message : "目标创建失败");
  } finally {
    goalSaving.value = false;
  }
}

async function toggleGoal(goal: ProfileDashboardGoal) {
  if (!goal.editable || goal.id === null) return;
  const status: LearningGoalStatus =
    goal.status === "completed" ? "in_progress" : "completed";
  try {
    const response = await updateLearningGoal(goal.id, { status });
    if (response.data.code !== 0) throw new Error(response.data.message);
    await reloadDashboard();
    message.success(status === "completed" ? "目标已完成" : "目标已重新开启");
  } catch (error) {
    message.error(error instanceof Error ? error.message : "目标更新失败");
  }
}

function removeGoal(goal: ProfileDashboardGoal) {
  if (!goal.editable || goal.id === null) return;
  Modal.confirm({
    title: "删除学习目标",
    content: `确定删除“${goal.title}”吗？`,
    okText: "删除",
    okType: "danger",
    cancelText: "取消",
    async onOk() {
      try {
        const response = await deleteLearningGoal(goal.id as number);
        if (response.data.code !== 0) throw new Error(response.data.message);
        await reloadDashboard();
        message.success("学习目标已删除");
      } catch (error) {
        message.error(error instanceof Error ? error.message : "目标删除失败");
        throw error;
      }
    },
  });
}

onMounted(async () => {
  loading.value = true;
  try {
    await courseStore.fetchCourses();
    await loadUserProfile();
    selectedCourseId.value = resolveProfileCourseId(
      courseStore.courses,
      courseStore.activeCourseId,
    );
  } finally {
    loading.value = false;
  }
});

// 页内切换课程时重新加载课程级学习表现，只接受最新一次响应
watch(selectedCourseId, (courseId) => {
  if (courseId === null) {
    dashboard.value = null;
    courseLoadError.value = "";
    return;
  }
  void loadCourseDashboard(courseId);
});
</script>

<template>
  <div class="profile-page">
    <a-spin :spinning="loading">
      <section v-if="loadError && !loading" class="load-error" role="alert">
        <div>
          <strong>学习画像暂时无法加载</strong>
          <span>{{ loadError }}</span>
        </div>
        <a-button type="primary" @click="retryLoad">重新加载</a-button>
      </section>

      <div v-else-if="!profileReady && !loading" class="empty-state">
        <div class="empty-state__icon"><IdcardOutlined /></div>
        <h2>尚未完成画像采集</h2>
        <p>新账号暂无学习画像。请先完成画像采集，系统会据此生成学习路径、推荐资源和学习建议。</p>
        <a-button type="primary" size="large" @click="router.push('/profile/chat')">
          前往画像采集
        </a-button>
      </div>

      <template v-else-if="profileReady && !loading">
        <section class="panel profile-overview">
          <div class="panel-heading">
            <h1 class="panel-title">
              <span class="title-mark" />
              我的学习画像
              <InfoCircleOutlined class="title-info" />
            </h1>
            <a-button type="primary" class="refresh-button" @click="router.push('/profile/chat')">
              <template #icon><EditOutlined /></template>
              更新画像
            </a-button>
          </div>

          <div class="overview-layout">
            <aside class="identity-card">
              <div class="avatar-ring">
                <a-avatar :size="82" class="profile-avatar">{{ avatarLetter }}</a-avatar>
              </div>
              <div class="identity-name">
                {{ displayName }}
                <span v-if="dashboard" class="level-badge">Lv.{{ dashboard.summary.level || 1 }}</span>
              </div>
              <div class="identity-meta">学号：{{ authStore.user?.id || "暂无" }}</div>
              <div class="identity-meta">加入时间：{{ joinedAt }}</div>
              <div v-if="dashboard" class="identity-progress">
                <div class="identity-progress__label">
                  <span>学习进度</span>
                  <strong>{{ learningProgress }}%</strong>
                </div>
                <div class="mini-progress">
                  <span :style="{ width: `${learningProgress}%` }" />
                </div>
              </div>
            </aside>

            <div class="overview-content">
              <div class="overview-grid">
                <article
                  v-for="item in overviewItems"
                  :key="item.label"
                  class="overview-item"
                >
                  <span class="profile-icon" :class="`tone-${item.tone}`">
                    <component :is="item.icon" />
                  </span>
                  <span class="profile-copy">
                    <span class="profile-label">{{ item.label }}</span>
                    <strong class="profile-value">{{ item.value }}</strong>
                  </span>
                </article>
              </div>

              <div class="trait-strip">
                <article
                  v-for="item in detailItems"
                  :key="item.label"
                  class="trait-item"
                  :class="{ 'trait-item--wide': item.wide }"
                >
                  <span class="profile-icon profile-icon--small" :class="`tone-${item.tone}`">
                    <component :is="item.icon" />
                  </span>
                  <span class="profile-copy">
                    <span class="profile-label">{{ item.label }}</span>
                    <strong class="profile-value profile-value--small">{{ item.value }}</strong>
                  </span>
                </article>
              </div>
            </div>
          </div>
        </section>

        <div class="course-section-head">
          <h2 class="panel-title panel-title--small">
            <span class="title-mark" />
            课程学习表现
            <InfoCircleOutlined class="title-info" />
          </h2>
          <a-select
            v-if="hasCourses"
            v-model:value="selectedCourseId"
            class="course-select"
            :options="courseOptions"
            placeholder="选择课程"
          />
        </div>

        <section v-if="!hasCourses && courseStore.coursesError" class="load-error" role="alert">
          <div>
            <strong>课程列表加载失败</strong>
            <span>请检查网络连接后重试。</span>
          </div>
          <a-button type="primary" :loading="courseStore.loading" @click="retryLoad">
            重新加载
          </a-button>
        </section>

        <section v-else-if="!hasCourses" class="empty-state">
          <div class="empty-state__icon"><BookOutlined /></div>
          <h2>还没有选择课程</h2>
          <p>学习表现按课程展示，请先在课程中心创建或选择课程。</p>
          <a-button type="primary" size="large" @click="goToCourses">
            前往课程中心
          </a-button>
        </section>

        <section v-else-if="courseLoadError" class="load-error" role="alert">
          <div>
            <strong>课程学习表现暂时无法加载</strong>
            <span>{{ courseLoadError }}</span>
          </div>
          <a-button type="primary" @click="reloadDashboard">重新加载</a-button>
        </section>

        <a-spin v-else :spinning="courseLoading">
          <div class="content-grid content-grid--analysis">
          <section class="panel dashboard-panel">
            <div class="panel-heading panel-heading--compact">
              <h2 class="panel-title panel-title--small">
                <span class="title-mark" />
                知识掌握度
                <InfoCircleOutlined class="title-info" />
              </h2>
              <a-select v-model:value="radarFilter" class="knowledge-select">
                <a-select-option value="all">全部维度</a-select-option>
                <a-select-option value="concept">概念理解</a-select-option>
                <a-select-option value="theory">理论基础</a-select-option>
                <a-select-option value="algorithm">算法掌握</a-select-option>
                <a-select-option value="technique">技术方法</a-select-option>
                <a-select-option value="tool">工具应用</a-select-option>
              </a-select>
            </div>

            <div v-if="hasRadarData" class="radar-chart">
              <v-chart :option="radarOption" autoresize />
            </div>
            <div v-else class="chart-empty">
              <div class="chart-empty__graphic">
                <RiseOutlined />
              </div>
              <strong>暂无掌握度数据</strong>
              <span>完成节点评估后，将展示各维度掌握情况。</span>
            </div>

            <div class="chart-legend">
              <span><i class="legend-dot legend-dot--green" />当前掌握</span>
              <span><i class="legend-dot legend-dot--amber" />课程要求</span>
            </div>
          </section>

          <section class="panel dashboard-panel">
            <div class="panel-heading panel-heading--compact">
              <h2 class="panel-title panel-title--small">
                <span class="title-mark" />
                薄弱点分析
                <InfoCircleOutlined class="title-info" />
              </h2>
              <a-button type="link" class="heading-link" @click="router.push('/statistics')">
                查看全部
                <span aria-hidden="true">›</span>
              </a-button>
            </div>

            <div v-if="weaknessList.length" class="weakness-table">
              <div class="weakness-row weakness-row--header">
                <span>排名</span>
                <span>薄弱知识点</span>
                <span>难点说明</span>
                <span>掌握度</span>
                <span>操作</span>
              </div>
              <div v-for="item in weaknessList" :key="item.rank" class="weakness-row">
                <span>
                  <i class="rank-badge" :class="`rank-badge--${Math.min(item.rank, 4)}`">
                    {{ item.rank }}
                  </i>
                </span>
                <strong class="weakness-name">{{ item.name }}</strong>
                <span class="weakness-desc">{{ item.description }}</span>
                <span class="mastery-cell">
                  <span class="mastery-track">
                    <i
                      :style="{
                        width: `${item.mastery ?? 0}%`,
                        background: masteryBarColor(item.mastery ?? 0),
                      }"
                    />
                  </span>
                  <strong>{{ item.mastery !== null ? `${item.mastery}%` : "待评估" }}</strong>
                </span>
                <a-button
                  size="small"
                  class="study-button"
                  @click="router.push(`/learning/${selectedCourseId}`)"
                >
                  针对性学习
                </a-button>
              </div>
            </div>
            <div v-else class="list-empty">
              <CheckCircleFilled />
              <strong>暂未发现明显薄弱点</strong>
              <span>完成更多评估后，分析结果会持续更新。</span>
            </div>
          </section>
        </div>

        <div class="content-grid content-grid--action">
          <section class="panel dashboard-panel">
            <div class="panel-heading panel-heading--compact">
              <h2 class="panel-title panel-title--small">
                <span class="title-mark" />
                学习目标
                <InfoCircleOutlined class="title-info" />
              </h2>
              <a-button type="link" class="heading-link" @click="openGoalModal">
                新建目标 <PlusOutlined />
              </a-button>
            </div>

            <div class="goal-list">
              <article
                v-for="(goal, index) in goals"
                :key="`${goal.kind}-${goal.id ?? index}`"
                class="goal-item"
              >
                <span
                  class="goal-status-icon"
                  :class="{ 'goal-status-icon--editable': goal.editable }"
                  :style="{ color: goalStatusConfig[goal.status].color }"
                  @click="toggleGoal(goal)"
                >
                  <component :is="goalStatusConfig[goal.status].icon" />
                </span>
                <span class="goal-copy">
                  <strong>{{ goal.title }}</strong>
                  <small>{{ goal.note }}</small>
                </span>
                <span
                  class="goal-tag"
                  :style="{
                    color: goalStatusConfig[goal.status].color,
                    background: goalStatusConfig[goal.status].bg,
                  }"
                >
                  {{ goalStatusConfig[goal.status].label }}
                </span>
                <a-button
                  v-if="goal.editable"
                  type="text"
                  danger
                  class="goal-delete"
                  aria-label="删除学习目标"
                  @click="removeGoal(goal)"
                >
                  <DeleteOutlined />
                </a-button>
              </article>
            </div>
          </section>

          <section class="panel dashboard-panel">
            <div class="panel-heading panel-heading--compact">
              <h2 class="panel-title panel-title--small">
                <span class="title-mark" />
                错误模式分析与 AI 建议
                <InfoCircleOutlined class="title-info" />
              </h2>
              <a-button type="link" class="heading-link" @click="router.push('/statistics')">
                查看详情
                <span aria-hidden="true">›</span>
              </a-button>
            </div>

            <div class="diagnosis-layout">
              <div v-if="errorPatterns.length" class="error-patterns">
                <h3>高频错误类型</h3>
                <article v-for="item in errorPatterns" :key="item.label" class="error-item">
                  <span
                    class="error-item__icon"
                    :style="{ color: item.color, background: `${item.color}16` }"
                  >
                    <component :is="item.icon" />
                  </span>
                  <span class="error-item__body">
                    <span class="error-item__topline">
                      <strong>{{ item.label }}</strong>
                      <em>{{ item.percentage }}%</em>
                    </span>
                    <span class="error-track">
                      <i
                        :style="{
                          width: `${item.percentage}%`,
                          background: item.color,
                        }"
                      />
                    </span>
                  </span>
                </article>
              </div>
              <div v-else class="error-patterns error-patterns--empty">
                <CheckCircleFilled />
                <strong>暂无错误模式数据</strong>
                <span>完成节点评估后自动生成。</span>
              </div>

              <div class="ai-card">
                <div class="ai-card__title">
                  <span class="ai-orb"><BulbOutlined /></span>
                  <strong>AI 学习建议</strong>
                </div>
                <p>{{ aiSuggestion }}</p>
                <ul v-if="suggestionActions.length">
                  <li v-for="action in suggestionActions" :key="action">{{ action }}</li>
                </ul>
                <a-button block class="plan-button" @click="router.push(`/learning/${selectedCourseId}`)">
                  <template #icon><RocketOutlined /></template>
                  生成个性化学习计划
                </a-button>
              </div>
            </div>
          </section>
        </div>
        </a-spin>
      </template>
    </a-spin>

    <a-modal
      v-model:open="goalModalOpen"
      title="新建学习目标"
      :confirm-loading="goalSaving"
      ok-text="创建目标"
      cancel-text="取消"
      @ok="submitGoal"
    >
      <a-form layout="vertical" class="goal-form">
        <a-form-item label="目标名称" required>
          <a-input
            v-model:value="goalForm.title"
            :maxlength="300"
            placeholder="例如：完成决策树专题学习"
            @press-enter="submitGoal"
          />
        </a-form-item>
        <a-form-item label="目标说明">
          <a-textarea
            v-model:value="goalForm.note"
            :maxlength="2000"
            :rows="3"
            placeholder="补充目标范围、验收方式等"
          />
        </a-form-item>
        <a-form-item label="计划完成日期">
          <a-input v-model:value="goalForm.deadline" type="date" />
        </a-form-item>
      </a-form>
    </a-modal>
  </div>
</template>

<style scoped>
.profile-page {
  min-height: 100%;
  padding: 18px;
  background:
    radial-gradient(circle at 92% 3%, rgba(45, 140, 94, 0.06), transparent 24%),
    var(--color-bg-page);
}

.panel {
  background: rgba(255, 255, 255, 0.96);
  border: 1px solid rgba(225, 230, 227, 0.92);
  border-radius: 16px;
  box-shadow: 0 8px 24px rgba(24, 54, 39, 0.045);
}

.load-error {
  display: flex;
  min-height: 180px;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  padding: 28px;
  border: 1px solid #f2d6d3;
  border-radius: 16px;
  background: #fff8f7;
}

.load-error div {
  display: grid;
  gap: 5px;
}

.load-error strong {
  color: #8f352e;
  font-size: 16px;
}

.load-error span {
  color: #a66a65;
  font-size: 12px;
}

.panel-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 20px 24px 0;
}

.panel-heading--compact {
  padding-top: 18px;
}

.panel-title {
  display: flex;
  align-items: center;
  gap: 9px;
  margin: 0;
  font-size: 18px;
  line-height: 1.4;
  font-weight: 700;
  letter-spacing: -0.02em;
}

.panel-title--small {
  font-size: 17px;
}

.title-mark {
  width: 4px;
  height: 19px;
  border-radius: 4px;
  background: linear-gradient(180deg, #42b77b, #1f7d50);
  box-shadow: 0 0 0 4px rgba(45, 140, 94, 0.08);
}

.title-info {
  color: #a7b0aa;
  font-size: 13px;
}

.refresh-button {
  height: 34px;
  border-radius: 8px;
  box-shadow: 0 5px 12px rgba(45, 140, 94, 0.16);
}

.profile-overview {
  margin-bottom: 14px;
  overflow: hidden;
}

.overview-layout {
  display: grid;
  grid-template-columns: 210px minmax(0, 1fr);
  gap: 28px;
  padding: 18px 24px 24px;
}

.identity-card {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  min-height: 220px;
  padding: 18px 18px 16px;
  border-right: 1px solid #e8eeea;
}

.avatar-ring {
  display: grid;
  place-items: center;
  width: 98px;
  height: 98px;
  margin-bottom: 8px;
  border-radius: 50%;
  background: linear-gradient(145deg, #e7f6ed, #f8fbf9);
  box-shadow: inset 0 0 0 1px #d9eadf;
}

.profile-avatar {
  font-size: 32px !important;
  font-weight: 600;
  background: linear-gradient(145deg, #37a46e, #237b50) !important;
  box-shadow: 0 8px 16px rgba(45, 140, 94, 0.2);
}

.identity-name {
  display: flex;
  align-items: center;
  gap: 7px;
  margin-top: 3px;
  font-size: 16px;
  font-weight: 700;
}

.level-badge {
  padding: 1px 6px;
  border: 1px solid #83ca9f;
  border-radius: 6px;
  color: #268657;
  background: #f1fbf5;
  font-size: 11px;
  line-height: 17px;
}

.identity-meta {
  margin-top: 4px;
  color: #98a2a0;
  font-size: 12px;
}

.identity-progress {
  width: 100%;
  margin-top: auto;
  padding-top: 13px;
}

.identity-progress__label {
  display: flex;
  justify-content: space-between;
  color: #76817b;
  font-size: 11px;
}

.identity-progress__label strong {
  color: #247a4f;
}

.mini-progress,
.mastery-track,
.error-track {
  display: block;
  overflow: hidden;
  border-radius: 999px;
  background: #edf1ef;
}

.mini-progress {
  height: 5px;
  margin-top: 6px;
}

.mini-progress span {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #54bd82, #238252);
}

.overview-content {
  min-width: 0;
}

.overview-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  border-bottom: 1px solid #edf1ef;
}

.overview-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 11px;
  min-width: 0;
  padding: 10px 18px 14px 0;
}

.overview-item:not(:nth-child(3n + 1)) {
  padding-left: 18px;
}

.overview-item:not(:nth-child(3n + 1))::before {
  content: "";
  position: absolute;
  left: 0;
  width: 1px;
  height: 31px;
  background: #edf1ef;
}

.profile-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  flex: 0 0 34px;
  border-radius: 10px;
  font-size: 16px;
}

.profile-icon--small {
  width: 30px;
  height: 30px;
  flex-basis: 30px;
  border-radius: 9px;
  font-size: 14px;
}

.tone-green {
  color: #27a565;
  background: #eaf8f0;
}

.tone-violet {
  color: #8b5cf6;
  background: #f2edff;
}

.tone-blue {
  color: #3696d9;
  background: #ebf6fd;
}

.tone-amber {
  color: #f29c38;
  background: #fff4e7;
}

.tone-red {
  color: #ef5b78;
  background: #fff0f3;
}

.profile-copy {
  display: flex;
  min-width: 0;
  flex-direction: column;
}

.profile-label {
  color: #98a2a0;
  font-size: 11px;
  line-height: 1.35;
}

.profile-value {
  overflow: hidden;
  color: #344039;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.55;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.profile-value--small {
  font-size: 12px;
}

.trait-strip {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
  padding-top: 14px;
}

.trait-item {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
  padding: 8px 10px;
  border: 1px solid #edf1ef;
  border-radius: 11px;
  background: #fafcfb;
}

.trait-item--wide {
  grid-column: span 2;
}

.course-section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin: 6px 0 12px;
}

.course-section-head .panel-title--small {
  margin: 0;
}

.course-select {
  width: 200px;
}

.content-grid {
  display: grid;
  gap: 14px;
  margin-bottom: 14px;
}

.content-grid--analysis {
  grid-template-columns: minmax(420px, 0.88fr) minmax(560px, 1.12fr);
}

.content-grid--action {
  grid-template-columns: minmax(420px, 0.88fr) minmax(560px, 1.12fr);
}

.dashboard-panel {
  min-width: 0;
  min-height: 355px;
}

.knowledge-select {
  width: 140px;
}

.knowledge-select :deep(.ant-select-selector) {
  border-color: #e1e8e4 !important;
  border-radius: 8px !important;
  box-shadow: none !important;
}

.radar-chart {
  width: 100%;
  height: 270px;
  padding: 2px 14px 0;
}

.radar-chart > div {
  width: 100%;
  height: 100%;
}

.chart-legend {
  display: flex;
  justify-content: center;
  gap: 26px;
  margin: 0 24px;
  padding: 11px 0 15px;
  border-top: 1px solid #edf1ef;
  color: #667085;
  font-size: 12px;
}

.chart-legend span {
  display: flex;
  align-items: center;
  gap: 7px;
}

.legend-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.legend-dot--green {
  background: #2d8c5e;
}

.legend-dot--amber {
  background: #f0ad4e;
}

.chart-empty,
.list-empty {
  display: flex;
  min-height: 270px;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #98a2b3;
}

.chart-empty__graphic {
  display: grid;
  place-items: center;
  width: 58px;
  height: 58px;
  margin-bottom: 12px;
  border-radius: 18px;
  color: #2d8c5e;
  background: #edf8f1;
  font-size: 26px;
}

.chart-empty strong,
.list-empty strong {
  color: #667085;
  font-size: 14px;
}

.chart-empty span,
.list-empty span {
  margin-top: 5px;
  font-size: 12px;
}

.heading-link {
  display: flex;
  align-items: center;
  gap: 4px;
  padding-inline: 4px;
  color: #348f62;
  font-size: 12px;
}

.weakness-table {
  padding: 10px 24px 18px;
}

.weakness-row {
  display: grid;
  grid-template-columns: 48px minmax(120px, 1.1fr) minmax(145px, 1.4fr) minmax(130px, 0.95fr) 88px;
  align-items: center;
  gap: 12px;
  min-height: 58px;
  border-bottom: 1px solid #edf1ef;
  color: #667085;
  font-size: 12px;
}

.weakness-row--header {
  min-height: 39px;
  color: #98a2a0;
  font-size: 11px;
}

.rank-badge {
  display: inline-grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  color: #667085;
  background: #f2f4f7;
  font-size: 11px;
  font-style: normal;
  font-weight: 700;
}

.rank-badge--1 {
  color: #b7791f;
  background: #fff2c7;
}

.rank-badge--2 {
  color: #667085;
  background: #eceff2;
}

.rank-badge--3 {
  color: #a55b32;
  background: #f8e5d8;
}

.weakness-name {
  overflow: hidden;
  color: #344039;
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.weakness-desc {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mastery-cell {
  display: flex;
  align-items: center;
  gap: 9px;
}

.mastery-cell strong {
  min-width: 31px;
  color: #475467;
  font-size: 12px;
}

.mastery-track {
  width: 82px;
  height: 6px;
}

.mastery-track i,
.error-track i {
  display: block;
  height: 100%;
  border-radius: inherit;
}

.study-button {
  height: 29px;
  border-color: #9bcfb2;
  color: #268657;
  border-radius: 7px;
  font-size: 12px;
}

.study-button:hover {
  border-color: #2d8c5e !important;
  color: #247a4f !important;
  background: #f3fbf6 !important;
}

.list-empty {
  min-height: 250px;
}

.list-empty > :first-child {
  margin-bottom: 10px;
  color: #45a875;
  font-size: 32px;
}

.goal-list {
  padding: 8px 24px 17px;
}

.goal-item {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 69px;
  border-bottom: 1px solid #edf1ef;
}

.goal-item:last-child {
  border-bottom: 0;
}

.goal-status-icon {
  font-size: 20px;
}

.goal-status-icon--editable {
  cursor: pointer;
  transition: transform 0.18s ease;
}

.goal-status-icon--editable:hover {
  transform: scale(1.12);
}

.goal-copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
}

.goal-copy strong {
  overflow: hidden;
  color: #344039;
  font-size: 13px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.goal-copy small {
  margin-top: 3px;
  color: #98a2a0;
  font-size: 11px;
}

.goal-tag {
  flex: 0 0 auto;
  padding: 3px 9px;
  border-radius: 7px;
  font-size: 11px;
  font-weight: 600;
}

.goal-delete {
  width: 28px;
  height: 28px;
  flex: 0 0 28px;
}

.diagnosis-layout {
  display: grid;
  grid-template-columns: minmax(210px, 0.72fr) minmax(300px, 1.28fr);
  gap: 14px;
  padding: 10px 24px 20px;
}

.error-patterns,
.ai-card {
  min-width: 0;
  border: 1px solid #e7ece9;
  border-radius: 12px;
  background: #fbfcfc;
}

.error-patterns {
  padding: 14px;
}

.error-patterns h3 {
  margin: 0 0 10px;
  color: #667085;
  font-size: 12px;
  font-weight: 600;
}

.error-patterns--empty {
  display: flex;
  min-height: 210px;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #98a2b3;
  text-align: center;
}

.error-patterns--empty > :first-child {
  margin-bottom: 9px;
  color: #45a875;
  font-size: 28px;
}

.error-patterns--empty strong {
  color: #667085;
  font-size: 12px;
}

.error-patterns--empty span {
  margin-top: 4px;
  font-size: 10px;
}

.goal-form {
  padding-top: 8px;
}

.error-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 7px 0;
}

.error-item__icon {
  display: grid;
  place-items: center;
  width: 29px;
  height: 29px;
  flex: 0 0 29px;
  border-radius: 9px;
  font-size: 13px;
}

.error-item__body {
  min-width: 0;
  flex: 1;
}

.error-item__topline {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 5px;
}

.error-item__topline strong {
  color: #475467;
  font-size: 11px;
  font-weight: 600;
}

.error-item__topline em {
  color: #667085;
  font-size: 10px;
  font-style: normal;
}

.error-track {
  height: 4px;
}

.ai-card {
  display: flex;
  flex-direction: column;
  padding: 14px 16px 12px;
  background:
    linear-gradient(145deg, rgba(235, 247, 240, 0.88), rgba(255, 255, 255, 0.96) 48%),
    #fff;
}

.ai-card__title {
  display: flex;
  align-items: center;
  gap: 8px;
  color: #2c6f4c;
  font-size: 13px;
}

.ai-orb {
  display: grid;
  place-items: center;
  width: 27px;
  height: 27px;
  border-radius: 9px;
  color: #fff;
  background: linear-gradient(145deg, #42b77b, #247a4f);
  box-shadow: 0 5px 12px rgba(45, 140, 94, 0.18);
}

.ai-card p {
  margin: 10px 0 7px;
  color: #667085;
  font-size: 11px;
  line-height: 1.7;
}

.ai-card ul {
  display: grid;
  gap: 5px;
  margin: 0 0 10px;
  padding: 0;
  color: #475467;
  font-size: 11px;
  list-style: none;
}

.ai-card li {
  position: relative;
  padding-left: 15px;
}

.ai-card li::before {
  content: "✓";
  position: absolute;
  left: 0;
  color: #2d8c5e;
  font-weight: 700;
}

.plan-button {
  height: 31px;
  margin-top: auto;
  border-color: #c5e2d1;
  color: #277e53;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.8);
  font-size: 12px;
}

.plan-button:hover {
  border-color: #2d8c5e !important;
  color: #1f7048 !important;
  background: #fff !important;
}

.empty-state {
  display: flex;
  min-height: calc(100vh - 110px);
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
}

.empty-state__icon {
  display: grid;
  place-items: center;
  width: 88px;
  height: 88px;
  margin-bottom: 18px;
  border-radius: 28px;
  color: #2d8c5e;
  background: #e9f7ef;
  font-size: 38px;
  box-shadow: 0 12px 28px rgba(45, 140, 94, 0.12);
}

.empty-state h2 {
  margin-bottom: 6px;
  font-size: 21px;
}

.empty-state p {
  margin-bottom: 20px;
  color: #98a2b3;
}

@media (max-width: 1280px) {
  .content-grid--analysis,
  .content-grid--action {
    grid-template-columns: 1fr;
  }

  .dashboard-panel {
    min-height: 330px;
  }
}

@media (max-width: 1040px) {
  .overview-layout {
    grid-template-columns: 170px minmax(0, 1fr);
    gap: 20px;
  }

  .trait-strip {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .trait-item--wide {
    grid-column: span 1;
  }
}

@media (max-width: 820px) {
  .profile-page {
    padding: 12px;
  }

  .overview-layout {
    grid-template-columns: 1fr;
  }

  .identity-card {
    min-height: auto;
    border-right: 0;
    border-bottom: 1px solid #e8eeea;
  }

  .identity-progress {
    max-width: 280px;
    margin-top: 12px;
  }

  .overview-grid,
  .trait-strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .overview-item:nth-child(odd) {
    padding-left: 0;
  }

  .overview-item:nth-child(odd)::before {
    display: none;
  }

  .overview-item:nth-child(even) {
    padding-left: 16px;
  }

  .overview-item:nth-child(even)::before {
    display: block;
  }

  .weakness-row {
    grid-template-columns: 42px minmax(110px, 1fr) minmax(120px, 0.8fr) 84px;
  }

  .weakness-row > :nth-child(3) {
    display: none;
  }

  .diagnosis-layout {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 600px) {
  .panel-heading {
    align-items: flex-start;
    padding-inline: 16px;
  }

  .overview-layout,
  .weakness-table,
  .goal-list,
  .diagnosis-layout {
    padding-inline: 16px;
  }

  .overview-grid,
  .trait-strip {
    grid-template-columns: 1fr;
  }

  .overview-item {
    padding: 9px 0 !important;
  }

  .overview-item::before {
    display: none !important;
  }

  .weakness-row {
    grid-template-columns: 36px minmax(100px, 1fr) 92px;
  }

  .weakness-row > :nth-child(3),
  .weakness-row > :nth-child(5) {
    display: none;
  }

  .refresh-button {
    padding-inline: 10px;
  }
}
</style>
