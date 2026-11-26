<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import dayjs from "dayjs";
import {
  BookOutlined,
  CheckCircleOutlined,
  ClockCircleOutlined,
  ExclamationCircleOutlined,
  FileSearchOutlined,
  ReloadOutlined,
  TrophyOutlined,
} from "@ant-design/icons-vue";
import { message } from "ant-design-vue";
import { getAssessmentHistory, type AssessmentHistoryItem, type AssessmentHistoryResult, type AssessmentHistorySummary } from "@/api/assessment";
import { getCurrentPath, type LearningPath } from "@/api/path";
import { buildAssessmentHistoryNodeLocation, filterAssessmentHistoryItems, summarizeAssessmentStatus, type AssessmentHistoryStatusFilter } from "@/lib/assessmentHistory";
import { useCourseStore } from "@/stores/course";

const router = useRouter();
const courseStore = useCourseStore();

const loading = ref(false);
const activeCourseId = ref<number | null>(null);
const history = ref<AssessmentHistoryResult | null>(null);
const currentPath = ref<LearningPath | null>(null);
const selectedId = ref<string>("");
const keyword = ref("");
const statusFilter = ref<AssessmentHistoryStatusFilter>("all");

const emptySummary: AssessmentHistorySummary = {
  total_count: 0,
  average_score: null,
  passed_count: 0,
  reinforcement_count: 0,
  latest_score: null,
  latest_assessed_at: null,
  weakest_points: [],
};

const summary = computed(() => history.value?.summary ?? emptySummary);
const items = computed(() => history.value?.items ?? []);
const summaryLine = computed(() => summarizeAssessmentStatus(summary.value));
const filteredItems = computed(() => filterAssessmentHistoryItems(items.value, {
  status: statusFilter.value,
  keyword: keyword.value,
}));
const selectedItem = computed(() => filteredItems.value.find((item) => item.id === selectedId.value) ?? filteredItems.value[0] ?? null);
const dimensionEntries = computed(() => Object.entries(selectedItem.value?.dimension_scores ?? {}));

const statusOptions = [
  { label: "全部", value: "all" },
  { label: "已通过", value: "passed" },
  { label: "需补强", value: "reinforcement" },
  { label: "综合评估", value: "course" },
];

const metricCards = computed(() => [
  { label: "评估次数", value: summary.value.total_count || "-", sub: summaryLine.value, tone: "ink" },
  { label: "平均得分", value: summary.value.average_score ?? "-", sub: "所有记录", tone: "green" },
  { label: "通过记录", value: summary.value.passed_count, sub: "节点与综合评估", tone: "blue" },
  { label: "补强记录", value: summary.value.reinforcement_count, sub: "需要重点跟进", tone: "amber" },
]);

watch(filteredItems, (next) => {
  if (!next.length) {
    selectedId.value = "";
    return;
  }
  if (!next.some((item) => item.id === selectedId.value)) {
    selectedId.value = next[0].id;
  }
});

function scoreClass(score: number | null | undefined) {
  if (score === null || score === undefined) return "muted";
  if (score >= 85) return "high";
  if (score >= 70) return "medium";
  return "low";
}

function formatDate(value: string | null) {
  if (!value) return "未记录时间";
  return dayjs(value).format("YYYY-MM-DD HH:mm");
}

function dimensionLabel(key: string) {
  const labels: Record<string, string> = {
    concept: "概念理解",
    concept_understanding: "概念理解",
    detail: "细节掌握",
    detail_mastery: "细节掌握",
    application: "应用能力",
    application_ability: "应用能力",
    overall_mastery: "综合掌握",
  };
  return labels[key] || key.replace(/_/g, " ");
}

function itemIcon(item: AssessmentHistoryItem) {
  if (item.kind === "course") return TrophyOutlined;
  if (item.passed) return CheckCircleOutlined;
  return ExclamationCircleOutlined;
}

function itemTone(item: AssessmentHistoryItem) {
  if (item.kind === "course") return "course";
  return item.passed ? "passed" : "reinforcement";
}

async function loadHistory() {
  loading.value = true;
  try {
    const courseId = await courseStore.ensureActiveCourseId();
    activeCourseId.value = courseId;
    if (!courseId) {
      history.value = null;
      return;
    }
    const [historyResponse, pathResponse] = await Promise.all([
      getAssessmentHistory(courseId),
      getCurrentPath(courseId),
    ]);
    currentPath.value = pathResponse.data.code === 0 ? pathResponse.data.data : null;
    if (historyResponse.data.code === 0) {
      history.value = historyResponse.data.data;
      selectedId.value = historyResponse.data.data.items[0]?.id || "";
    } else {
      message.error(historyResponse.data.message || "评估记录加载失败");
    }
  } catch (error) {
    message.error("评估记录加载失败");
  } finally {
    loading.value = false;
  }
}

function openNode(item: AssessmentHistoryItem) {
  if (!activeCourseId.value || !item.node_id) return;
  const currentNode = currentPath.value?.nodes.find((node) => node.id === item.node_id) || null;
  const location = buildAssessmentHistoryNodeLocation(activeCourseId.value, item, currentNode);
  if (location) router.push(location);
}

onMounted(loadHistory);

function goToCourses() {
  router.push("/courses");
}
</script>

<template>
  <div class="assessment-history-page">
    <section class="history-hero">
      <div>
        <span class="eyebrow"><FileSearchOutlined /> 学习评估</span>
        <h1>评估记录</h1>
        <p>{{ summaryLine }}</p>
      </div>
      <a-button type="primary" :loading="loading" @click="loadHistory">
        <template #icon><ReloadOutlined /></template>
        刷新
      </a-button>
    </section>

    <section v-if="!loading && courseStore.coursesError" class="empty-course">
      <BookOutlined class="empty-course__icon" />
      <h2>课程列表加载失败</h2>
      <p>请检查网络连接后重试。</p>
      <a-button
        type="primary"
        size="large"
        :loading="loading"
        @click="loadHistory"
      >
        重新加载
      </a-button>
    </section>

    <section v-else-if="!loading && courseStore.coursesLoaded && !activeCourseId" class="empty-course">
      <BookOutlined class="empty-course__icon" />
      <h2>还没有选择课程</h2>
      <p>选择课程后查看评估记录。</p>
      <a-button type="primary" size="large" @click="goToCourses">去课程中心</a-button>
    </section>

    <template v-else>
    <section class="metric-strip">
      <div v-for="metric in metricCards" :key="metric.label" class="metric-cell" :class="`tone-${metric.tone}`">
        <span>{{ metric.label }}</span>
        <strong>{{ metric.value }}</strong>
        <small>{{ metric.sub }}</small>
      </div>
    </section>

    <section class="assessment-workspace">
      <div class="history-list-panel">
        <div class="panel-toolbar">
          <a-segmented v-model:value="statusFilter" :options="statusOptions" />
          <a-input-search v-model:value="keyword" allow-clear placeholder="搜索知识点、薄弱点" />
        </div>

        <a-spin :spinning="loading">
          <div v-if="filteredItems.length" class="history-list">
            <button
              v-for="item in filteredItems"
              :key="item.id"
              type="button"
              class="history-row"
              :class="[{ active: selectedItem?.id === item.id }, itemTone(item)]"
              @click="selectedId = item.id"
            >
              <span class="row-icon"><component :is="itemIcon(item)" /></span>
              <span class="row-main">
                <span class="row-title">{{ item.title }}</span>
                <span class="row-meta"><ClockCircleOutlined /> {{ formatDate(item.assessed_at) }} · {{ item.attempt_label }}</span>
                <span v-if="item.weak_points.length" class="row-tags">
                  <a-tag v-for="point in item.weak_points.slice(0, 3)" :key="point" color="orange">{{ point }}</a-tag>
                </span>
              </span>
              <span class="row-score" :class="scoreClass(item.score)">{{ item.score }}</span>
            </button>
          </div>
          <a-empty v-else description="暂无匹配的评估记录" />
        </a-spin>
      </div>

      <aside class="detail-panel">
        <template v-if="selectedItem">
          <div class="detail-head">
            <div>
              <span class="detail-type">{{ selectedItem.status_label }}</span>
              <h2>{{ selectedItem.title }}</h2>
              <p>{{ formatDate(selectedItem.assessed_at) }} · {{ selectedItem.attempt_label }}</p>
            </div>
            <div class="detail-score" :class="scoreClass(selectedItem.score)">{{ selectedItem.score }}</div>
          </div>

          <div v-if="dimensionEntries.length" class="dimension-block">
            <div v-for="[key, value] in dimensionEntries" :key="key" class="dimension-line">
              <span>{{ dimensionLabel(key) }}</span>
              <a-progress :percent="Number(value)" size="small" :show-info="false" />
              <strong>{{ value }}</strong>
            </div>
          </div>

          <div v-if="selectedItem.weak_points.length" class="detail-section">
            <h3>薄弱环节</h3>
            <div class="tag-cloud">
              <a-tag v-for="point in selectedItem.weak_points" :key="point" color="orange">{{ point }}</a-tag>
            </div>
          </div>

          <div v-if="selectedItem.strength_areas.length" class="detail-section">
            <h3>优势表现</h3>
            <div class="tag-cloud">
              <a-tag v-for="point in selectedItem.strength_areas" :key="point" color="green">{{ point }}</a-tag>
            </div>
          </div>

          <div class="detail-section recommendation">
            <h3>后续建议</h3>
            <p>{{ selectedItem.recommendation || "暂无建议" }}</p>
          </div>

          <a-button v-if="selectedItem.node_id" block @click="openNode(selectedItem)">查看学习节点</a-button>
        </template>
        <a-empty v-else description="选择一条评估记录" />
      </aside>
    </section>
    </template>
  </div>
</template>

<style scoped>
.assessment-history-page {
  min-height: 100%;
  padding: 24px;
  background: #f5f7f4;
  color: #1f2a24;
}

.empty-course {
  display: flex;
  min-height: 340px;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 40px;
  text-align: center;
  background: #fff;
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

.history-hero {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 18px;
  padding: 24px 0 18px;
}

.eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: #3d7a58;
  font-size: 13px;
  font-weight: 700;
}

.history-hero h1 {
  margin: 8px 0 4px;
  font-size: 30px;
  line-height: 1.15;
  letter-spacing: 0;
}

.history-hero p,
.detail-head p {
  margin: 0;
  color: #6a746e;
}

.metric-strip {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.metric-cell {
  min-height: 112px;
  padding: 16px;
  border: 1px solid #dfe6dd;
  border-radius: 8px;
  background: #ffffff;
}

.metric-cell span,
.metric-cell small {
  display: block;
  color: #66736c;
}

.metric-cell strong {
  display: block;
  margin: 8px 0 4px;
  font-size: 28px;
  line-height: 1;
}

.tone-green strong { color: #238457; }
.tone-blue strong { color: #2f6f9f; }
.tone-amber strong { color: #af6a1f; }
.tone-ink strong { color: #24302a; }

.assessment-workspace {
  display: grid;
  grid-template-columns: minmax(420px, 1.15fr) minmax(360px, 0.85fr);
  gap: 16px;
  align-items: start;
}

.history-list-panel,
.detail-panel {
  min-height: 560px;
  border: 1px solid #dfe6dd;
  border-radius: 8px;
  background: #ffffff;
}

.panel-toolbar {
  display: grid;
  grid-template-columns: 1fr 240px;
  gap: 12px;
  padding: 14px;
  border-bottom: 1px solid #edf1ea;
}

.history-list {
  display: grid;
  gap: 10px;
  padding: 14px;
}

.history-row {
  display: grid;
  grid-template-columns: 40px minmax(0, 1fr) 56px;
  gap: 12px;
  width: 100%;
  padding: 14px;
  border: 1px solid #e4ebe2;
  border-radius: 8px;
  background: #fbfcfa;
  text-align: left;
  cursor: pointer;
  transition: border-color .18s ease, background .18s ease, transform .18s ease;
}

.history-row:hover,
.history-row.active {
  border-color: #8fbd9f;
  background: #f1f8f3;
}

.history-row.active {
  transform: translateY(-1px);
}

.row-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  border-radius: 8px;
  background: #edf5ef;
  color: #2b7a52;
  font-size: 18px;
}

.history-row.reinforcement .row-icon {
  background: #fff3df;
  color: #b86616;
}

.history-row.course .row-icon {
  background: #eef3ff;
  color: #3865a8;
}

.row-main,
.row-title,
.row-meta,
.row-tags {
  min-width: 0;
}

.row-main {
  display: grid;
  gap: 6px;
}

.row-title {
  overflow: hidden;
  color: #223128;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.row-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  color: #6f7b73;
  font-size: 12px;
}

.row-score,
.detail-score {
  align-self: center;
  justify-self: end;
  font-weight: 800;
}

.row-score {
  font-size: 24px;
}

.high { color: #238457; }
.medium { color: #af6a1f; }
.low { color: #bd4b37; }
.muted { color: #8b948f; }

.detail-panel {
  padding: 18px;
  position: sticky;
  top: 16px;
}

.detail-head {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 88px;
  gap: 14px;
  padding-bottom: 16px;
  border-bottom: 1px solid #edf1ea;
}

.detail-type {
  color: #3d7a58;
  font-size: 13px;
  font-weight: 700;
}

.detail-head h2 {
  margin: 6px 0;
  font-size: 22px;
  letter-spacing: 0;
}

.detail-score {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 82px;
  height: 82px;
  border: 1px solid #dfe6dd;
  border-radius: 8px;
  background: #f8faf7;
  font-size: 30px;
}

.dimension-block {
  display: grid;
  gap: 12px;
  padding: 18px 0;
}

.dimension-line {
  display: grid;
  grid-template-columns: 92px minmax(0, 1fr) 40px;
  gap: 10px;
  align-items: center;
  color: #536058;
}

.dimension-line strong {
  text-align: right;
}

.detail-section {
  padding: 14px 0;
  border-top: 1px solid #edf1ea;
}

.detail-section h3 {
  margin: 0 0 10px;
  font-size: 15px;
  letter-spacing: 0;
}

.tag-cloud {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.recommendation p {
  margin: 0;
  color: #4d5952;
  line-height: 1.7;
}

@media (max-width: 1120px) {
  .metric-strip,
  .assessment-workspace {
    grid-template-columns: 1fr 1fr;
  }

  .assessment-workspace {
    grid-template-columns: 1fr;
  }

  .detail-panel {
    position: static;
  }
}

@media (max-width: 720px) {
  .assessment-history-page {
    padding: 16px;
  }

  .history-hero {
    align-items: stretch;
    flex-direction: column;
  }

  .metric-strip,
  .panel-toolbar {
    grid-template-columns: 1fr;
  }

  .history-row,
  .detail-head,
  .dimension-line {
    grid-template-columns: 1fr;
  }

  .row-score,
  .detail-score {
    justify-self: start;
  }
}
</style>
