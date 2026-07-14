<script setup lang="ts">
/**
 * 首页仪表盘
 * 布局：左主右辅，核心数据顶部黄金区
 * 路径：/dashboard
 */
import { ref, computed, onMounted } from "vue";
import { useRouter } from "vue-router";
import { message } from "ant-design-vue";
import {
  RightOutlined,
  FireOutlined,
  CalendarOutlined,
  ArrowRightOutlined,
  ClockCircleOutlined,
  AimOutlined,
  ReadOutlined,
  ApartmentOutlined,
  PlayCircleOutlined,
  CheckCircleFilled,
  LockOutlined,
  InboxOutlined,
  WarningOutlined,
  FieldTimeOutlined,
  AppstoreOutlined,
  LineChartOutlined,
  FlagFilled,
  BulbOutlined,
  RobotOutlined,
  ExperimentOutlined,
  SyncOutlined,
  DownOutlined,
} from "@ant-design/icons-vue";
import { useAuthStore } from "@/stores/auth";
import { useCourseStore } from "@/stores/course";
import {
  getDashboard,
  updateDailyGoal,
  type DashboardActivity,
  type DashboardData,
} from "@/api/dashboard";
import { getUserDisplayName } from "@/views/login/loginAccount";

/* ─── 常量 ─── */
const DEFAULT_DAILY_GOAL = 3;
const MAX_DAILY_GOAL = 20;
const MIN_DAILY_GOAL = 1;
const RING_RADIUS = 52;
const RING_STROKE = 8;
const RING_CIRCUMFERENCE = 2 * Math.PI * RING_RADIUS;

/* ─── 类型 ─── */
interface WeeklySummary {
  days: number;
  seconds: number;
  nodes: number;
}

interface CalendarDay {
  date: string;
  seconds: number;
}

interface GuideStep {
  num: string;
  title: string;
  desc: string;
  path: string;
  done: boolean;
  icon: unknown;
}

interface Shortcut {
  icon: unknown;
  label: string;
  desc: string;
  path: string;
  color: string;
}

interface TrendPoint {
  date: string;
  label: string;
  minutes: number;
  nodes: number;
}

interface CalendarCell {
  key: string;
  day: number | null;
  date: string | null;
  filled: boolean;
  today: boolean;
}

interface AdviceItem {
  icon: unknown;
  title: string;
  desc: string;
  tone: "orange" | "green" | "purple";
  path: string;
}

function formatDateKey(date: Date) {
  return [
    date.getFullYear(),
    String(date.getMonth() + 1).padStart(2, "0"),
    String(date.getDate()).padStart(2, "0"),
  ].join("-");
}

/* ─── 路由 & 状态 ─── */
const router = useRouter();
const authStore = useAuthStore();
const courseStore = useCourseStore();

const loading = ref(true);
const loadError = ref("");
const dashboardData = ref<DashboardData | null>(null);
const dailyGoal = ref(DEFAULT_DAILY_GOAL);
const dailyGoalSaving = ref(false);

const courseId = computed(() => courseStore.activeCourseId);
const courseName = computed(() => dashboardData.value?.course.name || courseStore.activeCourse?.name || "当前课程");
const progress = computed(() => dashboardData.value?.progress ?? null);
const assessment = computed(() => dashboardData.value?.assessment ?? null);
const materialCount = computed(() => dashboardData.value?.knowledge.material_count ?? 0);
const hasGraph = computed(() => (dashboardData.value?.knowledge.graph_node_count ?? 0) > 0);
const activeNode = computed(() => dashboardData.value?.active_node ?? null);
const todaySeconds = computed(() => dashboardData.value?.statistics.today_seconds ?? 0);
const weeklySummary = computed<WeeklySummary>(() => ({
  days: dashboardData.value?.statistics.week_days ?? 0,
  seconds: dashboardData.value?.statistics.week_seconds ?? 0,
  nodes: dashboardData.value?.statistics.week_completed_nodes ?? 0,
}));
const streakDays = computed(() => dashboardData.value?.statistics.streak_days ?? 0);
const hasProfile = computed(() => dashboardData.value?.onboarding.profile_complete ?? false);
const isNewUser = computed(() => {
  const onboarding = dashboardData.value?.onboarding;
  return !onboarding || (!onboarding.profile_complete && !onboarding.path_planned);
});
const userDisplayName = computed(() => getUserDisplayName(authStore.user));

/* ─── 问候语 ─── */
const greeting = computed(() => {
  const h = new Date().getHours();
  if (h < 12) return "早上好";
  if (h < 18) return "下午好";
  return "晚上好";
});

/* ─── 进度计算 ─── */
const progressPercent = computed(() => {
  if (!progress.value || progress.value.total_nodes_count === 0) return 0;
  return Math.round((progress.value.completed_nodes_count / progress.value.total_nodes_count) * 100);
});

const todayHours = computed(() => {
  if (todaySeconds.value < 60) return "—";
  const m = Math.floor(todaySeconds.value / 60);
  if (m < 60) return `${m}分钟`;
  return `${(m / 60).toFixed(1)}小时`;
});

const weeklyHours = computed(() => {
  if (weeklySummary.value.seconds < 60) return "—";
  return `${(weeklySummary.value.seconds / 3600).toFixed(1)}h`;
});

const trendPoints = computed<TrendPoint[]>(() =>
  (dashboardData.value?.trend || []).map(item => ({
    date: item.date,
    label: item.date.slice(5),
    minutes: Math.round(item.seconds / 60),
    nodes: item.completed_nodes,
  }))
);

const trendMaxMinutes = computed(() => Math.max(30, ...trendPoints.value.map(item => item.minutes)));
const trendMaxNodes = computed(() => Math.max(3, ...trendPoints.value.map(item => item.nodes)));

function trendX(index: number) {
  return 34 + index * (452 / 6);
}

function trendY(value: number, max: number) {
  return 142 - (value / max) * 112;
}

const studyPolyline = computed(() =>
  trendPoints.value.map((item, index) => `${trendX(index)},${trendY(item.minutes, trendMaxMinutes.value)}`).join(" ")
);

const nodePolyline = computed(() =>
  trendPoints.value.map((item, index) => `${trendX(index)},${trendY(item.nodes, trendMaxNodes.value)}`).join(" ")
);

const studyAreaPath = computed(() => {
  if (!trendPoints.value.length) return "";
  const line = trendPoints.value
    .map((item, index) => `${trendX(index)} ${trendY(item.minutes, trendMaxMinutes.value)}`)
    .join(" L ");
  return `M ${trendX(0)} 142 L ${line} L ${trendX(trendPoints.value.length - 1)} 142 Z`;
});

/* ─── 掌握度统计 ─── */
const masteredCount = computed(() => dashboardData.value?.mastery.mastered ?? 0);
const unmasteredCount = computed(() => dashboardData.value?.mastery.weak ?? 0);
const learningCount = computed(() => dashboardData.value?.mastery.learning ?? 0);
const masteryScorePercent = computed(() => assessment.value?.overall_score ?? dashboardData.value?.mastery.overall_score ?? progressPercent.value);

/* ─── 每日目标 ─── */
const editingGoal = ref(false);

async function saveGoal(val: number) {
  const nextValue = Math.max(MIN_DAILY_GOAL, Math.min(MAX_DAILY_GOAL, val || DEFAULT_DAILY_GOAL));
  dailyGoalSaving.value = true;
  try {
    const response = await updateDailyGoal(courseId.value, nextValue);
    if (response.data.code !== 0) throw new Error(response.data.message);
    dailyGoal.value = response.data.data?.target_nodes ?? nextValue;
    if (dashboardData.value) dashboardData.value.daily_goal.target_nodes = dailyGoal.value;
    editingGoal.value = false;
    message.success("每日学习目标已保存");
  } catch (error) {
    message.error(error instanceof Error ? error.message : "目标保存失败，请稍后重试");
  } finally {
    dailyGoalSaving.value = false;
  }
}

const todayCompletedNodes = computed(() => dashboardData.value?.daily_goal.completed_nodes ?? 0);

const goalDone = computed(() => Math.min(dailyGoal.value, todayCompletedNodes.value));
const goalPercent = computed(() => Math.min(100, Math.round((goalDone.value / Math.max(1, dailyGoal.value)) * 100)));
const goalRemaining = computed(() => Math.max(0, dailyGoal.value - goalDone.value));

/* ─── 学习建议 ─── */
const adviceItems = computed<AdviceItem[]>(() => {
  const weakness = assessment.value?.weakness_areas?.[0] || dashboardData.value?.profile.weak_points || "当前薄弱知识点";
  const pace = dashboardData.value?.profile.learning_pace || "30 分钟";
  return [
    {
      icon: ExperimentOutlined,
      title: `强化「${weakness}」相关知识点`,
      desc: "基于掌握度分析，建议优先复习并完成针对性练习。",
      tone: "orange",
      path: `/learning/${courseId.value}`,
    },
    {
      icon: ReadOutlined,
      title: unmasteredCount.value > 0 ? `复习 ${unmasteredCount.value} 个薄弱知识点` : "练习更多分类模型题目",
      desc: "用短测验巩固概念，及时发现理解偏差。",
      tone: "green",
      path: `/learning/${courseId.value}`,
    },
    {
      icon: ClockCircleOutlined,
      title: `安排 ${pace} 专注学习时间`,
      desc: "根据学习节奏分段推进，结束后进行一次主动回忆。",
      tone: "purple",
      path: "/statistics",
    },
  ];
});

function activityTimeLabel(activity: DashboardActivity) {
  const occurredAt = new Date(activity.occurred_at);
  const diffMinutes = Math.max(0, Math.floor((Date.now() - occurredAt.getTime()) / 60000));
  if (diffMinutes < 1) return "刚刚";
  if (diffMinutes < 60) return `${diffMinutes} 分钟前`;
  if (diffMinutes < 1440) return `${Math.floor(diffMinutes / 60)} 小时前`;
  if (diffMinutes < 2880) return "昨天";
  return `${occurredAt.getMonth() + 1}月${occurredAt.getDate()}日`;
}

const recentActivities = computed(() =>
  (dashboardData.value?.recent_activities || []).slice(0, 4).map(activity => ({
    time: activityTimeLabel(activity),
    text: activity.title,
    tone: activity.tone,
    path: activity.path,
  }))
);

/* ─── 引导步骤 ─── */
const guideSteps = computed<GuideStep[]>(() => [
  { num: "01", title: "采集画像", desc: "与 AI 导师对话，让系统了解你的学习背景与目标", path: "/profile/chat", done: hasProfile.value, icon: AimOutlined },
  { num: "02", title: "上传教材", desc: "拖拽课程 PDF，自动解析并构建知识库", path: "/knowledge", done: materialCount.value > 0, icon: ReadOutlined },
  { num: "03", title: "构建图谱", desc: "AI 自动抽取知识点关系，生成可视化知识网络", path: "/knowledge-graph", done: hasGraph.value, icon: ApartmentOutlined },
  { num: "04", title: "开始学习", desc: "系统为你规划个性化路径，开启高效学习之旅", path: `/learning/${courseId.value}`, done: dashboardData.value?.onboarding.path_planned ?? false, icon: PlayCircleOutlined },
]);

/* ─── 快捷入口 ─── */
const shortcuts = computed<Shortcut[]>(() => [
  { icon: ReadOutlined, label: "课程知识库", desc: "系统化知识体系", path: "/knowledge", color: "#287b53" },
  { icon: ApartmentOutlined, label: "知识图谱", desc: "可视化知识关联", path: "/knowledge-graph", color: "#c37b22" },
  { icon: CalendarOutlined, label: "学习计划", desc: "个性化学习路径", path: `/learning/${courseId.value}`, color: "#2d8c5e" },
  { icon: AppstoreOutlined, label: "学习统计", desc: "多维度学习分析", path: "/statistics", color: "#416ca2" },
]);

/* ─── 日历数据 ─── */
const todayStr = formatDateKey(new Date());
const calendarDays = ref<CalendarDay[]>([]);

function buildCalendarDays(raw: CalendarDay[]) {
  calendarDays.value = raw;
}

function isDayFilled(dateStr: string): boolean {
  return calendarDays.value.some(d => d.date === dateStr);
}

const calendarCells = computed<CalendarCell[]>(() => {
  const now = new Date();
  const year = now.getFullYear();
  const month = now.getMonth();
  const firstDay = new Date(year, month, 1);
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const mondayOffset = (firstDay.getDay() + 6) % 7;
  const cells: CalendarCell[] = [];

  for (let i = 0; i < mondayOffset; i += 1) {
    cells.push({ key: `empty-${i}`, day: null, date: null, filled: false, today: false });
  }
  for (let day = 1; day <= daysInMonth; day += 1) {
    const date = `${year}-${String(month + 1).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
    cells.push({
      key: date,
      day,
      date,
      filled: isDayFilled(date),
      today: date === todayStr,
    });
  }
  while (cells.length < 35) {
    cells.push({ key: `tail-${cells.length}`, day: null, date: null, filled: false, today: false });
  }
  return cells.slice(0, 35);
});

const lastUpdatedLabel = computed(() => {
  const updatedAt = dashboardData.value?.updated_at;
  if (!updatedAt) return "尚未更新";
  const diffSeconds = Math.max(0, Math.floor((Date.now() - new Date(updatedAt).getTime()) / 1000));
  if (diffSeconds < 60) return "刚刚";
  if (diffSeconds < 3600) return `${Math.floor(diffSeconds / 60)} 分钟前`;
  return new Date(updatedAt).toLocaleTimeString("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
  });
});

async function loadDashboard() {
  loading.value = true;
  loadError.value = "";
  try {
    if (!authStore.user) await authStore.fetchUser();
    await courseStore.fetchCourses();
    if (!courseId.value) {
      throw new Error("请先创建或选择课程");
    }
    const response = await getDashboard(courseId.value);
    if (response.data.code !== 0 || !response.data.data) {
      throw new Error(response.data.message || "控制台数据加载失败");
    }
    dashboardData.value = response.data.data;
    dailyGoal.value = response.data.data.daily_goal.target_nodes;
    buildCalendarDays(response.data.data.calendar);
  } catch (error) {
    loadError.value = error instanceof Error ? error.message : "控制台数据加载失败，请稍后重试";
  } finally {
    loading.value = false;
  }
}

onMounted(loadDashboard);
</script>

<template>
  <div class="dashboard">
    <a-spin :spinning="loading" wrapper-class-name="dash-spin">
      <section v-if="loadError" class="load-error" role="alert">
        <div>
          <b>控制台数据暂时无法加载</b>
          <span>{{ loadError }}</span>
        </div>
        <a-button type="primary" @click="loadDashboard">重新加载</a-button>
      </section>

      <!-- ═══════ 新用户引导 ═══════ -->
      <template v-else-if="isNewUser">
        <section class="hero-new">
          <h1 class="hero-h1">你好，准备好开始了吗？</h1>
          <p class="hero-desc">完成四个步骤，AI 将为你构建专属的个性化学习路径。</p>
        </section>

        <section class="guide-grid">
          <div
            v-for="(step, i) in guideSteps"
            :key="step.num"
            class="guide-tile"
            :class="{ done: step.done, current: !step.done && (i === 0 || guideSteps[i - 1].done) }"
            @click="!step.done && (i === 0 || guideSteps[i - 1].done) ? router.push(step.path) : undefined"
          >
            <div class="tile-num" :class="{ done: step.done }">
              <CheckCircleFilled v-if="step.done" />
              <span v-else>{{ step.num }}</span>
            </div>
            <div class="tile-icon">
              <component :is="step.icon" />
            </div>
            <div class="tile-body">
              <div class="tile-title">{{ step.title }}</div>
              <div class="tile-desc">{{ step.desc }}</div>
            </div>
            <div class="tile-status">
              <span v-if="step.done" class="tile-check">已完成</span>
              <span v-else-if="i > 0 && !guideSteps[i - 1].done" class="tile-lock"><LockOutlined /></span>
              <span v-else class="tile-go">开始 <RightOutlined style="font-size:10px" /></span>
            </div>
          </div>
        </section>
      </template>

      <!-- ═══════ 老用户仪表盘 ═══════ -->
      <template v-else>
        <section class="greeting-section">
          <h1 class="grt-heading">{{ greeting }}，{{ userDisplayName }}</h1>
          <p class="grt-sub">
            <FireOutlined v-if="streakDays > 0" class="grt-fire" />
            {{ streakDays > 0 ? `连续学习 ${streakDays} 天` : '今天想学点什么？' }}
          </p>
        </section>

        <section class="kpi-cards" aria-label="学习概览">
          <div class="kpi-card green">
            <div>
              <span class="kpi-lbl">完成节点</span>
              <span class="kpi-val">{{ progress?.completed_nodes_count ?? 0 }}</span>
              <span class="kpi-note">{{ progress?.completed_nodes_count ?? 0 }}/{{ progress?.total_nodes_count ?? 0 }} 已完成</span>
            </div>
            <span class="kpi-watermark"><CheckCircleFilled /></span>
          </div>
          <div class="kpi-card orange">
            <div>
              <span class="kpi-lbl">掌握度</span>
              <span class="kpi-val">{{ assessment?.overall_score ?? '—' }}<small v-if="assessment">%</small></span>
              <span class="kpi-note">综合掌握评分</span>
            </div>
            <span class="kpi-watermark"><AimOutlined /></span>
          </div>
          <div class="kpi-card blue">
            <div>
              <span class="kpi-lbl">总节点</span>
              <span class="kpi-val">{{ progress?.total_nodes_count ?? 0 }}</span>
              <span class="kpi-note">全部学习节点</span>
            </div>
            <span class="kpi-watermark"><ApartmentOutlined /></span>
          </div>
          <div class="kpi-card purple">
            <div>
              <span class="kpi-lbl">今日学习</span>
              <span class="kpi-val compact">{{ todayHours }}</span>
              <span class="kpi-note">今日学习时长</span>
            </div>
            <span class="kpi-watermark"><ClockCircleOutlined /></span>
          </div>
          <div class="kpi-card sage">
            <div>
              <span class="kpi-lbl">连续学习</span>
              <span class="kpi-val">{{ streakDays }}<small>天</small></span>
              <span class="kpi-note">保持学习节奏</span>
            </div>
            <span class="kpi-watermark"><FireOutlined /></span>
          </div>
          <div class="kpi-card navy">
            <div>
              <span class="kpi-lbl">本周学习</span>
              <span class="kpi-val compact">{{ weeklyHours }}</span>
              <span class="kpi-note">{{ weeklySummary.days }} 天有学习记录</span>
            </div>
            <span class="kpi-watermark"><LineChartOutlined /></span>
          </div>
        </section>

        <section class="core-grid">
          <div class="panel continue-panel">
            <h2 class="panel-hd"><ReadOutlined /> 继续学习</h2>
            <div class="course-facts">
              <div class="course-fact">
                <span>课程</span>
                <b>{{ courseName }}</b>
              </div>
              <div class="course-fact">
                <span>当前节点</span>
                <b>{{ activeNode?.knowledge_node_name || "等待解锁学习节点" }}</b>
              </div>
            </div>
            <div class="course-progress-head">
              <b>{{ progressPercent }}%</b>
              <span>已完成</span>
            </div>
            <div class="cp-bar-bg">
              <div class="cp-bar-fill" :style="{ width: progressPercent + '%' }" />
            </div>
            <div class="course-progress-meta">
              <span><ClockCircleOutlined /> 进度</span>
              <span>{{ progress?.completed_nodes_count ?? 0 }} / {{ progress?.total_nodes_count ?? 0 }} 节点</span>
            </div>
            <a-button type="primary" block class="cp-cta" @click="router.push(`/learning/${courseId}`)">
              继续学习 <ArrowRightOutlined />
            </a-button>
          </div>

          <div class="panel trend-panel">
            <div class="trend-header">
              <div>
                <h2 class="panel-hd"><LineChartOutlined /> 学习趋势</h2>
                <p>近 7 天学习时长与完成节点趋势</p>
              </div>
              <span class="trend-range">近7天 <DownOutlined /></span>
            </div>
            <div class="trend-legend">
              <span><i class="green" />学习时长（分钟）</span>
              <span><i class="blue" />完成节点（个）</span>
            </div>
            <div class="trend-chart">
              <svg viewBox="0 0 520 184" role="img" aria-label="近七天学习趋势">
                <defs>
                  <linearGradient id="studyArea" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stop-color="#2d8c5e" stop-opacity="0.22" />
                    <stop offset="100%" stop-color="#2d8c5e" stop-opacity="0" />
                  </linearGradient>
                </defs>
                <g class="chart-grid">
                  <line v-for="y in [30, 58, 86, 114, 142]" :key="y" x1="34" :y1="y" x2="486" :y2="y" />
                </g>
                <path :d="studyAreaPath" fill="url(#studyArea)" />
                <polyline :points="studyPolyline" class="study-line" />
                <polyline :points="nodePolyline" class="node-line" />
                <g v-for="(point, index) in trendPoints" :key="point.date">
                  <circle :cx="trendX(index)" :cy="trendY(point.minutes, trendMaxMinutes)" r="4" class="study-dot" />
                  <circle :cx="trendX(index)" :cy="trendY(point.nodes, trendMaxNodes)" r="3.5" class="node-dot" />
                  <text :x="trendX(index)" y="170" text-anchor="middle">{{ point.label }}</text>
                </g>
              </svg>
            </div>
          </div>

          <div class="panel mastery-panel">
            <h2 class="panel-hd"><AimOutlined /> 掌握度统计</h2>
            <div class="mastery-content">
              <div class="mastery-ring-wrap">
                <svg viewBox="0 0 120 120" class="mastery-ring">
                  <circle cx="60" cy="60" :r="RING_RADIUS" fill="none" stroke="#e4ece7" :stroke-width="RING_STROKE" />
                  <circle cx="60" cy="60" :r="RING_RADIUS" fill="none" stroke="#2d8c5e" :stroke-width="RING_STROKE"
                    stroke-linecap="round"
                    :stroke-dasharray="RING_CIRCUMFERENCE"
                    :stroke-dashoffset="RING_CIRCUMFERENCE * (1 - masteryScorePercent / 100)"
                    class="mastery-fill" />
                </svg>
                <div class="mastery-center">
                  <span class="mastery-pct">{{ masteryScorePercent }}<small>%</small></span>
                  <span class="mastery-caption">综合掌握度</span>
                </div>
              </div>
              <div class="mastery-rows">
                <div class="mastery-row">
                  <span class="mr-icon green"><CheckCircleFilled /></span>
                  <span class="mr-label">已掌握</span>
                  <span class="mr-val">{{ masteredCount }} <small>({{ progressPercent }}%)</small></span>
                </div>
                <div class="mastery-row">
                  <span class="mr-icon orange"><WarningOutlined /></span>
                  <span class="mr-label">未掌握</span>
                  <span class="mr-val">{{ unmasteredCount }}</span>
                </div>
                <div class="mastery-row">
                  <span class="mr-icon blue"><FieldTimeOutlined /></span>
                  <span class="mr-label">学习中</span>
                  <span class="mr-val">{{ learningCount }}</span>
                </div>
              </div>
            </div>
            <button type="button" class="mastery-update" :disabled="loading" @click="loadDashboard">
              <SyncOutlined :spin="loading" /> 数据更新：{{ lastUpdatedLabel }}
            </button>
          </div>
        </section>

        <section class="utility-grid">
          <div class="panel calendar-panel">
            <h2 class="panel-hd"><CalendarOutlined /> 学习日历</h2>
            <div class="cal-weekdays">
              <span v-for="d in ['一','二','三','四','五','六','日']" :key="d">{{ d }}</span>
            </div>
            <div class="cal-cells">
              <div
                v-for="cell in calendarCells"
                :key="cell.key"
                class="cal-day"
                :class="{ empty: !cell.day, filled: cell.filled, today: cell.today }"
              >
                {{ cell.day }}
              </div>
            </div>
            <div class="cal-legend">
              <span class="cl-item"><span class="cl-dot empty" />未学习</span>
              <span class="cl-item"><span class="cl-dot filled" />已学习</span>
              <span class="cl-item"><span class="cl-dot today" />今天</span>
            </div>
          </div>

          <div class="panel activity-panel">
            <h2 class="panel-hd"><ClockCircleOutlined /> 最近活动</h2>
            <div v-if="recentActivities.length" class="act-list">
              <button
                v-for="activity in recentActivities"
                :key="`${activity.time}-${activity.text}`"
                type="button"
                class="act-row"
                @click="router.push(activity.path)"
              >
                <span class="act-icon" :class="activity.tone"><CheckCircleFilled /></span>
                <span class="act-when">{{ activity.time }}</span>
                <span class="act-msg">{{ activity.text }}</span>
              </button>
            </div>
            <div v-else class="empty-state compact">
              <InboxOutlined class="empty-icon" />
              <span class="empty-text">开始学习后这里会显示活动记录</span>
            </div>
            <button type="button" class="panel-link" @click="router.push('/statistics')">
              查看全部 <RightOutlined />
            </button>
          </div>

          <div class="panel goal-panel">
            <h2 class="panel-hd"><AimOutlined /> 今日目标</h2>
            <div class="goal-content">
              <div>
                <span class="goal-label">完成节点目标</span>
                <div class="goal-score">{{ goalDone }}<small>/{{ dailyGoal }} 节点</small></div>
                <span class="goal-remain">还需完成 {{ goalRemaining }} 个节点</span>
              </div>
              <div class="goal-ring" :style="{ '--goal': goalPercent + '%' }">
                <span><FlagFilled /></span>
              </div>
            </div>
            <button type="button" class="panel-link" @click="editingGoal = !editingGoal">
              {{ editingGoal ? '收起设置' : '查看详情' }} <RightOutlined />
            </button>
            <div v-if="editingGoal" class="goal-editor">
              <span>每日节点目标</span>
              <input
                :value="dailyGoal"
                type="number"
                :min="MIN_DAILY_GOAL"
                :max="MAX_DAILY_GOAL"
                :disabled="dailyGoalSaving"
                @change="saveGoal(Number(($event.target as HTMLInputElement).value))"
              />
            </div>
          </div>

          <div class="panel advice-panel">
            <h2 class="panel-hd"><BulbOutlined /> AI 学习建议</h2>
            <div class="advice-list">
              <button
                v-for="item in adviceItems"
                :key="item.title"
                type="button"
                class="advice-item"
                @click="router.push(item.path)"
              >
                <span class="advice-icon" :class="item.tone"><component :is="item.icon" /></span>
                <span class="advice-copy">
                  <b>{{ item.title }}</b>
                  <small>{{ item.desc }}</small>
                </span>
                <RightOutlined />
              </button>
            </div>
            <button type="button" class="panel-link" @click="router.push(`/learning/${courseId}`)">
              查看建议 <RightOutlined />
            </button>
          </div>
        </section>

        <section class="quick-strip">
          <button
            v-for="shortcut in shortcuts"
            :key="shortcut.path"
            type="button"
            class="quick-entry"
            @click="router.push(shortcut.path)"
          >
            <span class="quick-icon" :style="{ color: shortcut.color }">
              <component :is="shortcut.icon" />
            </span>
            <span>
              <b>{{ shortcut.label }}</b>
              <small>{{ shortcut.desc }}</small>
            </span>
          </button>
        </section>

      </template>
    </a-spin>
  </div>
</template>

<style scoped>
/* ═══════════════════════════════════
   仪表盘 · 渐变KPI + 左60右40 + 三列底部
   ═══════════════════════════════════ */

.dashboard {
  --radius: 22px;
  --shadow: 0 14px 36px rgba(35, 70, 52, 0.08);
  --shadow-hover: 0 18px 42px rgba(35, 70, 52, 0.13);
  --font-num: clamp(30px, 3vw, 44px);
  --font-title: 16px;
  --font-body: 14px;
  --font-aux: 12px;
  --color-aux: #999;

  height: 100%;
  padding: 12px 16px;
  overflow-y: auto;
  scroll-behavior: smooth;
  background:
    radial-gradient(circle at 12% 4%, rgba(45, 140, 94, 0.08), transparent 26%),
    radial-gradient(circle at 92% 20%, rgba(50, 107, 120, 0.07), transparent 24%),
    #f3f6f4;
}

.dashboard :deep(.ant-spin-container) {
  display: flex;
  flex-direction: column;
  gap: 22px;
}

/* ─── 面板通用 ─── */
.panel {
  background: rgba(255, 255, 255, 0.94);
  border: 1px solid rgba(27, 99, 64, 0.08);
  border-radius: var(--radius);
  padding: 24px;
  box-shadow: var(--shadow);
  transition: box-shadow 0.25s ease, transform 0.2s ease;
}

.panel:hover {
  box-shadow: var(--shadow-hover);
  transform: translateY(-2px);
}

.load-error {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  padding: 22px 24px;
  background: #fff8f5;
  border: 1px solid #f1d1c4;
  border-radius: var(--radius);
  color: #7d3929;
  box-shadow: var(--shadow);
}

.load-error div {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.load-error span {
  color: #9a6558;
  font-size: var(--font-aux);
}

.panel-hd {
  font-size: 18px;
  font-weight: 700;
  color: #17251d;
  margin: 0 0 16px;
  display: flex;
  align-items: center;
  gap: 6px;
}

/* ═══════ 新用户引导 ═══════ */
.hero-new {
  padding: 24px 0 16px;
  margin-bottom: 8px;
}

.hero-h1 {
  margin: 0;
  font-size: 28px;
  font-weight: 700;
  color: #1a1a1a;
}

.hero-desc {
  margin: 10px 0 0;
  font-size: var(--font-body);
  color: #666;
  line-height: 1.7;
}

.guide-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}

.guide-tile {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 18px 20px;
  background: #fff;
  border: none;
  border-radius: var(--radius);
  box-shadow: var(--shadow);
  transition: all 0.2s ease;
  cursor: default;
  min-height: 56px;
}

.guide-tile.current {
  cursor: pointer;
}
.guide-tile.current:hover {
  box-shadow: var(--shadow-hover);
  transform: translateY(-2px);
}
.guide-tile.done { opacity: 0.55; }

.tile-num {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 600;
  color: #999;
  background: #f5f5f5;
  flex-shrink: 0;
}
.tile-num.done {
  color: #22c55e;
  background: #f0fdf4;
}

.tile-icon {
  font-size: 18px;
  color: #999;
  flex-shrink: 0;
}
.guide-tile.current .tile-icon { color: #22c55e; }

.tile-body { flex: 1; min-width: 0; }
.tile-title { font-size: var(--font-body); font-weight: 600; color: #1a1a1a; margin-bottom: 1px; }
.tile-desc { font-size: var(--font-aux); color: #999; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.tile-status { flex-shrink: 0; }
.tile-check { font-size: var(--font-aux); color: #22c55e; font-weight: 500; }
.tile-lock { font-size: 14px; color: #999; opacity: 0.4; }
.tile-go {
  font-size: var(--font-aux);
  color: #22c55e;
  font-weight: 600;
  display: flex;
  align-items: center;
  gap: 4px;
  min-height: 44px;
}

/* ═══════ 顶部：问候语 + KPI ═══════ */
.greeting-section {
  padding: 2px 2px 0;
}

.grt-heading {
  margin: 0 0 7px;
  font-size: clamp(24px, 2.4vw, 34px);
  font-weight: 800;
  letter-spacing: -0.02em;
  color: #142219;
}

.grt-sub {
  margin: 0;
  font-size: var(--font-body);
  color: #67736c;
  display: flex;
  align-items: center;
  gap: 5px;
}

.grt-fire {
  color: #c78335;
  font-size: 16px;
}

.kpi-cards {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 18px;
}

.kpi-card {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  justify-content: space-between;
  border: none;
  border-radius: var(--radius);
  padding: 22px 24px;
  min-width: 0;
  min-height: 148px;
  overflow: hidden;
  position: relative;
  isolation: isolate;
  box-shadow: 0 16px 34px rgba(28, 60, 44, 0.14);
  transition: box-shadow 0.25s ease, transform 0.2s ease;
}

.kpi-card::after {
  content: "";
  position: absolute;
  z-index: -1;
  width: 120px;
  height: 120px;
  right: -32px;
  bottom: -56px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.12);
}

.kpi-card:hover {
  box-shadow: 0 20px 42px rgba(28, 60, 44, 0.2);
  transform: translateY(-3px);
}

.kpi-card.green { background: linear-gradient(140deg, #195d3e, #3d9a68); }
.kpi-card.orange { background: linear-gradient(140deg, #9c6127, #d28a3f); }
.kpi-card.blue { background: linear-gradient(140deg, #2d6470, #52939f); }
.kpi-card.purple { background: linear-gradient(140deg, #59456c, #89719d); }

.kpi-val {
  font-size: var(--font-num);
  font-weight: 800;
  color: #fff;
  line-height: 1.05;
  letter-spacing: -0.04em;
}

.kpi-val small {
  font-size: 18px;
  font-weight: 600;
}

.kpi-lbl {
  font-size: 15px;
  color: rgba(255, 255, 255, 0.92);
  font-weight: 700;
}

.kpi-note {
  color: rgba(255, 255, 255, 0.76);
  font-size: 12px;
}

/* ═══════ 中部：继续学习 + 掌握度 ═══════ */
.main-grid {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(280px, 1fr);
  gap: 22px;
  align-items: stretch;
}

/* ─── 继续学习卡片 ─── */
.continue-panel {
  display: flex;
  flex-direction: column;
  min-height: 286px;
}

.cp-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 18px;
}

.cp-eyebrow {
  display: block;
  margin-bottom: 3px;
  font-size: 9px;
  text-transform: uppercase;
  letter-spacing: 0.16em;
  color: #6f927e;
  font-weight: 800;
}

.cp-title {
  margin: 0;
  color: #17251d;
  font-size: 22px;
  font-weight: 800;
}

.cp-percent {
  flex-shrink: 0;
  color: #1b6340;
  font-size: 24px;
  font-weight: 800;
}

.cp-percent small {
  color: #748078;
  font-size: 12px;
  font-weight: 500;
}

.cp-course {
  margin-top: 22px;
  font-size: clamp(22px, 2vw, 28px);
  font-weight: 800;
  color: #1b2a21;
}

.cp-progress-meta {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  margin-top: auto;
  margin-bottom: 8px;
  color: #7a867f;
  font-size: 12px;
}

.cp-bar-bg {
  height: 11px;
  background: #e7eee9;
  border-radius: 999px;
  overflow: hidden;
}

.cp-bar-fill {
  height: 100%;
  background: linear-gradient(90deg, #247a4f, #58b27f);
  border-radius: inherit;
  transition: width 0.8s cubic-bezier(.4,0,.2,1);
}

.cp-active {
  margin-top: 4px;
  font-size: var(--font-body);
  color: #657168;
}

.cp-active b {
  color: #1b6340;
  font-weight: 700;
}

.cp-empty {
  margin-top: 4px;
  font-size: var(--font-body);
  color: #87928b;
  display: flex;
  align-items: center;
  gap: 6px;
}

.cp-cta {
  align-self: flex-start;
  min-width: 190px;
  height: 46px !important;
  border-radius: 999px !important;
  font-size: 15px !important;
  font-weight: 600 !important;
  background: linear-gradient(135deg, #247a4f, #2d8c5e) !important;
  border: none !important;
  color: #fff !important;
  margin-top: 18px;
  box-shadow: 0 10px 20px rgba(36, 122, 79, 0.2);
}

.cp-cta:hover {
  background: linear-gradient(135deg, #1b6340, #247a4f) !important;
}

/* ─── 掌握度统计 ─── */
.mastery-panel {
  display: flex;
  flex-direction: column;
  min-height: 286px;
}

.mastery-content {
  flex: 1;
  display: grid;
  grid-template-columns: minmax(130px, 0.9fr) minmax(130px, 1.1fr);
  align-items: center;
  gap: 20px;
}

.mastery-ring-wrap {
  width: min(100%, 154px);
  aspect-ratio: 1;
  position: relative;
  margin: 0 auto;
}

.mastery-ring {
  width: 100%;
  height: 100%;
  transform: rotate(-90deg);
}

.mastery-fill {
  transition: stroke-dashoffset 1.2s cubic-bezier(.4,0,.2,1);
}

.mastery-center {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
}

.mastery-pct {
  font-size: 34px;
  font-weight: 800;
  color: #17251d;
  line-height: 1;
}

.mastery-pct small {
  font-size: 16px;
  font-weight: 600;
  color: #607067;
}

.mastery-caption {
  margin-top: 6px;
  color: #8a958e;
  font-size: 11px;
}

.mastery-rows {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.mastery-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  padding: 9px 0;
  border-bottom: 1px solid #edf1ee;
}

.mastery-row:last-child { border-bottom: 0; }

.mr-icon {
  font-size: 16px;
  flex-shrink: 0;
}
.mr-icon.green { color: #2d8c5e; }
.mr-icon.orange { color: #b57430; }
.mr-icon.blue { color: #477f8b; }

.mr-label { flex: 1; text-align: left; color: #657168; }
.mr-val { font-weight: 800; color: #17251d; font-size: 18px; }

/* ═══════ 底部：日历 + 支持区 ═══════ */
.bottom-grid {
  display: grid;
  grid-template-columns: minmax(280px, 0.82fr) minmax(0, 2.18fr);
  gap: 22px;
  align-items: stretch;
}

.calendar-panel,
.support-panel {
  min-height: 254px;
}

.support-panel {
  display: grid;
  grid-template-columns: minmax(0, 1.12fr) minmax(300px, 0.88fr);
  gap: 28px;
}

.shortcuts-panel {
  padding-left: 28px;
  border-left: 1px solid #e7ece9;
}

/* ─── 日历 ─── */
.cal-weekdays {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 2px;
  margin-bottom: 4px;
}
.cal-weekdays span {
  font-size: 10px;
  color: #999;
  text-align: center;
}

.cal-cells {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 6px;
}

.cal-day {
  aspect-ratio: 1;
  max-width: 26px;
  width: 100%;
  justify-self: center;
  border-radius: 50%;
  background: #edf1ee;
  transition: background 0.2s ease;
}

.cal-day.filled {
  background: #62b487;
}

.cal-day.today {
  background: #fff;
  box-shadow: 0 0 0 2px #2d8c5e;
}

.cal-legend {
  display: flex;
  gap: 12px;
  font-size: 10px;
  color: #999;
  margin-top: 12px;
  align-items: center;
}
.cl-item { display: flex; align-items: center; gap: 4px; }
.cl-dot {
  display: inline-block;
  width: 10px;
  height: 10px;
  border-radius: 50%;
}
.cl-dot.empty { background: #edf1ee; }
.cl-dot.filled { background: #62b487; }
.cl-dot.today { background: #fff; box-shadow: 0 0 0 2px #2d8c5e; }

/* ─── 最近活动（时间线） ─── */
.act-list {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.act-row {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  font-size: var(--font-body);
  padding: 4px 0;
}
.act-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  flex-shrink: 0;
  margin-top: 5px;
}
.act-dot.green { background: #2d8c5e; }
.act-dot.orange { background: #c78335; }
.act-dot.red { background: #b65d4b; }
.act-msg { flex: 1; color: #27352c; line-height: 1.5; }
.act-msg b { font-weight: 600; }
.act-when { color: #929c96; font-size: var(--font-aux); flex-shrink: 0; margin-top: 2px; }

/* 空状态 */
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 20px 0;
}
.empty-icon { font-size: 32px; color: #ccd5cf; }
.empty-text { font-size: var(--font-body); color: #8c9790; }

/* ─── 快捷入口（圆形彩色图标） ─── */
.shortcuts-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(62px, 1fr));
  gap: 12px;
}

.shortcut-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 10px 5px;
  border: 0;
  border-radius: 14px;
  cursor: pointer;
  transition: all 0.2s ease;
  min-width: 0;
  color: inherit;
  background: transparent;
  font-family: inherit;
}

.shortcut-item:hover {
  background: #f4f7f5;
  transform: translateY(-2px);
}

.shortcut-item:active {
  transform: scale(0.95);
}

.shortcut-item:focus-visible {
  outline: 2px solid #2d8c5e;
  outline-offset: 2px;
}

.sc-circle {
  width: 50px;
  height: 50px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: box-shadow 0.2s ease;
}
.shortcut-item:hover .sc-circle {
  box-shadow: 0 8px 18px rgba(35, 70, 52, 0.18);
}

.sc-icon { font-size: 22px; color: #fff; }
.sc-label {
  font-size: 12px;
  color: #55625a;
  font-weight: 600;
  white-space: nowrap;
}

/* ═══════ 响应式 ═══════ */

@media (max-width: 1280px) {
  .kpi-card {
    min-height: 132px;
    padding: 19px 20px;
  }

  .mastery-content {
    grid-template-columns: 1fr;
    gap: 8px;
  }

  .mastery-ring-wrap {
    width: 126px;
  }

  .mastery-rows {
    width: 100%;
  }

  .support-panel {
    grid-template-columns: 1fr;
  }

  .shortcuts-panel {
    padding: 20px 0 0;
    border-top: 1px solid #e7ece9;
    border-left: 0;
  }
}

@media (max-width: 1024px) {
  .kpi-cards {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .main-grid,
  .bottom-grid {
    grid-template-columns: 1fr;
  }

  .mastery-content {
    grid-template-columns: minmax(130px, 0.8fr) minmax(180px, 1.2fr);
  }

  .bottom-grid {
    align-items: start;
  }

  .cal-day {
    max-width: 32px;
  }
}

@media (max-width: 768px) {
  .dashboard {
    padding: 22px 16px 32px;
  }

  .dashboard :deep(.ant-spin-container) {
    gap: 16px;
  }

  .guide-grid { grid-template-columns: 1fr; }
  .hero-h1 { font-size: 22px; }

  .kpi-cards {
    gap: 12px;
  }

  .kpi-card {
    min-height: 124px;
    padding: 17px;
  }

  .panel {
    padding: 20px;
    border-radius: 18px;
  }

  .cp-course { font-size: 20px; }
  .mastery-ring-wrap { width: 120px; }
  .mastery-pct { font-size: 26px; }

  .support-panel {
    gap: 20px;
  }
}

@media (max-width: 560px) {
  .dashboard {
    padding: 18px 12px 28px;
  }

  .kpi-cards {
    grid-template-columns: 1fr;
  }

  .kpi-card {
    min-height: 132px;
  }

  .cp-header {
    flex-direction: column;
    gap: 8px;
  }

  .cp-percent {
    font-size: 20px;
  }

  .cp-cta {
    width: 100%;
  }

  .mastery-content {
    grid-template-columns: 1fr;
  }

  .mastery-ring-wrap { width: 108px; }
  .mastery-pct { font-size: 22px; }

  .shortcuts-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

/* ═══════ 设计图版控制台覆盖层 ═══════ */
.dashboard {
  padding: 12px 16px;
}

.dashboard :deep(.ant-spin-container) {
  gap: 14px;
}

.greeting-section {
  padding: 4px 2px 0;
}

.grt-heading {
  margin-bottom: 3px;
  font-size: clamp(24px, 2vw, 32px);
}

.grt-sub {
  font-size: 13px;
}

.panel {
  padding: 18px;
  border-radius: 16px;
  box-shadow: 0 8px 24px rgba(35, 70, 52, 0.07);
}

.panel:hover {
  transform: none;
  box-shadow: 0 12px 28px rgba(35, 70, 52, 0.1);
}

.panel-hd {
  margin-bottom: 12px;
  font-size: 16px;
}

.kpi-cards {
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 12px;
}

.kpi-card {
  min-height: 148px;
  padding: 18px 20px;
  flex-direction: row;
  align-items: flex-end;
}

.kpi-card::after {
  width: 92px;
  height: 92px;
  right: -18px;
  bottom: -42px;
}

.kpi-card.sage {
  background: linear-gradient(140deg, #347664, #72ad9d);
}

.kpi-card.navy {
  background: linear-gradient(140deg, #2e4f7d, #5879a7);
}

.kpi-val {
  display: block;
  margin-top: 12px;
  font-size: clamp(30px, 2.6vw, 42px);
}

.kpi-val.compact {
  font-size: clamp(25px, 2vw, 34px);
}

.kpi-note {
  display: block;
  margin-top: 5px;
}

.kpi-watermark {
  width: 40px;
  height: 40px;
  border: 1px solid rgba(255,255,255,.24);
  border-radius: 50%;
  display: grid;
  place-items: center;
  color: rgba(255,255,255,.72);
  font-size: 19px;
  flex-shrink: 0;
}

.core-grid {
  display: grid;
  grid-template-columns: minmax(250px, 1fr) minmax(430px, 1.65fr) minmax(300px, 1.2fr);
  gap: 14px;
}

.continue-panel,
.trend-panel,
.mastery-panel {
  min-height: 274px;
}

.course-facts {
  display: grid;
  gap: 12px;
}

.course-fact {
  display: grid;
  grid-template-columns: 76px minmax(0, 1fr);
  gap: 10px;
  align-items: center;
  font-size: 13px;
}

.course-fact span {
  color: #849088;
}

.course-fact b {
  color: #17251d;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.course-progress-head {
  display: flex;
  align-items: baseline;
  gap: 7px;
  margin: 16px 0 7px;
}

.course-progress-head b {
  color: #1b6340;
  font-size: 18px;
}

.course-progress-head span,
.course-progress-meta {
  color: #7c8880;
  font-size: 11px;
}

.course-progress-meta {
  display: flex;
  justify-content: space-between;
  margin-top: 9px;
}

.cp-bar-bg {
  height: 8px;
}

.cp-cta {
  width: 100%;
  min-width: 0;
  height: 38px !important;
  margin-top: auto;
  border-radius: 10px !important;
  font-size: 13px !important;
}

.trend-panel {
  overflow: hidden;
}

.trend-header {
  display: flex;
  justify-content: space-between;
  gap: 16px;
}

.trend-header .panel-hd {
  margin-bottom: 2px;
}

.trend-header p {
  margin: 0;
  color: #8a958e;
  font-size: 11px;
}

.trend-range {
  height: 30px;
  padding: 0 10px;
  border: 1px solid #e3e9e5;
  border-radius: 8px;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: #647168;
  font-size: 11px;
  white-space: nowrap;
}

.trend-legend {
  display: flex;
  gap: 18px;
  margin: 9px 0 0;
  color: #6f7b73;
  font-size: 10px;
}

.trend-legend span {
  display: flex;
  align-items: center;
  gap: 5px;
}

.trend-legend i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.trend-legend i.green { background: #2d8c5e; }
.trend-legend i.blue { background: #4e87d7; }

.trend-chart {
  margin-top: 3px;
}

.trend-chart svg {
  width: 100%;
  height: 185px;
  overflow: visible;
}

.chart-grid line {
  stroke: #e8eeea;
  stroke-width: 1;
  stroke-dasharray: 3 4;
}

.study-line,
.node-line {
  fill: none;
  stroke-width: 2.2;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.study-line { stroke: #2d8c5e; }
.node-line { stroke: #4e87d7; }
.study-dot { fill: #2d8c5e; stroke: #fff; stroke-width: 2; }
.node-dot { fill: #4e87d7; stroke: #fff; stroke-width: 1.5; }

.trend-chart text {
  fill: #8a958e;
  font-size: 9px;
}

.mastery-panel {
  padding-bottom: 12px;
}

.mastery-content {
  grid-template-columns: minmax(120px, .9fr) minmax(150px, 1.1fr);
  gap: 14px;
}

.mastery-ring-wrap {
  width: 134px;
}

.mastery-pct {
  font-size: 30px;
}

.mastery-row {
  padding: 10px 0;
  font-size: 12px;
}

.mr-val small {
  color: #7d8881;
  font-size: 10px;
  font-weight: 500;
}

.mastery-update {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  align-self: flex-start;
  padding: 0;
  border: 0;
  background: transparent;
  color: #929c96;
  font-size: 10px;
  font-family: inherit;
  cursor: pointer;
}

.mastery-update:hover {
  color: #1b6340;
}

.mastery-update:disabled {
  cursor: wait;
  opacity: 0.7;
}

.utility-grid {
  display: grid;
  grid-template-columns: minmax(230px, 1.05fr) minmax(260px, 1.15fr) minmax(210px, .9fr) minmax(300px, 1.3fr);
  gap: 14px;
}

.calendar-panel,
.activity-panel,
.goal-panel,
.advice-panel {
  min-height: 242px;
}

.cal-weekdays {
  margin-bottom: 7px;
}

.cal-cells {
  gap: 5px;
}

.cal-day {
  max-width: none;
  height: 26px;
  aspect-ratio: auto;
  display: grid;
  place-items: center;
  color: #344139;
  font-size: 10px;
  background: transparent;
}

.cal-day.filled {
  background: #79bd97;
  color: #fff;
}

.cal-day.today {
  color: #1b6340;
  box-shadow: inset 0 0 0 2px #2d8c5e;
}

.cal-day.empty {
  visibility: hidden;
}

.cal-legend {
  margin-top: 10px;
}

.act-list {
  gap: 4px;
}

.act-row {
  display: grid;
  grid-template-columns: 22px 48px minmax(0, 1fr);
  align-items: center;
  gap: 6px;
  width: 100%;
  padding: 5px 0;
  border: 0;
  background: transparent;
  color: inherit;
  font-family: inherit;
  text-align: left;
  font-size: 11px;
  cursor: pointer;
  border-radius: 8px;
  transition: background 0.2s ease;
}

.act-row:hover {
  background: #f4f8f5;
}

.act-icon {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  color: #fff;
  font-size: 10px;
}

.act-icon.green { background: #2d8c5e; }
.act-icon.blue { background: #4e87d7; }
.act-icon.orange { background: #c78335; }
.act-icon.purple { background: #745b97; }

.act-when {
  margin: 0;
  color: #7f8a83;
  font-size: 10px;
}

.act-msg {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #455149;
}

.empty-state.compact {
  padding: 28px 0 20px;
}

.panel-link {
  width: 100%;
  margin-top: auto;
  padding: 10px 0 0;
  border: 0;
  border-top: 1px solid #edf1ee;
  background: transparent;
  color: #247a4f;
  font: inherit;
  font-size: 11px;
  font-weight: 700;
  cursor: pointer;
}

.activity-panel,
.goal-panel,
.advice-panel {
  display: flex;
  flex-direction: column;
}

.goal-content {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
}

.goal-label,
.goal-remain {
  color: #7d8981;
  font-size: 11px;
}

.goal-score {
  margin: 8px 0 5px;
  color: #17251d;
  font-size: 28px;
  font-weight: 800;
}

.goal-score small {
  margin-left: 5px;
  color: #6d7971;
  font-size: 11px;
  font-weight: 500;
}

.goal-ring {
  --goal: 0%;
  width: 86px;
  height: 86px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: conic-gradient(#2d8c5e 0 var(--goal), #e4ebe7 var(--goal) 100%);
  position: relative;
}

.goal-ring::after {
  content: "";
  position: absolute;
  inset: 12px;
  border-radius: 50%;
  background: #fff;
}

.goal-ring span {
  z-index: 1;
  color: #2d8c5e;
  font-size: 21px;
}

.goal-editor {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 8px;
  font-size: 11px;
  color: #66736b;
}

.goal-editor input {
  width: 54px;
  padding: 4px 6px;
  border: 1px solid #dce5df;
  border-radius: 6px;
  color: #1b6340;
  outline: none;
}

.advice-list {
  display: grid;
  gap: 3px;
}

.advice-item {
  display: grid;
  grid-template-columns: 32px minmax(0, 1fr) 12px;
  align-items: center;
  gap: 9px;
  padding: 7px 4px;
  border: 0;
  border-bottom: 1px solid #edf1ee;
  background: transparent;
  color: #7d8981;
  text-align: left;
  cursor: pointer;
}

.advice-item:hover {
  background: #f7f9f8;
}

.advice-icon {
  width: 30px;
  height: 30px;
  border-radius: 8px;
  display: grid;
  place-items: center;
  font-size: 14px;
}

.advice-icon.orange { color: #c47a24; background: #fff2e5; }
.advice-icon.green { color: #2d8c5e; background: #eaf6ef; }
.advice-icon.purple { color: #7355a1; background: #f0ebfa; }

.advice-copy {
  min-width: 0;
  display: grid;
}

.advice-copy b {
  overflow: hidden;
  color: #28352d;
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.advice-copy small {
  overflow: hidden;
  color: #8c9690;
  font-size: 9px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.quick-strip {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  min-height: 76px;
  padding: 10px 18px;
  border: 1px solid rgba(27,99,64,.08);
  border-radius: 16px;
  background: rgba(255,255,255,.94);
  box-shadow: 0 8px 24px rgba(35,70,52,.07);
}

.quick-entry {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 5px 18px;
  border: 0;
  border-right: 1px solid #e6ebe8;
  background: transparent;
  text-align: left;
  cursor: pointer;
}

.quick-entry:last-child {
  border-right: 0;
}

.quick-entry:hover {
  background: #f6f8f7;
}

.quick-icon {
  font-size: 29px;
}

.quick-entry span:last-child {
  display: grid;
}

.quick-entry b {
  color: #26332b;
  font-size: 13px;
}

.quick-entry small {
  color: #929c96;
  font-size: 9px;
}

@media (max-width: 1500px) {
  .kpi-card {
    padding: 16px;
  }

  .kpi-watermark {
    width: 34px;
    height: 34px;
  }

  .core-grid {
    grid-template-columns: minmax(230px, .9fr) minmax(380px, 1.5fr) minmax(270px, 1.1fr);
  }

  .utility-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 1180px) {
  .kpi-cards {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .core-grid {
    grid-template-columns: 1fr 1.5fr;
  }

  .mastery-panel {
    grid-column: 1 / -1;
  }

  .mastery-content {
    grid-template-columns: 150px 1fr;
  }

  .quick-strip {
    grid-template-columns: repeat(3, 1fr);
  }

  .quick-entry:nth-child(3) {
    border-right: 0;
  }
}

@media (max-width: 820px) {
  .dashboard {
    padding: 12px 16px;
  }

  .kpi-cards,
  .utility-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .core-grid {
    grid-template-columns: 1fr;
  }

  .mastery-panel {
    grid-column: auto;
  }

  .quick-strip {
    grid-template-columns: 1fr;
  }

  .quick-entry,
  .quick-entry:nth-child(3) {
    justify-content: flex-start;
    border-right: 0;
    border-bottom: 1px solid #e6ebe8;
  }

  .quick-entry:last-child {
    border-bottom: 0;
  }
}

@media (max-width: 560px) {
  .dashboard {
    padding: 12px 16px;
  }

  .kpi-cards,
  .utility-grid {
    grid-template-columns: 1fr;
  }

  .kpi-card {
    min-height: 148px;
  }

  .mastery-content {
    grid-template-columns: 1fr;
  }
}
</style>
