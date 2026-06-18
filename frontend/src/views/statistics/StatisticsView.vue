<script setup lang="ts">
import { ref, computed, onMounted } from "vue";
import {
  CalendarOutlined, ClockCircleOutlined, TrophyOutlined, RiseOutlined,
} from "@ant-design/icons-vue";
import { getCourseProgress, type CourseProgress } from "@/api/path";
import { getCourseAssessment, type CourseAssessmentResult } from "@/api/assessment";
import { useCourseStore } from "@/stores/course";
import client from "@/api/client";
import type { ApiResponse } from "@/types/auth";

const courseStore = useCourseStore();

const progress = ref<CourseProgress | null>(null);
const assessment = ref<CourseAssessmentResult | null>(null);
const overview = ref<{ total_seconds: number; session_count: number; study_days: number } | null>(null);
const calendarData = ref<{ date: string; seconds: number }[]>([]);
const loading = ref(true);

const studyDays = computed(() => overview.value?.study_days ?? 0);
const totalHours = computed(() => {
  if (!overview.value) return 0;
  return Math.round(overview.value.total_seconds / 360) / 10;
});
const sessionCount = computed(() => overview.value?.session_count ?? 0);

// 学习日历
const calendarMonths = computed(() => {
  const activeDates = new Set(calendarData.value.map((d) => d.date));
  const months: { label: string; weeks: { day: number; date: number; active: boolean }[][] }[] = [];
  const now = new Date();
  for (let m = 2; m >= 0; m--) {
    const d = new Date(now.getFullYear(), now.getMonth() - m, 1);
    const label = `${d.getFullYear()}年${d.getMonth() + 1}月`;
    const daysInMonth = new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate();
    const weeks: { day: number; date: number; active: boolean }[][] = [];
    let week: { day: number; date: number; active: boolean }[] = [];
    const startDow = (d.getDay() + 6) % 7;
    for (let i = 0; i < startDow; i++) week.push({ day: i, date: 0, active: false });
    for (let date = 1; date <= daysInMonth; date++) {
      const dc = new Date(d.getFullYear(), d.getMonth(), date);
      const dateStr = `${dc.getFullYear()}-${String(dc.getMonth() + 1).padStart(2, "0")}-${String(date).padStart(2, "0")}`;
      week.push({ day: (dc.getDay() + 6) % 7, date, active: activeDates.has(dateStr) });
      if (week.length === 7 || date === daysInMonth) { weeks.push(week); week = []; }
    }
    if (week.length) weeks.push(week);
    months.push({ label, weeks });
  }
  return months;
});

onMounted(async () => {
  try {
    const cid = await courseStore.ensureActiveCourseId();
    if (!cid) return;
    const [pRes, aRes, ovRes, calRes] = await Promise.all([
      getCourseProgress(cid).catch(() => null),
      getCourseAssessment(cid).catch(() => null),
      client.get<ApiResponse<any>>(`/api/statistics/overview?course_id=${cid}`).catch(() => null),
      client.get<ApiResponse<any[]>>(`/api/statistics/calendar?course_id=${cid}`).catch(() => null),
    ]);
    if (pRes?.data?.code === 0) progress.value = pRes.data.data;
    if (aRes?.data?.code === 0) assessment.value = aRes.data.data;
    if (ovRes?.data?.code === 0) overview.value = ovRes.data.data;
    if (calRes?.data?.code === 0) calendarData.value = calRes.data.data || [];
  } catch { } finally { loading.value = false; }
});
</script>

<template>
  <div class="stats-root">
    <a-spin :spinning="loading">
      <h2 class="page-title">学习统计</h2>

      <!-- 总览卡片 -->
      <div class="overview-cards">
        <div class="ov-card">
          <div class="ov-icon ov-icon-info"><ClockCircleOutlined class="ov-icon-svg" /></div>
          <div class="ov-info"><span class="ov-value">{{ totalHours }}<span class="ov-unit">小时</span></span><span class="ov-label">总学习时长</span></div>
        </div>
        <div class="ov-card">
          <div class="ov-icon ov-icon-success"><TrophyOutlined class="ov-icon-svg" /></div>
          <div class="ov-info">
            <span class="ov-value">{{ progress?.completed_nodes_count ?? '-' }}</span>
            <span class="ov-label">完成节点</span>
          </div>
        </div>
        <div class="ov-card">
          <div class="ov-icon ov-icon-warning"><RiseOutlined class="ov-icon-svg" /></div>
          <div class="ov-info">
            <span class="ov-value">{{ assessment?.overall_score ?? '-' }}<span v-if="assessment" class="ov-unit">分</span></span>
            <span class="ov-label">评估得分</span>
          </div>
        </div>
        <div class="ov-card">
          <div class="ov-icon ov-icon-accent"><CalendarOutlined class="ov-icon-svg" /></div>
          <div class="ov-info"><span class="ov-value">{{ studyDays }}</span><span class="ov-label">学习天数</span></div>
        </div>
      </div>

      <!-- 学习日历 -->
      <div class="calendar-section">
        <h4>学习日历</h4>
        <div class="calendar-grid">
          <div class="cal-weekdays">
            <span v-for="d in ['一','二','三','四','五','六','日']" :key="d">{{ d }}</span>
          </div>
          <div v-for="month in calendarMonths" :key="month.label" class="cal-month">
            <span class="cal-month-label">{{ month.label }}</span>
            <div class="cal-month-grid">
              <div v-for="(week, wi) in month.weeks" :key="wi" class="cal-week">
                <div v-for="(day, di) in week" :key="di" class="cal-day" :class="{ empty: day.date === 0, active: day.active }" :title="day.date ? `${month.label.replace('年','-').replace('月','')}-${String(day.date).padStart(2,'0')}` : ''" />
              </div>
            </div>
          </div>
        </div>
        <div class="cal-legend">
          <span class="cal-dot cal-dot-empty" /> 未学习
          <span class="cal-dot cal-dot-active" /> 已学习
        </div>
      </div>

      <!-- 评估维度 -->
      <div v-if="assessment?.dimension_scores" class="dim-section">
        <h4>课程维度得分</h4>
        <div class="dim-list">
          <div v-for="(val, key) in assessment.dimension_scores" :key="key" class="dim-bar-item">
            <span class="dbi-label">{{ key }}</span>
            <a-progress :percent="val" :size="'small'" :stroke-color="val >= 70 ? 'var(--color-success)' : 'var(--color-warning)'" style="flex:1;margin:0 12px;" />
            <span class="dbi-score">{{ val }}分</span>
          </div>
        </div>
      </div>
    </a-spin>
  </div>
</template>

<style scoped>
/* ════════════════════════════════════
   StatisticsView — 统一设计系统
   ════════════════════════════════════ */
.stats-root { max-width: var(--space-content-max-width); margin: 0 auto; }
.page-title { font-size: var(--text-2xl); margin-bottom: 24px; }

.overview-cards { display: grid; grid-template-columns: repeat(4,1fr); gap: var(--space-section-gap); margin-bottom: 24px; }
.ov-card { background: var(--color-bg-card); border-radius: var(--radius-md); padding: var(--space-card-padding); box-shadow: var(--shadow-xs); display: flex; align-items: center; gap: 14px; }
.ov-icon { width: 48px; height: 48px; border-radius: var(--radius-md); display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.ov-icon-info { background: var(--color-info-light); }
.ov-icon-success { background: var(--color-success-light); }
.ov-icon-warning { background: var(--color-warning-light); }
.ov-icon-accent { background: var(--color-primary-50); }
.ov-icon-svg { font-size: var(--text-2xl); color: var(--color-primary-500); }
.ov-icon-success .ov-icon-svg { color: var(--color-success); }
.ov-icon-warning .ov-icon-svg { color: var(--color-warning); }
.ov-icon-accent .ov-icon-svg { color: var(--color-primary-600); }
.ov-value { font-size: var(--text-2xl); font-weight: 700; display: block; }
.ov-unit { font-size: var(--text-base); font-weight: 500; color: var(--color-text-secondary); }
.ov-label { font-size: var(--text-xs); color: var(--color-text-muted); display: block; }

/* 学习日历 */
.calendar-section { background: var(--color-bg-card); border-radius: var(--radius-md); padding: var(--space-card-padding); box-shadow: var(--shadow-xs); margin-bottom: 24px; }
.calendar-section h4 { margin-bottom: 16px; }
.calendar-grid { display: flex; gap: 24px; overflow-x: auto; }
.cal-weekdays { display: flex; flex-direction: column; gap: 2px; padding-top: 20px; }
.cal-weekdays span { font-size: 11px; color: var(--color-text-muted); height: 14px; line-height: 14px; }
.cal-month-label { font-size: var(--text-xs); color: var(--color-text-secondary); margin-bottom: 4px; display: block; }
.cal-month-grid { display: flex; gap: 2px; }
.cal-week { display: flex; flex-direction: column; gap: 2px; }
.cal-day { width: 14px; height: 14px; border-radius: var(--radius-xs); background: var(--color-border-light); }
.cal-day.empty { background: transparent; }
.cal-day.active { background: var(--color-primary-500); }
.cal-legend { display: flex; align-items: center; gap: 6px; margin-top: 12px; font-size: var(--text-xs); color: var(--color-text-muted); }
.cal-dot { width: 12px; height: 12px; border-radius: var(--radius-xs); display: inline-block; }
.cal-dot-empty { background: var(--color-border-light); }
.cal-dot-active { background: var(--color-primary-500); }

/* 维度 */
.dim-section { background: var(--color-bg-card); border-radius: var(--radius-md); padding: var(--space-card-padding); box-shadow: var(--shadow-xs); }
.dim-section h4 { margin-bottom: 16px; }
.dim-bar-item { display: flex; align-items: center; margin-bottom: 10px; }
.dbi-label { width: 100px; font-size: var(--text-sm); color: var(--color-text-secondary); flex-shrink: 0; }
.dbi-score { font-size: var(--text-sm); font-weight: 500; }

@media (max-width: 800px) { .overview-cards { grid-template-columns: repeat(2,1fr); } }
@media (max-width: 500px) { .overview-cards { grid-template-columns: 1fr; } }
</style>
