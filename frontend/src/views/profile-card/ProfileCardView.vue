<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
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
import { getCourseProgress, type CourseProgress } from "@/api/path";
import { getCourseAssessment, type CourseAssessmentResult } from "@/api/assessment";
import client from "@/api/client";
import type { ApiResponse } from "@/types/auth";

use([RadarChart, TooltipComponent, CanvasRenderer]);

const authStore = useAuthStore();
const profileStore = useProfileStore();
const router = useRouter();

const loading = ref(true);
const progress = ref<CourseProgress | null>(null);
const assessment = ref<CourseAssessmentResult | null>(null);
const radarData = ref<{
  dimensions: string[];
  requirement: number[];
  mastery: number[];
  max: number;
} | null>(null);
const studyDays = ref(0);
const radarFilter = ref("all");

const profile = computed(() => profileStore.profile);
const displayName = computed(
  () => authStore.user?.nickname || authStore.user?.username || "同学",
);
const avatarLetter = computed(() => displayName.value.slice(0, 1).toUpperCase());
const joinedAt = computed(() => {
  const date = profile.value?.created_at || authStore.user?.created_at;
  return date ? new Date(date).toLocaleDateString("zh-CN") : "暂无记录";
});
const overallScore = computed(() => assessment.value?.overall_score ?? 0);

interface ProfileItem {
  icon: any;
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
    label: "时间偏好",
    value: profile.value?.learning_pace || "未设置",
    tone: "amber",
  },
  {
    icon: BulbOutlined,
    label: "认知类型",
    value: profile.value?.cognitive_style || "未设置",
    tone: "violet",
  },
  {
    icon: StarFilled,
    label: "综合评估",
    value: overallScore.value ? `${overallScore.value} 分` : "待评估",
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
    value: studyDays.value ? `${studyDays.value} 天` : "暂无记录",
    tone: "blue",
  },
  {
    icon: ExperimentOutlined,
    label: "实践水平",
    value: overallScore.value >= 80 ? "熟练" : overallScore.value ? "进阶中" : "待评估",
    tone: "violet",
  },
]);

const radarOption = computed<EChartsOption>(() => {
  if (!radarData.value?.dimensions.length) return {};

  return {
    animationDuration: 650,
    tooltip: { trigger: "item" },
    radar: {
      indicator: radarData.value.dimensions.map((name) => ({ name, max: 100 })),
      center: ["50%", "51%"],
      radius: "68%",
      splitNumber: 5,
      shape: "polygon",
      axisName: {
        color: "#667085",
        fontSize: 12,
        lineHeight: 18,
      },
      axisLine: { lineStyle: { color: "#dce6e0" } },
      splitLine: { lineStyle: { color: "#dce6e0" } },
      splitArea: {
        areaStyle: {
          color: [
            "rgba(45, 140, 94, 0.015)",
            "rgba(45, 140, 94, 0.03)",
            "rgba(45, 140, 94, 0.045)",
            "rgba(45, 140, 94, 0.06)",
            "rgba(45, 140, 94, 0.075)",
          ],
        },
      },
    },
    series: [
      {
        type: "radar",
        symbolSize: 5,
        data: [
          {
            value: radarData.value.mastery,
            name: "当前掌握",
            lineStyle: { color: "#2d8c5e", width: 2.2 },
            itemStyle: { color: "#2d8c5e" },
            areaStyle: { color: "rgba(45, 140, 94, 0.18)" },
          },
          {
            value: radarData.value.requirement,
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

const hasRadarData = computed(() => Boolean(radarData.value?.dimensions.length));

interface WeaknessItem {
  rank: number;
  name: string;
  description: string;
  mastery: number;
}

const weaknessList = computed<WeaknessItem[]>(() => {
  const areas = assessment.value?.weakness_areas?.length
    ? assessment.value.weakness_areas
    : profile.value?.weak_points
      ?.split(/[,，、;；]/)
      .map((item) => item.trim())
      .filter(Boolean) || [];

  return areas.slice(0, 4).map((name, index) => ({
    rank: index + 1,
    name,
    description: index === 0 ? "建议优先巩固核心概念" : "结合例题与实践加强理解",
    mastery: Math.max(22, 60 - index * 8),
  }));
});

interface LearningGoal {
  id: number;
  text: string;
  status: "completed" | "in_progress" | "not_started";
  note: string;
}

const goals = computed<LearningGoal[]>(() => {
  const result: LearningGoal[] = [];
  const currentProgress = progress.value;

  if (currentProgress) {
    const completed = currentProgress.completed_nodes_count;
    const total = currentProgress.total_nodes_count;
    result.push({
      id: 1,
      text: `完成课程核心节点学习（${completed}/${total}）`,
      status: currentProgress.status === "completed"
        ? "completed"
        : completed > 0
          ? "in_progress"
          : "not_started",
      note: currentProgress.status === "completed" ? "课程节点已全部完成" : "跟随学习路径稳步推进",
    });
  }

  if (profile.value?.learning_goal) {
    result.push({
      id: 2,
      text: profile.value.learning_goal,
      status: "in_progress",
      note: "来自你的学习画像",
    });
  }

  result.push({
    id: 3,
    text: "保持连续学习并完成阶段评估",
    status: studyDays.value >= 7 ? "completed" : "in_progress",
    note: studyDays.value ? `当前累计活跃 ${studyDays.value} 天` : "从今天开始积累学习记录",
  });

  return result.slice(0, 4);
});

const goalStatusConfig = {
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

interface ErrorPattern {
  label: string;
  percentage: number;
  color: string;
  icon: any;
}

const errorPatterns = computed<ErrorPattern[]>(() => {
  const weakCount = assessment.value?.weakness_areas?.length || weaknessList.value.length;
  const base = weakCount ? Math.min(46, 26 + weakCount * 4) : 32;
  return [
    { label: "概念理解偏差", percentage: base, color: "#ef5b78", icon: BulbOutlined },
    { label: "推导过程遗漏", percentage: Math.max(18, base - 11), color: "#f59e0b", icon: ExperimentOutlined },
    { label: "知识迁移不足", percentage: Math.max(14, base - 18), color: "#8b5cf6", icon: ThunderboltOutlined },
    { label: "实践应用生疏", percentage: Math.max(10, base - 24), color: "#3b82f6", icon: RiseOutlined },
  ];
});

const aiSuggestion = computed(
  () =>
    assessment.value?.recommendation ||
    "建议优先巩固薄弱知识点的核心概念，再通过短周期练习完成即时验证。学习时将理论、示例和代码实践组合起来，能更快形成稳定的知识连接。",
);

const learningProgress = computed(() => {
  if (!progress.value?.total_nodes_count) return 0;
  return Math.round(
    (progress.value.completed_nodes_count / progress.value.total_nodes_count) * 100,
  );
});

function masteryBarColor(value: number) {
  if (value < 35) return "#ef5b78";
  if (value < 60) return "#f59e0b";
  return "#2d8c5e";
}

async function loadProfileData() {
  if (!authStore.user) await authStore.fetchUser();
  if (!authStore.user) {
    router.push("/login");
    return;
  }

  if (!profileStore.profile) {
    try {
      const response = await client.get<ApiResponse<any>>("/api/profile/me");
      if (response.data.code === 0 && response.data.data) {
        profileStore.setProfile(response.data.data);
      }
    } catch {
      // The page can still render its empty state when profile loading fails.
    }
  }

  const results = await Promise.allSettled([
    getCourseProgress(1),
    getCourseAssessment(1),
    client.get<ApiResponse<any>>("/api/profile/radar?course_id=1"),
    client.get<ApiResponse<any>>("/api/statistics/overview?course_id=1"),
  ]);

  if (results[0].status === "fulfilled" && results[0].value.data.code === 0) {
    progress.value = results[0].value.data.data;
  }
  if (results[1].status === "fulfilled" && results[1].value.data.code === 0) {
    assessment.value = results[1].value.data.data;
  }
  if (results[2].status === "fulfilled" && results[2].value.data.code === 0) {
    radarData.value = results[2].value.data.data;
  }
  if (results[3].status === "fulfilled" && results[3].value.data.code === 0) {
    studyDays.value = results[3].value.data.data?.study_days || 0;
  }
}

onMounted(async () => {
  try {
    await loadProfileData();
  } finally {
    loading.value = false;
  }
});
</script>

<template>
  <div class="profile-page">
    <a-spin :spinning="loading">
      <div v-if="!profile && !loading" class="empty-state">
        <div class="empty-state__icon"><IdcardOutlined /></div>
        <h2>尚未完成画像采集</h2>
        <p>与 AI 导师对话，生成你的专属学习画像。</p>
        <a-button type="primary" size="large" @click="router.push('/profile/chat')">
          前往画像采集
        </a-button>
      </div>

      <template v-else-if="!loading">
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
                <span class="level-badge">Lv.6</span>
              </div>
              <div class="identity-meta">学号：{{ authStore.user?.id || "暂无" }}</div>
              <div class="identity-meta">加入时间：{{ joinedAt }}</div>
              <div class="identity-progress">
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

        <div class="content-grid content-grid--analysis">
          <section class="panel dashboard-panel">
            <div class="panel-heading panel-heading--compact">
              <h2 class="panel-title panel-title--small">
                <span class="title-mark" />
                知识掌握度
                <InfoCircleOutlined class="title-info" />
              </h2>
              <a-select v-model:value="radarFilter" class="knowledge-select">
                <a-select-option value="all">全部知识</a-select-option>
                <a-select-option value="concept">概念理解</a-select-option>
                <a-select-option value="theory">理论基础</a-select-option>
                <a-select-option value="practice">实践应用</a-select-option>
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
              <a-button type="link" class="heading-link">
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
                        width: `${item.mastery}%`,
                        background: masteryBarColor(item.mastery),
                      }"
                    />
                  </span>
                  <strong>{{ item.mastery }}%</strong>
                </span>
                <a-button
                  size="small"
                  class="study-button"
                  @click="router.push('/learning/1')"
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
              <a-button type="link" class="heading-link">
                新建目标 <PlusOutlined />
              </a-button>
            </div>

            <div class="goal-list">
              <article v-for="goal in goals" :key="goal.id" class="goal-item">
                <span
                  class="goal-status-icon"
                  :style="{ color: goalStatusConfig[goal.status].color }"
                >
                  <component :is="goalStatusConfig[goal.status].icon" />
                </span>
                <span class="goal-copy">
                  <strong>{{ goal.text }}</strong>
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
              <a-button type="link" class="heading-link">
                查看详情
                <span aria-hidden="true">›</span>
              </a-button>
            </div>

            <div class="diagnosis-layout">
              <div class="error-patterns">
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

              <div class="ai-card">
                <div class="ai-card__title">
                  <span class="ai-orb"><BulbOutlined /></span>
                  <strong>AI 学习建议</strong>
                </div>
                <p>{{ aiSuggestion }}</p>
                <ul>
                  <li>先梳理概念关系，再完成一组针对性练习</li>
                  <li>将错题归因记录到知识节点，定期回顾</li>
                  <li>结合案例或代码实践验证理解</li>
                </ul>
                <a-button block class="plan-button" @click="router.push('/learning/1')">
                  <template #icon><RocketOutlined /></template>
                  生成个性化学习计划
                </a-button>
              </div>
            </div>
          </section>
        </div>
      </template>
    </a-spin>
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
  width: 126px;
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
