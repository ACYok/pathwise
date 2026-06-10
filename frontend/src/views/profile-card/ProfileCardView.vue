<script setup lang="ts">
import { ref, computed, onMounted } from "vue";
import { useRouter } from "vue-router";
import VChart from "vue-echarts";
import { use } from "echarts/core";
import { RadarChart } from "echarts/charts";
import { TooltipComponent, LegendComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import type { EChartsOption } from "echarts";
import {
  IdcardOutlined,
  TrophyOutlined,
  CalendarOutlined,
  RiseOutlined,
  FireOutlined,
  BookOutlined,
  UserOutlined,
  ClockCircleOutlined,
  BulbOutlined,
  WarningOutlined,
  MobileOutlined,
} from "@ant-design/icons-vue";
import { notifyError } from "@/utils/notify";
import { useAuthStore } from "@/stores/auth";
import { useProfileStore } from "@/stores/profile";
import { useCourseStore } from "@/stores/course";
import { getCourseProgress, getCurrentPath, type CourseProgress } from "@/api/path";
import { getCourseAssessment, type CourseAssessmentResult } from "@/api/assessment";
import client from "@/api/client";
import type { ApiResponse } from "@/types/auth";

use([RadarChart, TooltipComponent, LegendComponent, CanvasRenderer]);

const authStore = useAuthStore();
const profileStore = useProfileStore();
const courseStore = useCourseStore();
const router = useRouter();

const loading = ref(true);
const progress = ref<CourseProgress | null>(null);
const assessment = ref<CourseAssessmentResult | null>(null);
const versions = ref<any[]>([]);
const radarData = ref<{ dimensions: string[]; requirement: number[]; mastery: number[]; max: number } | null>(null);
const studyDays = ref(0);
const streakDays = ref(0);

const profile = computed(() => profileStore.profile);

const dimensionCards = computed(() => {
  if (!profile.value) return [];
  return [
    { key: "major", label: "专业背景", icon: BookOutlined, color: "#2d8c5e", value: profile.value.major },
    { key: "grade", label: "年级", icon: UserOutlined, color: "#8b5cf6", value: profile.value.grade },
    { key: "knowledge_base", label: "知识基础", icon: BulbOutlined, color: "#f59e0b", value: profile.value.knowledge_base },
    { key: "learning_goal", label: "学习目标", icon: TrophyOutlined, color: "#22c55e", value: profile.value.learning_goal },
    { key: "learning_pace", label: "学习节奏", icon: ClockCircleOutlined, color: "#2d8c5e", value: profile.value.learning_pace },
    { key: "cognitive_style", label: "认知风格", icon: RiseOutlined, color: "#ec4899", value: profile.value.cognitive_style },
    { key: "weak_points", label: "薄弱点", icon: WarningOutlined, color: "#ef4444", value: profile.value.weak_points },
    { key: "resource_preference", label: "资源偏好", icon: MobileOutlined, color: "#14b8a6", value: profile.value.resource_preference },
  ];
});

const radarOption = computed<EChartsOption>(() => {
  if (!radarData.value || radarData.value.dimensions.length === 0) {
    return {};
  }
  return {
    tooltip: {},
    legend: { data: ["课程要求", "学生掌握"], bottom: 0 },
    radar: {
      indicator: radarData.value.dimensions.map((d) => ({ name: d, max: 100 })),
      shape: "polygon",
      center: ["50%", "55%"],
      radius: "65%",
      axisName: { fontSize: 11, color: "#666" },
    },
    series: [
      {
        type: "radar",
        name: "课程要求",
        data: [{ value: radarData.value.requirement, name: "课程要求" }],
        lineStyle: { color: "#f59e0b", width: 2, type: "dashed" },
        itemStyle: { color: "#f59e0b" },
        symbol: "diamond",
        symbolSize: 5,
        areaStyle: { color: "rgba(245, 158, 11, 0.06)" },
      },
      {
        type: "radar",
        name: "学生掌握",
        data: [{ value: radarData.value.mastery, name: "学生掌握" }],
        areaStyle: { color: "rgba(45, 140, 94, 0.15)" },
        lineStyle: { color: "#2d8c5e", width: 2.5 },
        itemStyle: { color: "#2d8c5e" },
        symbol: "circle",
        symbolSize: 6,
      },
    ],
  };
});

const hasRadarData = computed(() =>
  radarData.value && radarData.value.dimensions.length > 0
);

onMounted(async () => {
  if (!authStore.user) await authStore.fetchUser();
  if (!authStore.user) {
    router.push("/login");
    return;
  }

  // 从 API 加载画像数据（刷新不丢失）
  if (!profileStore.profile) {
    try {
      const profileRes = await client.get<ApiResponse<any>>("/api/profile/me");
      if (profileRes.data.code === 0 && profileRes.data.data) {
        profileStore.setProfile(profileRes.data.data);
      }
    } catch (e) { console.warn("[ProfileCardView] profile fetch error", e); }
  }

  // 并行加载
  const cid = courseStore.activeCourseId;
  const results = await Promise.allSettled([
    getCourseProgress(cid).catch(() => null),
    getCurrentPath(cid).catch(() => null),
    getCourseAssessment(cid).catch(() => null),
    client.get<ApiResponse<any[]>>("/api/profile/versions").catch(() => null),
    client.get<ApiResponse<any>>(`/api/profile/radar?course_id=${cid}`).catch(() => null),
  ]);

  if (results[0].status === "fulfilled" && results[0].value?.data?.code === 0) {
    progress.value = results[0].value.data.data;
  }
  if (results[2].status === "fulfilled" && results[2].value?.data?.code === 0) {
    assessment.value = results[2].value.data.data;
  }
  if (results[3].status === "fulfilled" && results[3].value?.data?.code === 0) {
    versions.value = results[3].value.data.data || [];
  }
  if (results[4].status === "fulfilled" && results[4].value?.data?.code === 0) {
    radarData.value = results[4].value.data.data;
  }
  // 学习统计
  try {
    const ov = await client.get<ApiResponse<any>>(`/api/statistics/overview?course_id=${cid}`);
    if (ov.data.code === 0 && ov.data.data) {
      studyDays.value = ov.data.data.study_days || 0;
    }
  } catch (e) { console.warn("[ProfileCardView] stats fetch error", e); }

  loading.value = false;
});

const versionSourceLabels: Record<string, string> = {
  chat: "首次采集", chat_update: "重新采集", feedback: "评估反馈",
};

function parseChangesJson(raw: string): Record<string, any> {
  try { return JSON.parse(raw); } catch { return {}; }
}

const dimLabelMap: Record<string, string> = {
  major: "专业背景", grade: "年级", knowledge_base: "知识基础",
  learning_goal: "学习目标", learning_pace: "学习节奏",
  cognitive_style: "认知风格", weak_points: "薄弱点",
  resource_preference: "资源偏好",
};
function dimensionLabel(key: string): string {
  return dimLabelMap[key] || key;
}
</script>

<template>
  <div class="card-root">
    <a-spin :spinning="loading">
      <!-- 无画像空状态 -->
      <div v-if="!profile" class="empty-state">
        <IdcardOutlined style="font-size: 64px; color: var(--color-text-muted); margin-bottom: 20px;" />
        <h2>尚未完成画像采集</h2>
        <p>与 AI 导师对话，生成你的专属学习画像</p>
        <a-button type="primary" size="large" @click="router.push('/profile/chat')">
          前往画像采集
        </a-button>
      </div>

      <template v-else>
        <!-- ═══════ 顶部：雷达图 + 个人信息 ═══════ -->
        <div class="top-grid">
          <!-- 雷达图 -->
          <div class="radar-card">
            <h3 class="card-title">知识掌握度</h3>
            <div v-if="hasRadarData" class="radar-chart">
              <v-chart :option="radarOption" autoresize style="width: 100%; height: 320px;" />
            </div>
            <div v-else class="radar-empty">
              <RiseOutlined style="font-size: 48px; color: var(--color-text-muted); margin-bottom: 12px;" />
              <p>暂无掌握度数据</p>
              <span style="font-size: var(--text-xs); color: var(--color-text-muted);">完成节点评估后，这里将展示各方向的掌握情况与课程要求的对比</span>
            </div>
          </div>

          <!-- 个人信息 + 学习概况 -->
          <div class="info-panel">
            <!-- 个人信息 -->
            <div class="info-card">
              <div class="info-avatar">
                <a-avatar :size="56" :style="{ backgroundColor: '#2d8c5e', fontSize: '22px' }">
                  {{ (authStore.user?.nickname || authStore.user?.username || "?")[0].toUpperCase() }}
                </a-avatar>
                <div class="info-name">
                  <h3>{{ authStore.user?.nickname || authStore.user?.username }}</h3>
                  <span class="info-role">{{ profile.major || "未设置专业" }} · {{ profile.grade || "未设置年级" }}</span>
                </div>
              </div>
              <div class="info-details">
                <div class="info-detail-item">
                  <span class="detail-label">画像版本</span>
                  <span class="detail-value">v{{ versions.length || 1 }}</span>
                </div>
                <div class="info-detail-item">
                  <span class="detail-label">画像状态</span>
                  <a-tag color="success" size="small">已完成</a-tag>
                </div>
                <div class="info-detail-item">
                  <span class="detail-label">创建时间</span>
                  <span class="detail-value">{{ profile.created_at ? new Date(profile.created_at).toLocaleDateString() : '—' }}</span>
                </div>
              </div>
            </div>

            <!-- 学习概况 -->
            <div class="stats-row">
              <div class="stat-mini">
                <CalendarOutlined style="color: var(--color-primary-500);" />
                <span class="stat-num">{{ progress?.completed_nodes_count ?? '—' }}</span>
                <span class="stat-lbl">完成节点</span>
              </div>
              <div class="stat-mini">
                <TrophyOutlined style="color: var(--color-warning);" />
                <span class="stat-num">{{ assessment?.overall_score ?? '—' }}</span>
                <span class="stat-lbl">评估均分</span>
              </div>
              <div class="stat-mini">
                <FireOutlined style="color: var(--color-error);" />
                <span class="stat-num">{{ streakDays || '—' }}<span v-if="streakDays" style="font-size:var(--text-xs);color:var(--color-text-muted);">天</span></span>
                <span class="stat-lbl">连续学习</span>
              </div>
              <div class="stat-mini">
                <BookOutlined style="color: var(--color-success);" />
                <span class="stat-num">{{ studyDays || '—' }}<span v-if="studyDays" style="font-size:var(--text-xs);color:var(--color-text-muted);">天</span></span>
                <span class="stat-lbl">学习天数</span>
              </div>
            </div>

            <!-- 操作 -->
            <div class="info-actions">
              <a-button @click="router.push('/profile/chat')">重新采集</a-button>
              <a-button type="primary" @click="router.push('/learning/1')">开始学习</a-button>
            </div>
          </div>
        </div>

        <!-- ═══════ 画像维度卡片 ═══════ -->
        <div class="dimension-section">
          <h3 class="section-title">学习画像维度</h3>
          <div class="dimension-grid">
            <div v-for="dim in dimensionCards" :key="dim.key" class="dim-card">
              <div class="dim-icon" :style="{ background: dim.color + '18', color: dim.color }">
                <component :is="dim.icon" />
              </div>
              <div class="dim-body">
                <span class="dim-label">{{ dim.label }}</span>
                <span class="dim-value" :class="{ empty: !dim.value }">{{ dim.value || '未设置' }}</span>
              </div>
            </div>
          </div>
        </div>

        <!-- ═══════ 版本历史 ═══════ -->
        <div class="version-section" v-if="versions.length > 0">
          <h3 class="section-title">画像版本历史</h3>
          <a-collapse :bordered="false" :expand-icon-position="'end'" accordion>
            <a-collapse-panel v-for="(v, idx) in versions" :key="v.id">
              <template #header>
                <div class="vp-header">
                  <span class="vp-ver">v{{ v.version }}</span>
                  <a-tag :color="idx === 0 ? 'green' : 'default'" size="small">
                    {{ idx === 0 ? '当前版本' : '历史版本' }}
                  </a-tag>
                  <span class="vp-source">{{ versionSourceLabels[v.source] || v.source }}</span>
                  <span class="vp-date">{{ v.created_at ? new Date(v.created_at).toLocaleString() : '' }}</span>
                </div>
              </template>
              <div class="vp-body">
                <div v-if="v.changes_json" class="vp-fields">
                  <div class="vp-field" v-for="(val, key) in parseChangesJson(v.changes_json)" :key="key">
                    <span class="vp-key">{{ dimensionLabel(key) }}</span>
                    <span class="vp-val">{{ val || '—' }}</span>
                  </div>
                </div>
                <div v-else class="vp-empty">暂无数据</div>
              </div>
            </a-collapse-panel>
          </a-collapse>
        </div>
      </template>
    </a-spin>
  </div>
</template>

<style scoped>
.card-root {
  max-width: var(--space-content-max-width);
  margin: 0 auto;
}

/* ═══════ 空状态 ═══════ */
.empty-state {
  text-align: center;
  padding: 80px 24px;
}

.empty-state h2 {
  font-size: var(--text-xl);
  margin: 0 0 8px 0;
}

.empty-state p {
  color: var(--color-text-muted);
  margin: 0 0 24px 0;
}

/* ═══════ 顶部网格 ═══════ */
.top-grid {
  display: grid;
  grid-template-columns: 0.9fr 1.1fr;
  gap: 16px;
  margin-bottom: 24px;
}

.radar-card {
  background: var(--color-bg-card);
  border-radius: var(--radius-md);
  padding: var(--space-card-padding);
  box-shadow: var(--shadow-xs);
}

.card-title {
  font-size: var(--text-base);
  margin: 0 0 16px 0;
}

.radar-chart {
  min-height: 320px;
}

.radar-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-height: 320px;
  color: var(--color-text-muted);
}

/* ═══════ 个人信息面板 ═══════ */
.info-panel {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.info-card {
  background: var(--color-bg-card);
  border-radius: var(--radius-md);
  padding: var(--space-card-padding);
  box-shadow: var(--shadow-xs);
}

.info-avatar {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-bottom: 16px;
}

.info-name h3 {
  font-size: var(--text-lg);
  margin: 0 0 2px 0;
}

.info-role {
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}

.info-details {
  display: flex;
  gap: 24px;
  padding: 12px 0;
  border-top: 1px solid var(--color-border-light);
}

.info-detail-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.detail-label {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

.detail-value {
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--color-text-primary);
}

/* 学习概况 */
.stats-row {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
}

.stat-mini {
  background: var(--color-bg-card);
  border-radius: var(--radius-sm);
  padding: 14px 12px;
  box-shadow: var(--shadow-xs);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}

.stat-num {
  font-size: var(--text-xl);
  font-weight: 700;
  color: var(--color-text-primary);
}

.stat-lbl {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

/* 操作 */
.info-actions {
  display: flex;
  gap: 12px;
  justify-content: flex-end;
}

/* ═══════ 维度卡片 ═══════ */
.section-title {
  font-size: var(--text-lg);
  margin: 0 0 16px 0;
}

.dimension-section {
  margin-bottom: 24px;
}

.dimension-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
}

.dim-card {
  background: var(--color-bg-card);
  border-radius: var(--radius-md);
  padding: 16px;
  box-shadow: var(--shadow-xs);
  display: flex;
  align-items: flex-start;
  gap: 12px;
  transition: all var(--transition-fast);
}

.dim-card:hover {
  box-shadow: var(--shadow-md);
  transform: translateY(-1px);
}

.dim-icon {
  width: 40px;
  height: 40px;
  border-radius: var(--radius-sm);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 18px;
  flex-shrink: 0;
}

.dim-body {
  flex: 1;
  min-width: 0;
}

.dim-label {
  display: block;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  margin-bottom: 2px;
}

.dim-value {
  display: block;
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--color-text-primary);
  word-break: break-word;
}

/* ═══════ 版本历史（折叠面板） ═══════ */
.version-section {
  background: var(--color-bg-card);
  border-radius: var(--radius-md);
  padding: var(--space-card-padding);
  box-shadow: var(--shadow-xs);
}

.version-section :deep(.ant-collapse) {
  background: transparent;
  border: none;
}

.version-section :deep(.ant-collapse-item) {
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  margin-bottom: 8px;
  overflow: hidden;
}

.version-section :deep(.ant-collapse-header) {
  padding: 12px 16px !important;
  font-size: var(--text-sm);
}

.vp-header {
  display: flex; align-items: center; gap: 10px;
}

.vp-ver {
  font-weight: 700; font-size: var(--text-md); color: var(--color-text-primary);
  font-variant-numeric: tabular-nums;
}

.vp-source { font-size: var(--text-xs); color: var(--color-text-muted); }
.vp-date { font-size: var(--text-xs); color: var(--color-text-muted); margin-left: auto; }

.vp-body { padding: 4px 16px 16px; }

.vp-fields {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px 24px;
}

.vp-field {
  display: flex; gap: 8px;
  padding: 6px 0; border-bottom: 1px solid var(--color-border-light);
}

.vp-key {
  font-size: var(--text-xs); color: var(--color-text-muted);
  min-width: 64px; flex-shrink: 0;
}

.vp-val {
  font-size: var(--text-sm); color: var(--color-text-primary);
  word-break: break-word;
}

.vp-empty { font-size: var(--text-sm); color: var(--color-text-muted); padding: 8px 0; }

@media (max-width: 800px) {
  .top-grid {
    grid-template-columns: 1fr;
  }
  .dimension-grid {
    grid-template-columns: repeat(2, 1fr);
  }
  .stats-row {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
