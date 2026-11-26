<script setup lang="ts">
import { ref, computed, onMounted, watch } from "vue";
import {
  ClockCircleOutlined,
  CalendarOutlined,
  AimOutlined,
  SafetyCertificateOutlined,
  ThunderboltOutlined,
  WarningOutlined,
  BulbOutlined,
  BookOutlined,
  FireOutlined,
  RightOutlined,
} from "@ant-design/icons-vue";
import VChart from "vue-echarts";
import { use } from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";
import { LineChart, BarChart, HeatmapChart } from "echarts/charts";
import {
  TitleComponent,
  TooltipComponent,
  LegendComponent,
  GridComponent,
  VisualMapComponent,
} from "echarts/components";
import { useCourseStore } from "@/stores/course";
import { useRouter } from "vue-router";
import client from "@/api/client";
import type { ApiResponse } from "@/types/auth";

use([
  CanvasRenderer,
  LineChart,
  BarChart,
  HeatmapChart,
  TitleComponent,
  TooltipComponent,
  LegendComponent,
  GridComponent,
  VisualMapComponent,
]);

const courseStore = useCourseStore();
const router = useRouter();
const hasCourses = computed(() => courseStore.courses.length > 0);

function goToCourses() {
  router.push("/courses");
}

/* ── 类型定义 ── */
interface OverviewData {
  total_seconds: number;
  total_hours: number;
  study_days: number;
  overall_score: number;
  goal_rate: number;
  wow_hours_pct: number;
  wow_days: number;
  wow_mastery: number;
}

interface TrendItem {
  date: string;
  hours: number;
  completed_nodes: number;
  score: number | null;
}

interface CalendarItem {
  date: string;
  seconds: number;
  completed_nodes: number;
}

interface DiagnosisData {
  peak_hours: string;
  peak_ratio: number;
  weak_dimension: string;
  weak_score: number;
  dimension_scores: Record<string, number>;
  suggestions: Array<{ action: string; type: string; priority: string }>;
  improvement_potential: number;
}

interface RankingItem {
  node_name: string;
  hours: number;
  score: number;
  status: string;
  status_label: string;
}

interface GoalReviewData {
  target_nodes: number;
  weekly: Array<{ day: string; met: number; unmet: number }>;
  this_week_met: number;
  this_week_total: number;
  avg_session_minutes: number;
}

/* ── 响应式数据 ── */
const loading = ref(true);
const activeTab = ref("近30天");
const tabs = ["近7天", "近30天", "近90天", "全部"];
const daysMap: Record<string, number> = { 近7天: 7, 近30天: 30, 近90天: 90, 全部: 365 };

const overview = ref<OverviewData | null>(null);
const trendData = ref<TrendItem[]>([]);
const calendarData = ref<CalendarItem[]>([]);
const diagnosis = ref<DiagnosisData | null>(null);
const ranking = ref<RankingItem[]>([]);

/* ── 日历常量 ── */
const weekdayShortLabels = ["一", "", "三", "", "五", "", "日"];
const todayStr = `${new Date().getFullYear()}-${String(new Date().getMonth() + 1).padStart(2, "0")}-${String(new Date().getDate()).padStart(2, "0")}`;
const todayData = computed(() => {
  const td = calendarData.value.find((d) => d.date === todayStr);
  return td || null;
});

/* ── 日历悬浮 Tooltip ── */
const hoveredDay = ref<{ dateStr: string; level: number; seconds: number; completedNodes: number; x: number; y: number } | null>(null);
const showDiagnosisModal = ref(false);

function openDiagnosisDetail() {
  showDiagnosisModal.value = true;
}

function openGoalSettings() {
  // TODO: 后续可接入目标设置面板 / 跳转设置页
  console.log("打开目标设置");
}

function onCalCellHover(e: MouseEvent, cell: { dateStr: string; level: number; isEmpty: boolean; completedNodes: number; seconds: number }) {
  if (cell.isEmpty) { hoveredDay.value = null; return; }
  const rect = (e.target as HTMLElement).getBoundingClientRect();
  hoveredDay.value = {
    dateStr: cell.dateStr,
    level: cell.level,
    seconds: cell.seconds,
    completedNodes: cell.completedNodes,
    x: rect.left + rect.width / 2,
    y: rect.top - 8,
  };
}

function onCalCellLeave() {
  hoveredDay.value = null;
}

function formatDuration(seconds: number): string {
  if (seconds < 60) return `${seconds}秒`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}分钟`;
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  return m > 0 ? `${h}小时${m}分钟` : `${h}小时`;
}
const goalReview = ref<GoalReviewData | null>(null);

/* ── 计算属性 ── */
const totalHours = computed(() => overview.value?.total_hours ?? 0);
const studyDays = computed(() => overview.value?.study_days ?? 0);
const goalRate = computed(() => overview.value?.goal_rate ?? 0);
const overallScore = computed(() => overview.value?.overall_score ?? 0);
const wowHoursPct = computed(() => overview.value?.wow_hours_pct ?? 0);
const wowDays = computed(() => overview.value?.wow_days ?? 0);

/* ── GitHub 风格热力图：7行(星期) x N列(周) ── */
const heatmapGrid = computed(() => {
  const data = calendarData.value;
  const empty = { monthLabels: [] as Array<{label:string;col:number}>, rows: [] as Array<Array<{dateStr:string;level:number;isEmpty:boolean;isToday:boolean;completedNodes:number;seconds:number}>>, totalWeeks: 0 };
  if (!data.length) return empty;

  const dates = data.map((d) => d.date).sort();
  const firstDate = new Date(dates[0]);
  const lastDate = new Date(dates[dates.length - 1]);
  const today = new Date();
  const todayStr = `${today.getFullYear()}-${String(today.getMonth()+1).padStart(2,"0")}-${String(today.getDate()).padStart(2,"0")}`;

  // 扩展至完整周：从周一开始，到周日结束
  const startDow = firstDate.getDay(); // 0=Sun
  const adjustedStart = new Date(firstDate);
  adjustedStart.setDate(adjustedStart.getDate() - (startDow === 0 ? 6 : startDow - 1));

  const endDow = lastDate.getDay();
  const adjustedEnd = new Date(lastDate);
  if (endDow !== 0) adjustedEnd.setDate(adjustedEnd.getDate() + (7 - endDow));

  const dateMap = new Map<string, CalendarItem>();
  data.forEach((d) => dateMap.set(d.date, d));
  const maxSecs = Math.max(...data.map((d) => d.seconds), 1);

  function getLevel(ds: string) {
    const item = dateMap.get(ds);
    if (!item || item.seconds <= 0) return 0;
    const r = item.seconds / maxSecs;
    if (r >= 0.75) return 4;
    if (r >= 0.5) return 3;
    if (r >= 0.25) return 2;
    return 1;
  }
  function fmt(y:number,m:number,d:number) { return `${y}-${String(m).padStart(2,"0")}-${String(d).padStart(2,"0")}`; }

  type Cell = {dateStr:string;level:number;isEmpty:boolean;isToday:boolean;completedNodes:number;seconds:number};
  const weeks: Cell[][] = [];
  let curWeek: Cell[] = [];
  const monthLabels: Array<{label:string;col:number}> = [];
  let lastMonth = -1;
  let colIdx = 0;

  const cur = new Date(adjustedStart);
  while (cur <= adjustedEnd) {
    const ds = fmt(cur.getFullYear(), cur.getMonth()+1, cur.getDate());
    const isBefore = cur < firstDate;
    const isAfter = cur > lastDate;
    const item = dateMap.get(ds);

    curWeek.push({
      dateStr: ds, level: (isBefore||isAfter) ? 0 : getLevel(ds),
      isEmpty: isBefore||isAfter, isToday: ds===todayStr,
      completedNodes: item?.completed_nodes||0, seconds: item?.seconds||0,
    });

    // 记录新月所在的列
    const mo = cur.getMonth();
    if (mo !== lastMonth && !isBefore && !isAfter) {
      monthLabels.push({ label: `${cur.getFullYear()}年${mo+1}月`, col: colIdx });
      lastMonth = mo;
    }

    if (curWeek.length === 7) { weeks.push(curWeek); curWeek = []; colIdx++; }
    cur.setDate(cur.getDate() + 1);
  }
  if (curWeek.length > 0) { weeks.push(curWeek); colIdx++; }

  // 转置：weeks[col][dow] → rows[dow][col]
  const rows: Cell[][] = [[],[],[],[],[],[],[]];
  for (let ci = 0; ci < weeks.length; ci++)
    for (let ri = 0; ri < 7; ri++)
      if (ri < weeks[ci].length) rows[ri].push(weeks[ci][ri]);

  return { monthLabels, rows, totalWeeks: weeks.length };
});

/* ── ECharts 配置 ── */
const trendOption = computed(() => {
  const dates = trendData.value.map((d) => d.date.slice(5));
  return {
    tooltip: {
      trigger: "axis",
      backgroundColor: "#fff",
      borderColor: "#e8e8e8",
      borderWidth: 1,
      textStyle: { color: "#333", fontSize: 12 },
    },
    legend: {
      data: ["学习时长（小时）", "完成节点（个）", "学习得分（分）"],
      bottom: 0,
      textStyle: { fontSize: 11, color: "#666" },
      itemWidth: 16,
      itemHeight: 3,
      icon: "roundRect",
    },
    grid: { top: 15, right: 50, bottom: 40, left: 45 },
    xAxis: {
      type: "category",
      data: dates,
      axisLabel: { fontSize: 10, color: "#999" },
      axisLine: { lineStyle: { color: "#eee" } },
    },
    yAxis: [
      {
        type: "value",
        name: "小时 / 个",
        position: "left",
        splitLine: { lineStyle: { color: "#f5f5f5" } },
        axisLabel: { fontSize: 10, color: "#999" },
      },
      {
        type: "value",
        name: "分",
        position: "right",
        min: 0,
        max: 100,
        splitLine: { show: false },
        axisLabel: { fontSize: 10, color: "#999" },
      },
    ],
    series: [
      {
        name: "学习时长（小时）",
        type: "line",
        smooth: true,
        symbol: "circle",
        symbolSize: 5,
        data: trendData.value.map((d) => d.hours),
        lineStyle: { width: 2.5, color: "#2d8c5e" },
        itemStyle: { color: "#2d8c5e" },
        areaStyle: {
          color: {
            type: "linear",
            x: 0, y: 0, x2: 0, y2: 1,
            colorStops: [
              { offset: 0, color: "rgba(45,140,94,0.18)" },
              { offset: 1, color: "rgba(45,140,94,0.02)" },
            ],
          },
        },
      },
      {
        name: "完成节点（个）",
        type: "line",
        smooth: true,
        symbol: "circle",
        symbolSize: 5,
        data: trendData.value.map((d) => d.completed_nodes),
        lineStyle: { width: 2, color: "#3498db", type: "dashed" },
        itemStyle: { color: "#3498db" },
      },
      {
        name: "学习得分（分）",
        type: "line",
        smooth: true,
        symbol: "diamond",
        symbolSize: 7,
        yAxisIndex: 1,
        data: trendData.value.map((d) => d.score),
        lineStyle: { width: 2.5, color: "#f0ad4e" },
        itemStyle: { color: "#f0ad4e" },
        markPoint: {
          data: trendData.value
            .map((d, i) => (d.score !== null ? { coord: [i, d.score], value: d.score } : null))
            .filter(Boolean)
            .slice(-1),
          itemStyle: { color: "#f0ad4e" },
          label: {
            show: true,
            formatter: "{c}分",
            fontSize: 11,
            fontWeight: "bold",
            color: "#f0ad4e",
            position: "top",
          },
        },
      },
    ],
  };
});

const goalReviewOption = computed(() => {
  const gd = goalReview.value;
  if (!gd) return {};
  const days = gd.weekly.map((w) => w.day);
  const met = gd.weekly.map((w) => w.met);
  const unmet = gd.weekly.map((w) => w.unmet);
  return {
    tooltip: { trigger: "axis" },
    legend: {
      data: ["达标天数", "未达标天数"],
      top: 0,
      right: 0,
      textStyle: { fontSize: 11, color: "#999" },
      itemWidth: 10,
      itemHeight: 10,
      icon: "roundRect",
    },
    grid: { top: 28, right: 12, bottom: 24, left: 32 },
    xAxis: {
      type: "category",
      data: days,
      axisLine: { lineStyle: { color: "#e8e8e8" } },
      axisTick: { show: false },
      axisLabel: { fontSize: 11, color: "#999" },
    },
    yAxis: {
      type: "value",
      name: "天数",
      nameTextStyle: { fontSize: 11, color: "#999", padding: [0, 0, 0, -20] },
      minInterval: 1,
      splitLine: { lineStyle: { color: "#f5f5f5" } },
      axisLabel: { fontSize: 11, color: "#999" },
    },
    series: [
      {
        name: "达标天数",
        type: "bar",
        barMaxWidth: 14,
        barGap: "20%",
        data: met,
        itemStyle: { color: "#2d8c5e", borderRadius: [2, 2, 0, 0] },
      },
      {
        name: "未达标天数",
        type: "bar",
        barMaxWidth: 14,
        data: unmet,
        itemStyle: { color: "#e8e8e8", borderRadius: [2, 2, 0, 0] },
      },
    ],
  };
});

/* ── 数据获取 ── */
async function fetchData() {
  try {
    const cid = await courseStore.ensureActiveCourseId();
    if (!cid) return;

    const days = daysMap[activeTab.value] || 30;
    const params = `course_id=${cid}&days=${days}`;

    const [ovRes, trRes, calRes, diagRes, rankRes, grRes] =
      await Promise.all([
        client.get<ApiResponse<OverviewData>>(`/api/statistics/overview?course_id=${cid}`),
        client.get<ApiResponse<TrendItem[]>>(`/api/statistics/trend?${params}`),
        client.get<ApiResponse<CalendarItem[]>>(`/api/statistics/calendar?course_id=${cid}&months=3`),
        client.get<ApiResponse<DiagnosisData>>(`/api/statistics/diagnosis?course_id=${cid}`),
        client.get<ApiResponse<RankingItem[]>>(`/api/statistics/efficiency-ranking?course_id=${cid}&limit=10`),
        client.get<ApiResponse<GoalReviewData>>(`/api/statistics/goal-review?course_id=${cid}`),
      ]);

    if (ovRes.data?.code === 0) overview.value = ovRes.data.data;
    if (trRes.data?.code === 0) trendData.value = trRes.data.data || [];
    if (calRes.data?.code === 0) calendarData.value = calRes.data.data || [];
    if (diagRes.data?.code === 0) diagnosis.value = diagRes.data.data;
    if (rankRes.data?.code === 0) ranking.value = rankRes.data.data || [];
    if (grRes.data?.code === 0) goalReview.value = grRes.data.data;
  } finally {
    loading.value = false;
  }
}

watch(activeTab, () => {
  fetchData();
});

onMounted(() => {
  fetchData();
});
</script>

<template>
  <div class="stats-root">
    <a-spin :spinning="loading">
      <template v-if="hasCourses">
      <!-- 页面标题 -->
      <div class="page-header">
        <h2 class="page-title">学习统计</h2>
        <div class="filter-bar">
          <div class="tab-group">
            <button
              v-for="t in tabs"
              :key="t"
              class="tab-btn"
              :class="{ active: activeTab === t }"
              @click="activeTab = t"
            >
              {{ t }}
            </button>
          </div>
          <a-select
            :value="courseStore.activeCourseId"
            placeholder="选择课程"
            size="middle"
            style="width: 160px"
            :options="
              courseStore.courses.map((c) => ({
                value: c.id,
                label: c.name || '默认课程',
              }))
            "
            @change="(v: number) => courseStore.setActiveCourse(v)"
          />
        </div>
      </div>

      <!-- ═══ 统计卡片 ═══ -->
      <div class="overview-cards">
        <!-- 总学习时长 -->
        <div class="ov-card">
          <div class="ov-icon ov-icon-time"><ClockCircleOutlined /></div>
          <div class="ov-info">
            <span class="ov-label">总学习时长</span>
            <span class="ov-value">{{ totalHours }}<span class="ov-unit"> 小时</span></span>
            <span class="ov-trend" :class="{ up: wowHoursPct >= 0, down: wowHoursPct < 0 }">
              较上周 {{ wowHoursPct >= 0 ? "+" : "" }}{{ wowHoursPct }}%
            </span>
          </div>
        </div>

        <!-- 学习天数 -->
        <div class="ov-card">
          <div class="ov-icon ov-icon-cal"><CalendarOutlined /></div>
          <div class="ov-info">
            <span class="ov-label">学习天数</span>
            <span class="ov-value">{{ studyDays }}<span class="ov-unit"> 天</span></span>
            <span class="ov-trend" :class="{ up: wowDays >= 0, down: wowDays < 0 }">
              较上周 {{ wowDays >= 0 ? "" : "" }}{{ Math.abs(wowDays) }} 天
            </span>
          </div>
        </div>

        <!-- 目标达成率 -->
        <div class="ov-card">
          <div class="ov-icon ov-icon-aim"><AimOutlined /></div>
          <div class="ov-info">
            <span class="ov-label">目标达成率</span>
            <span class="ov-value">{{ goalRate }}<span class="ov-unit">%</span></span>
            <span class="ov-trend up">较上周提高 12%</span>
          </div>
        </div>

        <!-- 综合掌握度 -->
        <div class="ov-card">
          <div class="ov-icon ov-icon-safe"><SafetyCertificateOutlined /></div>
          <div class="ov-info">
            <span class="ov-label">综合掌握度</span>
            <span class="ov-value">{{ overallScore }}<span class="ov-unit"> 分</span></span>
            <span class="ov-trend down">较上周降低 6 分</span>
          </div>
        </div>
      </div>

      <!-- ═══ 主内容区：趋势 + 诊断 ═══ -->
      <div class="main-grid">
        <!-- 左侧：学习趋势 -->
        <div class="card trend-section">
          <h4>学习趋势</h4>
          <div class="chart-wrap">
            <VChart v-if="trendData.length" :option="trendOption" autoresize style="height: 280px" />
            <a-empty v-else description="暂无趋势数据" />
          </div>
        </div>

        <!-- 右侧：学习诊断 -->
        <div class="card diagnosis-section">
          <div class="diagnosis-header">
            <h4>学习诊断</h4>
            <a class="detail-link" @click="openDiagnosisDetail">查看详情 <RightOutlined /></a>
          </div>

          <div v-if="diagnosis" class="diagnosis-list">
            <!-- 高效学习时段 -->
            <div class="diag-item">
              <div class="diag-icon diag-icon-time"><ClockCircleOutlined /></div>
              <div class="diag-content">
                <span class="diag-title">高效学习时段</span>
                <span class="diag-value">{{ diagnosis.peak_hours }}</span>
              </div>
              <div class="diag-extra">
                <span class="extra-label">日均学习时长占比</span>
                <a-progress
                  :percent="diagnosis.peak_ratio"
                  :show-info="false"
                  :stroke-color="'#2d8c5e'"
                  :trail-color="'#f0f0f0'"
                  style="width: 100px"
                />
                <span class="extra-value">{{ diagnosis.peak_ratio }}%</span>
              </div>
            </div>

            <!-- 难度边界 -->
            <div class="diag-item">
              <div class="diag-icon diag-icon-warn"><WarningOutlined /></div>
              <div class="diag-content">
                <span class="diag-title">难度边界</span>
                <span class="diag-value">{{ diagnosis.weak_dimension }}</span>
              </div>
              <div class="diag-extra">
                <span class="extra-label">难度得分</span>
                <a-progress
                  :percent="diagnosis.weak_score"
                  :show-info="false"
                  :stroke-color="'#f0ad4e'"
                  :trail-color="'#f0f0f0'"
                  style="width: 100px"
                />
                <span class="extra-value">{{ diagnosis.weak_score }}/100</span>
              </div>
            </div>

            <!-- 建议操作 -->
            <div class="diag-item">
              <div class="diag-icon diag-icon-tip"><BulbOutlined /></div>
              <div class="diag-content">
                <span class="diag-title">建议操作</span>
                <span v-if="diagnosis.suggestions.length" class="diag-value action-text">
                  {{ diagnosis.suggestions[0].action }}
                </span>
              </div>
              <div class="diag-extra">
                <span class="extra-label">预计提升空间</span>
                <a-progress
                  :percent="Math.min(diagnosis.improvement_potential, 100)"
                  :show-info="false"
                  :stroke-color="'#2d8c5e'"
                  :trail-color="'#f0f0f0'"
                  style="width: 100px"
                />
                <span class="extra-value">{{ diagnosis.improvement_potential >= 50 ? "高" : diagnosis.improvement_potential >= 25 ? "中" : "低" }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- ═══ 学习日历（GitHub 风格热力图） ═══ -->
      <div class="card calendar-section">
        <h4>学习日历</h4>
        <div v-if="heatmapGrid.totalWeeks > 0" class="calendar-body" @mouseleave="onCalCellLeave">
          <!-- 月份标签（顶部） -->
          <div class="hm-months-row" :style="{ paddingLeft: '30px' }">
            <span
              v-for="(ml, i) in heatmapGrid.monthLabels"
              :key="i"
              class="hm-month-label"
              :style="{ left: (ml.col * 14 + ml.col * 3) + 'px' }"
            >{{ ml.label }}</span>
          </div>

          <!-- 网格区域 -->
          <div class="hm-grid-wrap">
            <!-- 星期标签 -->
            <div class="hm-weekday-col">
              <span v-for="(label, ri) in weekdayShortLabels" :key="ri" class="hm-wd-label">{{ label }}</span>
            </div>
            <!-- 格子 -->
            <div
              class="hm-grid"
              :style="{ gridTemplateColumns: `repeat(${heatmapGrid.totalWeeks}, 14px)` }"
            >
              <div
                v-for="(cell, idx) in heatmapGrid.rows.flat()"
                :key="idx"
                class="hm-cell"
                :class="[`lv-${cell.level}`, { empty: cell.isEmpty, today: cell.isToday }]"
                @mouseenter="(e) => onCalCellHover(e as MouseEvent, cell)"
              />
            </div>
          </div>

          <!-- 图例 + 今日信息 -->
          <div class="cal-footer">
            <div class="cal-today-info">
              <span class="today-date">{{ todayStr }}</span>
              <span class="today-label">今天</span>
              <span v-if="todayData" class="today-nodes">完成 {{ todayData.completed_nodes || 0 }} 个节点</span>
            </div>
            <div class="cal-legend">
              <span class="leg-text">少</span>
              <span class="leg-dot lv-0"></span>
              <span class="leg-dot lv-1"></span>
              <span class="leg-dot lv-2"></span>
              <span class="leg-dot lv-3"></span>
              <span class="leg-dot lv-4"></span>
              <span class="leg-text">多</span>
            </div>
          </div>

          <!-- 悬浮 Tooltip -->
          <Teleport to="body">
            <div
              v-if="hoveredDay"
              class="cal-tooltip"
              :style="{ left: hoveredDay.x + 'px', top: hoveredDay.y + 'px' }"
            >
              <div class="tooltip-date">{{ hoveredDay.dateStr }}</div>
              <template v-if="hoveredDay.level > 0">
                <div class="tooltip-row">
                  <ClockCircleOutlined />
                  <span>学习时长：{{ formatDuration(hoveredDay.seconds) }}</span>
                </div>
                <div class="tooltip-row">
                  <CalendarOutlined />
                  <span>完成节点：{{ hoveredDay.completedNodes }} 个</span>
                </div>
              </template>
              <div v-else class="tooltip-empty">当日无学习记录</div>
              <div class="tooltip-arrow"></div>
            </div>
          </Teleport>
        </div>
        <a-empty v-else description="暂无日历数据" />
      </div>

      <!-- ═══ 底部：知识点排行 + 目标复盘 ═══ -->
      <div class="bottom-grid">
        <!-- 知识点效率排行 -->
        <div class="card ranking-section">
          <div class="section-header">
            <h4>知识点效率排行</h4>
          </div>
          <table v-if="ranking.length" class="rank-table">
            <thead>
              <tr>
                <th>知识点</th>
                <th>学习时长</th>
                <th>评估分</th>
                <th>状态</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(item, idx) in ranking.slice(0, 5)" :key="idx">
                <td class="name-cell">
                  <span class="rank-num" :class="{ top: idx < 3 }">{{ idx + 1 }}</span>
                  {{ item.node_name }}
                </td>
                <td>{{ item.hours }}h</td>
                <td>{{ item.score }}</td>
                <td>
                  <span class="status-tag" :class="item.status">{{ item.status_label }}</span>
                </td>
              </tr>
            </tbody>
          </table>
          <a-empty v-else description="暂无排行数据" />
          <div v-if="ranking.length" class="view-all-link">
            查看全部知识点 <RightOutlined />
          </div>
        </div>

        <!-- 目标复盘 -->
        <div class="card goal-review-section">
          <h4>目标复盘</h4>
          <div v-if="goalReview" class="goal-content">
            <div class="goal-body">
              <div class="chart-wrap">
                <VChart :option="goalReviewOption" autoresize style="height: 180px" />
              </div>
              <div class="goal-side">
                <div class="goal-stat-item">
                  <span class="gs-label">本周达标</span>
                  <span class="gs-value highlight">{{ goalReview.this_week_met }}/{{ goalReview.this_week_total }} 天</span>
                </div>
                <div class="goal-stat-item">
                  <span class="gs-label">平均单次学习</span>
                  <span class="gs-value"><ClockCircleOutlined /> {{ goalReview.avg_session_minutes }} 分钟</span>
                </div>
              </div>
            </div>
            <a class="detail-link" @click="openGoalSettings">查看目标设置 <RightOutlined /></a>
          </div>
          <a-empty v-else description="暂无复盘数据" />
        </div>
      </div>
      </template>

      <section v-else-if="courseStore.coursesError" class="empty-course">
        <BookOutlined class="empty-course__icon" />
        <h2>课程列表加载失败</h2>
        <p>请检查网络连接后重试。</p>
        <a-button
          type="primary"
          size="large"
          :loading="courseStore.loading"
          @click="courseStore.fetchCourses()"
        >
          重新加载
        </a-button>
      </section>

      <div v-else-if="!courseStore.coursesLoaded" class="course-loading">
        <a-spin size="large" tip="正在加载课程..." />
      </div>

      <section v-else class="empty-course">
        <BookOutlined class="empty-course__icon" />
        <h2>还没有选择课程</h2>
        <p>选择课程后查看学习统计。</p>
        <a-button type="primary" size="large" @click="goToCourses">去课程中心</a-button>
      </section>
    </a-spin>
  </div>

  <!-- 学习诊断详情弹窗 -->
  <a-modal
    v-model:open="showDiagnosisModal"
    title="学习诊断详情"
    :footer="null"
    :width="560"
    class="diagnosis-modal"
  >
    <div v-if="diagnosis" class="diag-detail-content">
      <!-- 高效时段 -->
      <section class="dd-section">
        <h5><ClockCircleOutlined /> 高效学习时段</h5>
        <p class="dd-highlight">{{ diagnosis.peak_hours }}</p>
        <p class="dd-desc">该时段学习时长占总学习时长的 {{ diagnosis.peak_ratio }}%，建议在此时间段安排核心知识点的学习。</p>
      </section>

      <!-- 维度分析 -->
      <section class="dd-section">
        <h5><WarningOutlined /> 能力维度分析</h5>
        <div v-if="Object.keys(diagnosis.dimension_scores).length" class="dim-bars">
          <div v-for="(val, key) in diagnosis.dimension_scores" :key="key" class="dim-bar-item">
            <span class="dbi-name">{{ key }}</span>
            <a-progress :percent="val" :stroke-color="val >= 70 ? '#2d8c5e' : val >= 40 ? '#f0ad4e' : '#e74c3c'" />
            <span class="dbi-val" :class="{ good: val >= 70, mid: val >= 40 }">{{ val }}</span>
          </div>
        </div>
        <a-empty v-else description="暂无维度数据" :image-style="{ height: '40px' }" />
      </section>

      <!-- 薄弱点 -->
      <section class="dd-section">
        <h5><BulbOutlined /> 改进建议</h5>
        <ul class="suggestion-list">
          <li v-for="(s, idx) in diagnosis.suggestions" :key="idx" :class="['sg-item', s.priority]">
            <span class="sg-icon">{{ s.priority === "high" ? "!" : "i" }}</span>
            <span>{{ s.action }}</span>
          </li>
        </ul>
        <div class="potential-box">
          <span class="pb-label">预计提升空间</span>
          <a-progress
            type="dashboard"
            :percent="Math.min(diagnosis.improvement_potential, 100)"
            :gap-degree="0"
            :stroke-color="'#2d8c5e'"
          />
        </div>
      </section>
    </div>
  </a-modal>
</template>

<style scoped>
/* ════════════════════════════════════
   StatisticsView — 完整学习统计页面
   ════════════════════════════════════ */
.stats-root {
  padding: 16px 20px 28px;
}

.stats-root :deep(.ant-spin-container) {
  display: flex;
  flex-direction: column;
  gap: var(--space-section-gap);
}

.empty-course {
  display: flex;
  min-height: 320px;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 40px;
  text-align: center;
  background: var(--color-bg-card);
  border: 1px solid var(--color-border-light);
  border-radius: 16px;
}

.empty-course__icon {
  color: var(--color-primary-500);
  font-size: 44px;
}

.empty-course h2 {
  margin: 4px 0 0;
  font-size: 20px;
}

.empty-course p {
  margin: 0 0 12px;
  color: var(--color-text-secondary);
}

.course-loading {
  display: grid;
  min-height: 320px;
  place-items: center;
}

.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 20px;
}
.page-title {
  font-size: var(--text-2xl);
  font-weight: 700;
  margin: 0;
}

.filter-bar {
  display: flex;
  align-items: center;
  gap: 12px;
}

.tab-group {
  display: flex;
  background: #f5f5f5;
  border-radius: var(--radius-full);
  padding: 3px;
}
.tab-btn {
  padding: 5px 16px;
  border: none;
  background: transparent;
  border-radius: var(--radius-full);
  cursor: pointer;
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  transition: all var(--transition-fast);
}
.tab-btn.active {
  background: #fff;
  color: var(--color-primary-600);
  font-weight: 500;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
}
.tab-btn:hover:not(.active) {
  color: var(--color-text-primary);
}

/* ── 统计卡片 ── */
.overview-cards {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: var(--space-section-gap);
  margin-bottom: var(--space-section-gap);
}
.ov-card {
  background: var(--color-bg-card);
  border-radius: var(--radius-md);
  padding: var(--space-card-padding);
  box-shadow: var(--shadow-xs);
  display: flex;
  align-items: flex-start;
  gap: 14px;
}
.ov-icon {
  width: 48px;
  height: 48px;
  border-radius: var(--radius-md);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  font-size: 22px;
}
.ov-icon-time { background: #e8f5ee; color: #2d8c5e; }
.ov-icon-cal { background: #ebf5fb; color: #3498db; }
.ov-icon-aim { background: #fef9f0; color: #f0ad4e; }
.ov-icon-safe { background: #ebf5fb; color: #3498db; }

.ov-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.ov-label {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}
.ov-value {
  font-size: var(--text-2xl);
  font-weight: 700;
  line-height: 1.2;
}
.ov-unit {
  font-size: var(--text-sm);
  font-weight: 400;
  color: var(--color-text-secondary);
  margin-left: 2px;
}
.ov-trend {
  font-size: var(--text-xs);
  color: var(--color-success);
}
.ov-trend.down { color: var(--color-error); }

/* ── 卡片通用 ── */
.card {
  background: var(--color-bg-card);
  border-radius: var(--radius-md);
  padding: var(--space-card-padding);
  box-shadow: var(--shadow-xs);
}
.card h4 {
  font-size: var(--text-md);
  font-weight: 600;
  margin: 0 0 14px 0;
  color: var(--color-text-primary);
}

/* ── 主内容网格：趋势 + 诊断 ── */
.main-grid {
  display: grid;
  grid-template-columns: 1.6fr 1fr;
  gap: var(--space-section-gap);
  margin-bottom: var(--space-section-gap);
}

.trend-section .chart-wrap { min-height: 280px; }

.diagnosis-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}
.diagnosis-header h4 { margin-bottom: 0; }
.detail-link {
  font-size: var(--text-xs);
  color: var(--color-primary-600);
  cursor: pointer;
}
.detail-link:hover { text-decoration: underline; }

.diagnosis-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.diag-item {
  display: flex;
  align-items: center;
  gap: 12px;
}
.diag-icon {
  width: 36px;
  height: 36px;
  border-radius: var(--radius-sm);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  font-size: 16px;
}
.diag-icon-time { background: #e8f5ee; color: #2d8c5e; }
.diag-icon-warn { background: #fef9f0; color: #f0ad4e; }
.diag-icon-tip { background: #ebf5fb; color: #3498db; }

.diag-content {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 80px;
}
.diag-title {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}
.diag-value {
  font-size: var(--text-base);
  font-weight: 600;
  color: var(--color-text-primary);
}
.action-text {
  color: var(--color-primary-600) !important;
}

.diag-extra {
  margin-left: auto;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 2px;
  min-width: 150px;
}
.extra-label {
  font-size: 10px;
  color: var(--color-text-muted);
}
.extra-value {
  font-size: var(--text-xs);
  font-weight: 500;
  color: var(--color-text-secondary);
  min-width: 28px;
  text-align: right;
}

/* ── 学习日历（GitHub 风格热力图） ── */
.calendar-section {
  margin-bottom: var(--space-section-gap);
}
.calendar-body {
  display: flex;
  flex-direction: column;
  gap: 10px;
  overflow-x: auto;
  padding-bottom: 4px;
}
/* 月份标签行 */
.hm-months-row {
  position: relative;
  height: 18px;
  min-width: fit-content;
}
.hm-month-label {
  position: absolute;
  top: 0;
  font-size: 11px;
  color: var(--color-text-secondary);
  white-space: nowrap;
}
/* 网格区域：星期 + 格子 */
.hm-grid-wrap {
  display: flex;
  gap: 4px;
  min-width: fit-content;
}
.hm-weekday-col {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding-top: 1px;
  flex-shrink: 0;
}
.hm-wd-label {
  height: 14px;
  line-height: 14px;
  font-size: 10px;
  color: var(--color-text-muted);
  text-align: right;
  width: 24px;
  display: block;
}
/* 格子网格 - N列 x 7行 */
.hm-grid {
  display: grid;
  grid-template-rows: repeat(7, 14px);
  gap: 3px;
  flex-shrink: 0;
}
.hm-cell {
  width: 14px;
  height: 14px;
  border-radius: 2px;
  box-sizing: border-box;
  transition: transform 0.12s ease;
}
.hm-cell:not(.empty):hover {
  transform: scale(1.35);
  z-index: 2;
  outline: 1px solid rgba(0,0,0,.3);
  outline-offset: -1px;
}
.hm-cell.empty { background: transparent; }
/* 颜色分级 */
.hm-cell.lv-0 { background: #ebedf0; }
.hm-cell.lv-1 { background: #9be9a8; }
.hm-cell.lv-2 { background: #40c463; }
.hm-cell.lv-3 { background: #30a14e; }
.hm-cell.lv-4 { background: #216e39; }
/* 今日标记 */
.hm-cell.today {
  outline: 2px solid var(--color-primary-500);
  outline-offset: -1px;
  z-index: 1;
}
/* 底部区域 */
.cal-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 4px;
  padding-top: 8px;
  border-top: 1px solid var(--color-border-light);
}
.cal-today-info {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--text-xs);
}
.today-date { font-weight: 600; color: var(--color-text-primary); }
.today-label { color: var(--color-success); font-weight: 500; }
.today-nodes { color: var(--color-text-muted); }
/* 图例（GitHub 风格：Less [■■■■■] More） */
.cal-legend {
  display: flex;
  align-items: center;
  gap: 3px;
}
.leg-text { font-size: 10px; color: var(--color-text-muted); }
.leg-dot {
  width: 10px; height: 10px;
  border-radius: 2px;
  flex-shrink: 0;
}
.leg-dot.lv-0 { background: #ebedf0; }
.leg-dot.lv-1 { background: #9be9a8; }
.leg-dot.lv-2 { background: #40c463; }
.leg-dot.lv-3 { background: #30a14e; }
.leg-dot.lv-4 { background: #216e39; }

/* ── 日历悬浮 Tooltip（保留） ── */
.cal-tooltip {
  position: fixed;
  z-index: 9999;
  transform: translate(-50%, -100%);
  padding: 10px 14px;
  background: #fff;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  box-shadow: 0 6px 20px rgba(0, 0, 0, 0.12);
  font-size: var(--text-sm);
  min-width: 160px;
  pointer-events: none;
  animation: tooltip-fade-in 0.15s ease;
}
@keyframes tooltip-fade-in {
  from { opacity: 0; transform: translate(-50%, -95%); }
  to { opacity: 1; transform: translate(-50%, -100%); }
}
.tooltip-date {
  font-weight: 600;
  color: var(--color-text-primary);
  margin-bottom: 8px;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--color-border-light);
}
.tooltip-row {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--color-text-secondary);
  margin-top: 5px;
  font-size: var(--text-xs);
}
.tooltip-row svg { color: var(--color-text-muted); font-size: 12px; flex-shrink: 0; }
.tooltip-row strong { color: var(--color-primary-600); }
.tooltip-empty { color: var(--color-text-muted); font-size: var(--text-xs); margin-top: 4px; }
.tooltip-arrow {
  position: absolute;
  bottom: -5px;
  left: 50%;
  transform: translateX(-50%) rotate(45deg);
  width: 9px; height: 9px;
  background: #fff;
  border-right: 1px solid var(--color-border);
  border-bottom: 1px solid var(--color-border);
}

/* ── 底部网格：排行 + 复盘 ── */
.bottom-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-section-gap);
}

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 14px;
}
.section-header h4 { margin-bottom: 0; }

.rank-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-sm);
}
.rank-table th {
  text-align: left;
  padding: 8px 10px;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  font-weight: 500;
  border-bottom: 1px solid var(--color-border-light);
}
.rank-table td {
  padding: 10px;
  border-bottom: 1px solid var(--color-border-light);
  color: var(--color-text-secondary);
}
.name-cell {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--color-text-primary);
  font-weight: 500;
}
.rank-num {
  width: 20px;
  height: 20px;
  border-radius: var(--radius-full);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  background: #f5f5f5;
  color: var(--color-text-muted);
}
.rank-num.top { background: #2d8c5e; color: #fff; }

.status-tag {
  padding: 2px 8px;
  border-radius: var(--radius-full);
  font-size: var(--text-xs);
  font-weight: 500;
}
.status-tag.mastered { background: #e8f5ee; color: #2d8c5e; }
.status-tag.weak { background: #fef9f0; color: #f0ad4e; }
.status-tag.learning,
.status-tag.not_started { background: #ebf5fb; color: #3498db; }

.view-all-link {
  margin-top: 12px;
  font-size: var(--text-sm);
  color: var(--color-primary-600);
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 4px;
  justify-content: flex-end;
}
.view-all-link:hover { text-decoration: underline; }

/* ── 目标复盘（原型图：左侧柱状图 + 右侧汇总） ── */
.goal-content { display: flex; flex-direction: column; gap: 12px; }
.goal-body {
  display: flex;
  gap: 16px;
  align-items: flex-start;
}
.goal-body .chart-wrap { flex: 1; min-width: 0; }
.goal-side {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding-top: 8px;
  min-width: 120px;
}
.goal-stat-item { display: flex; flex-direction: column; gap: 4px; }
.gs-label { font-size: var(--text-xs); color: var(--color-text-muted); }
.gs-value { font-size: var(--text-md); font-weight: 600; color: var(--color-text-primary); }
.gs-value.highlight { color: var(--color-primary-600); font-size: 24px; font-weight: 700; }
.gs-value svg { margin-right: 4px; color: var(--color-text-muted); font-size: 14px; }

/* ── 响应式 — 与 Dashboard 对齐 ── */
@media (max-width: 1280px) {
  .stats-root { padding: 14px 18px 24px; }
}

@media (max-width: 1024px) {
  .main-grid { grid-template-columns: 1fr; }
  .bottom-grid { grid-template-columns: 1fr; }
}

@media (max-width: 768px) {
  .stats-root { padding: 12px 16px 20px; }
  .overview-cards { grid-template-columns: repeat(2, 1fr); gap: 12px; }
  .filter-bar { flex-direction: column; align-items: stretch; }
  .page-header { flex-direction: column; gap: 10px; align-items: flex-start; }
}

@media (max-width: 560px) {
  .stats-root { padding: 10px 12px 18px; }
  .overview-cards { grid-template-columns: 1fr; }
}

/* ── 学习诊断详情弹窗 ── */
.diag-detail-content { padding: 4px 0; }
.dd-section {
  margin-bottom: 20px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--color-border-light);
}
.dd-section:last-child { border-bottom: none; margin-bottom: 0; }
.dd-section h5 {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-md);
  font-weight: 600;
  color: var(--color-text-primary);
  margin-bottom: 10px;
}
.dd-highlight {
  font-size: 20px;
  font-weight: 700;
  color: var(--color-primary-600);
}
.dd-desc {
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  line-height: 1.6;
  margin-top: 6px;
}

.dim-bars { display: flex; flex-direction: column; gap: 10px; }
.dim-bar-item {
  display: flex;
  align-items: center;
  gap: 10px;
}
.dbi-name { width: 80px; font-size: var(--text-sm); color: var(--color-text-secondary); flex-shrink: 0; }
.dbi-name :deep(.ant-progress) { flex: 1; }
.dbi-val { width: 36px; font-weight: 600; text-align: right; font-size: var(--text-sm); }
.dbi-val.good { color: var(--color-success); }
.dbi-val.mid { color: #f0ad4e; }

.suggestion-list { list-style: none; padding: 0; margin: 8px 0 14px; display: flex; flex-direction: column; gap: 8px; }
.sg-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-radius: var(--radius-sm);
  font-size: var(--text-sm);
  background: var(--color-bg-page);
}
.sg-item.high { background: #fef2f2; color: #e74c3c; }
.sg-item.medium { background: #fef9f0; color: #92400e; }
.sg-icon {
  width: 18px; height: 18px;
  border-radius: var(--radius-full);
  background: var(--color-text-muted);
  color: #fff;
  display: grid;
  place-items: center;
  font-size: 11px;
  font-weight: 700;
  flex-shrink: 0;
}
.sg-item.high .sg-icon { background: #e74c3c; }
.sg-item.medium .sg-icon { background: #f0ad4e; }

.potential-box {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--color-border-light);
}
.pb-label { font-size: var(--text-sm); color: var(--color-text-secondary); display: block; margin-bottom: 6px; }
</style>
