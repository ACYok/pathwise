<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import {
  BookOutlined,
  BuildOutlined,
  DeleteOutlined,
  FullscreenOutlined,
  InfoCircleOutlined,
  MinusOutlined,
  PlusOutlined,
  ReloadOutlined,
} from "@ant-design/icons-vue";
import { message } from "ant-design-vue";
import { useCourseStore } from "@/stores/course";
import {
  buildGraph,
  deleteGraph,
  getBuildStatus,
  getGraphData,
  getNodeDetail,
  type GraphData,
  type NodeDetail,
  type NodeRelation,
} from "@/api/knowledgeGraph";
import { layoutChapterGrouped, type ChapterGroupedLayout } from "@/lib/graphLayout";
import { summarizeGraphRelations } from "@/lib/graphStats";
import KnowledgeGraphChart from "./KnowledgeGraphChart.vue";

const router = useRouter();
const courseStore = useCourseStore();
const courses = computed(() => courseStore.courses);
const selectedCourseId = ref(courseStore.activeCourseId);
const hasCourses = computed(() => courseStore.courses.length > 0);

function goToCourses() {
  router.push("/courses");
}
const graphData = ref<GraphData>({ nodes: [], edges: [] });
const selectedNode = ref<NodeDetail | null>(null);
const loading = ref(false);
const building = ref(false);
const error = ref<string | null>(null);
const searchKeyword = ref("");
const categoryFilter = ref<string | null>(null);
const chapterFilter = ref<string | null>(null);
const relationFilter = ref<"prerequisite_of" | "all" | "contains" | "related_to" | "applies_to">("prerequisite_of");
const viewMode = ref<"category" | "chapter">("category");
const masteryMode = ref(false);

const chartRef = ref<InstanceType<typeof KnowledgeGraphChart> | null>(null);
const chartZoomPercent = ref(300);

const categoryColors: Record<string, string> = {
  concept: "#3498db",
  technique: "#2d8c5e",
  algorithm: "#f0ad4e",
  theory: "#8b5cf6",
  tool: "#0891b2",
};

const categoryLabels: Record<string, string> = {
  concept: "概念",
  technique: "技术",
  algorithm: "算法",
  theory: "理论",
  tool: "工具",
};

const masteryLabels: Record<string, string> = {
  not_started: "未学习",
  weak: "薄弱",
  learning: "学习中",
  mastered: "已掌握",
};

const relationLabels: Record<string, string> = {
  prerequisite_of: "前置",
  contains: "包含",
  related_to: "相关",
  applies_to: "应用",
};

const chapterPalette = [
  "#2d8c5e",
  "#3498db",
  "#f0ad4e",
  "#e74c3c",
  "#0891b2",
  "#8b5cf6",
  "#db2777",
  "#666666",
];

const chapterList = computed(() => {
  const map = new Map<string, number>();
  for (const node of graphData.value.nodes) {
    const chapter = node.chapter_name || "未分类";
    map.set(chapter, (map.get(chapter) || 0) + 1);
  }
  return Array.from(map.entries()).map(([name, count], index) => ({
    name,
    count,
    color: chapterPalette[index % chapterPalette.length],
  }));
});

const filteredData = computed(() => {
  let nodes = graphData.value.nodes;
  if (searchKeyword.value) {
    const keyword = searchKeyword.value.toLowerCase();
    nodes = nodes.filter((node) =>
      node.name.toLowerCase().includes(keyword) ||
      (node.description || "").toLowerCase().includes(keyword)
    );
  }
  if (!masteryMode.value && viewMode.value === "category" && categoryFilter.value) {
    nodes = nodes.filter((node) => node.category === categoryFilter.value);
  }
  if (!masteryMode.value && viewMode.value === "chapter" && chapterFilter.value) {
    nodes = nodes.filter((node) => (node.chapter_name || "未分类") === chapterFilter.value);
  }
  const nodeIds = new Set(nodes.map((node) => node.id));
  let edges = graphData.value.edges.filter((edge) => nodeIds.has(edge.source) && nodeIds.has(edge.target));
  if (relationFilter.value !== "all") {
    edges = edges.filter((edge) => edge.relation === relationFilter.value);
  }
  return { nodes, edges };
});

const relationSummary = computed(() => summarizeGraphRelations(graphData.value.edges));
const filteredRelationSummary = computed(() => summarizeGraphRelations(filteredData.value.edges));

const chapterGroupedLayout = computed<ChapterGroupedLayout>(() => {
  const { nodes, edges } = filteredData.value;
  return layoutChapterGrouped(nodes, edges);
});

const showEmpty = computed(() =>
  error.value === "empty" || (!loading.value && !building.value && graphData.value.nodes.length === 0)
);

async function fetchCourses() {
  await courseStore.fetchCourses();
  if (!courseStore.courses.some((course) => course.id === selectedCourseId.value)) {
    selectedCourseId.value = courseStore.courses[0]?.id ?? 0;
  }
}

async function fetchGraph() {
  if (!selectedCourseId.value) {
    graphData.value = { nodes: [], edges: [] };
    selectedNode.value = null;
    error.value = null;
    loading.value = false;
    return;
  }
  loading.value = true;
  error.value = null;
  selectedNode.value = null;
  try {
    const res = await getGraphData(selectedCourseId.value, masteryMode.value);
    if (res.data.code === 0 && res.data.data) {
      graphData.value = res.data.data;
      selectedNode.value = null;
      if (!res.data.data.nodes.length) error.value = "empty";
    }
  } catch (err: any) {
    error.value = err?.response?.status === 500 ? "connect" : "load_error";
  } finally {
    loading.value = false;
  }
}

async function handleBuild() {
  if (!selectedCourseId.value) return;
  building.value = true;
  error.value = null;
  try {
    const res = await buildGraph(selectedCourseId.value);
    if (res.data.code !== 0) {
      message.error(res.data.message || "构建失败");
      return;
    }
    message.success("知识图谱构建已启动");
    for (let attempts = 0; attempts < 12; attempts++) {
      await new Promise((resolve) => setTimeout(resolve, 5000));
      const statusRes = await getBuildStatus(selectedCourseId.value);
      const status = statusRes.data.data;
      if (!status || status.status === "building") continue;
      if (status.status === "completed") {
        message.success(`构建完成：${status.node_count || 0} 个知识点，${status.edge_count || 0} 条关系，${status.prerequisite_edge_count || 0} 条前置关系`);
        await fetchGraph();
        return;
      }
      message.warning(status.message || `构建状态：${status.status}`);
      return;
    }
    message.info("构建仍在进行，请稍后刷新");
  } catch {
    message.error("构建请求失败");
  } finally {
    building.value = false;
  }
}

async function handleDelete() {
  if (!selectedCourseId.value) return;
  try {
    await deleteGraph(selectedCourseId.value);
    graphData.value = { nodes: [], edges: [] };
    selectedNode.value = null;
    error.value = "empty";
    message.success("图谱已清除");
  } catch {
    message.error("删除失败");
  }
}

async function handleNodeClick(nodeId: string) {
  try {
    const res = await getNodeDetail(nodeId);
    if (res.data.code === 0 && res.data.data) selectedNode.value = res.data.data;
  } catch {
    message.warning("节点详情加载失败");
  }
}

function relationTitle(title: string, items?: NodeRelation[]) {
  return `${title} ${items?.length || 0}`;
}

function handleZoomChange(percent: number) {
  chartZoomPercent.value = percent;
}

function zoomOut() {
  if (chartRef.value) {
    chartRef.value.zoomPercent = Math.max(30, chartRef.value.zoomPercent - 10);
    chartZoomPercent.value = chartRef.value.zoomPercent;
  }
}

function zoomIn() {
  if (chartRef.value) {
    chartRef.value.zoomPercent = Math.min(800, chartRef.value.zoomPercent + 10);
    chartZoomPercent.value = chartRef.value.zoomPercent;
  }
}

function resetZoom() {
  chartRef.value?.resetView();
  chartZoomPercent.value = 300;
}

function requestGraphFullscreen() {
  document.querySelector(".kg-graph-stage")?.requestFullscreen?.();
}

watch([selectedCourseId, masteryMode], () => fetchGraph(), { immediate: true });

onMounted(async () => {
  selectedNode.value = null;
  await fetchCourses();
});
</script>

<template>
  <div class="kg-page">
    <!-- Page Header -->
    <div class="kg-header">
      <div class="kg-header-left">
        <div class="kg-header-dot" />
        <h2 class="kg-header-title">课程知识图谱</h2>
      </div>
      <div class="kg-header-actions">
        <a-select v-model:value="selectedCourseId" class="kg-course-select">
          <a-select-option v-for="course in courses" :key="course.id" :value="course.id">
            <BookOutlined style="margin-right: 6px" />{{ course.name }}
          </a-select-option>
        </a-select>
      </div>
    </div>

    <!-- Toolbar -->
    <div class="kg-toolbar">
      <div class="kg-toolbar-group">
        <a-button type="primary" :loading="building" :disabled="!selectedCourseId" @click="handleBuild">
          <BuildOutlined /> 构建图谱
        </a-button>
        <a-button :loading="loading" :disabled="!selectedCourseId" @click="fetchGraph">
          <ReloadOutlined /> 刷新
        </a-button>
        <a-popconfirm title="确定清除当前课程的知识图谱吗？" @confirm="handleDelete">
          <a-button danger :disabled="!selectedCourseId"><DeleteOutlined /> 清除</a-button>
        </a-popconfirm>
      </div>

      <div class="kg-toolbar-divider" />

      <div class="kg-toolbar-group">
        <a-radio-group v-model:value="masteryMode" button-style="solid" size="small">
          <a-radio-button :value="false">结构</a-radio-button>
          <a-radio-button :value="true">掌握度</a-radio-button>
        </a-radio-group>
        <a-radio-group v-if="!masteryMode" v-model:value="viewMode" button-style="solid" size="small">
          <a-radio-button value="category">类别</a-radio-button>
          <a-radio-button value="chapter">章节</a-radio-button>
        </a-radio-group>
      </div>

      <div class="kg-toolbar-spacer" />

      <div class="kg-toolbar-group">
        <a-select v-if="!masteryMode && viewMode === 'category'" v-model:value="categoryFilter" allow-clear placeholder="类别筛选" class="kg-filter-select">
          <a-select-option v-for="(label, key) in categoryLabels" :key="key" :value="key">{{ label }}</a-select-option>
        </a-select>
        <a-select v-if="!masteryMode && viewMode === 'chapter'" v-model:value="chapterFilter" allow-clear placeholder="章节筛选" class="kg-filter-select">
          <a-select-option v-for="chapter in chapterList" :key="chapter.name" :value="chapter.name">{{ chapter.name }} ({{ chapter.count }})</a-select-option>
        </a-select>
        <a-select v-model:value="relationFilter" class="kg-filter-select">
          <a-select-option value="prerequisite_of">前置关系</a-select-option>
          <a-select-option value="all">全部关系</a-select-option>
          <a-select-option value="contains">包含</a-select-option>
          <a-select-option value="related_to">相关</a-select-option>
          <a-select-option value="applies_to">应用</a-select-option>
        </a-select>
        <a-input-search v-model:value="searchKeyword" placeholder="搜索知识点..." class="kg-search" allow-clear />
      </div>
    </div>

    <!-- Main Content -->
    <div class="kg-main">
      <div class="kg-graph-stage">
        <a-empty v-if="courseStore.coursesError" description="课程列表加载失败" class="kg-center">
          <a-button
            type="primary"
            :loading="courseStore.loading"
            @click="courseStore.fetchCourses()"
          >
            重新加载
          </a-button>
        </a-empty>
        <a-empty
          v-else-if="courseStore.coursesLoaded && !hasCourses"
          description="还没有选择课程"
          class="kg-center"
        >
          <a-button type="primary" @click="goToCourses">去课程中心</a-button>
        </a-empty>
        <a-empty v-else-if="showEmpty" description="尚未构建知识图谱" class="kg-center" />
        <a-result v-else-if="error === 'connect'" status="warning" title="无法连接 Neo4j" sub-title="请确认后端图数据库可用" />
        <a-spin v-else-if="loading || building" size="large" class="kg-center" />
        <KnowledgeGraphChart
          v-else
          ref="chartRef"
          class="kg-chart"
          :chapters="chapterGroupedLayout.chapters"
          :nodes="filteredData.nodes"
          :edges="filteredData.edges"
          :positions="chapterGroupedLayout.positions"
          :mastery-mode="masteryMode"
          :selected-node-id="selectedNode?.id ?? null"
          @node-click="handleNodeClick"
          @zoom-change="handleZoomChange"
        />
      </div>

      <!-- Detail Panel -->
      <aside class="kg-detail">
        <div class="kg-detail-header">
          <h3>知识点详情</h3>
        </div>

        <div v-if="!selectedNode" class="kg-empty-detail">
          <div class="kg-empty-icon">
            <svg width="48" height="48" viewBox="0 0 48 48" fill="none">
              <circle cx="24" cy="24" r="20" stroke="#e8e8e8" stroke-width="2" stroke-dasharray="4 3" />
              <circle cx="24" cy="24" r="6" fill="#f0f0f0" />
              <circle cx="14" cy="16" r="3" fill="#e8e8e8" />
              <circle cx="34" cy="16" r="3" fill="#e8e8e8" />
              <circle cx="24" cy="36" r="3" fill="#e8e8e8" />
              <line x1="24" y1="24" x2="14" y2="16" stroke="#e8e8e8" stroke-width="1.5" />
              <line x1="24" y1="24" x2="34" y2="16" stroke="#e8e8e8" stroke-width="1.5" />
              <line x1="24" y1="24" x2="24" y2="36" stroke="#e8e8e8" stroke-width="1.5" />
            </svg>
          </div>
          <p class="kg-empty-hint">点击图中的节点查看详情</p>
        </div>

        <template v-else>
          <div class="kg-detail-body">
            <h4 class="kg-detail-name">{{ selectedNode.name }}</h4>

            <div class="kg-detail-meta">
              <div class="kg-meta-row">
                <span class="kg-meta-label">类别</span>
                <a-tag :color="categoryColors[selectedNode.category]" class="kg-meta-tag">
                  {{ categoryLabels[selectedNode.category] || selectedNode.category }}
                </a-tag>
              </div>
              <div class="kg-meta-row">
                <span class="kg-meta-label">章节</span>
                <span class="kg-meta-value">{{ selectedNode.chapter_name || "未分类" }}</span>
              </div>
              <div v-if="selectedNode.description" class="kg-meta-row kg-meta-desc">
                <span class="kg-meta-label">描述</span>
                <span class="kg-meta-value">{{ selectedNode.description }}</span>
              </div>
            </div>

            <div class="kg-detail-relations">
              <a-collapse ghost :bordered="false">
                <a-collapse-panel key="pre" :header="relationTitle('前置知识', selectedNode.prerequisites)">
                  <div v-for="item in selectedNode.prerequisites || []" :key="item.id" class="kg-relation-row">
                    <span class="kg-relation-name">{{ item.name }}</span>
                    <a-tag color="blue" size="small">前置</a-tag>
                  </div>
                  <div v-if="!selectedNode.prerequisites?.length" class="kg-relation-empty">暂无前置知识</div>
                </a-collapse-panel>
                <a-collapse-panel key="next" :header="relationTitle('后继知识', selectedNode.successors)">
                  <div v-for="item in selectedNode.successors || []" :key="item.id" class="kg-relation-row">
                    <span class="kg-relation-name">{{ item.name }}</span>
                    <a-tag color="green" size="small">后继</a-tag>
                  </div>
                  <div v-if="!selectedNode.successors?.length" class="kg-relation-empty">暂无后继知识</div>
                </a-collapse-panel>
                <a-collapse-panel key="rel" :header="relationTitle('相关知识', selectedNode.related)">
                  <div v-for="item in selectedNode.related || []" :key="item.id + item.relation" class="kg-relation-row">
                    <span class="kg-relation-name">{{ item.name }}</span>
                    <a-tag size="small">{{ relationLabels[item.relation] || item.relation }}</a-tag>
                  </div>
                  <div v-if="!selectedNode.related?.length" class="kg-relation-empty">暂无其他关系</div>
                </a-collapse-panel>
              </a-collapse>
            </div>
          </div>
        </template>
      </aside>
    </div>

    <!-- Footer Status Bar -->
    <div class="kg-footer">
      <div class="kg-status">
        <InfoCircleOutlined class="kg-status-icon" />
        <span class="kg-status-text">
          {{ graphData.nodes.length }} 个知识点 · {{ relationSummary.total }} 条关系 · {{ relationSummary.prerequisite }} 条前置
          <template v-if="searchKeyword || categoryFilter || chapterFilter || relationFilter !== 'all'">
            <span class="kg-status-filter">（当前显示 {{ filteredData.nodes.length }} 节点 / {{ filteredRelationSummary.total }} 关系）</span>
          </template>
        </span>
      </div>
      <div class="kg-zoom-controls">
        <button class="kg-zoom-btn" type="button" @click="zoomOut"><MinusOutlined /></button>
        <button class="kg-zoom-value" type="button" @click="resetZoom">{{ chartZoomPercent }}%</button>
        <button class="kg-zoom-btn" type="button" @click="zoomIn"><PlusOutlined /></button>
        <div class="kg-zoom-divider" />
        <button class="kg-zoom-btn" type="button" @click="requestGraphFullscreen"><FullscreenOutlined /></button>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* ============================================================
   Page Container
   ============================================================ */
.kg-page {
  padding: var(--space-page-padding, 24px);
  max-width: 100%;
}

/* ============================================================
   Header
   ============================================================ */
.kg-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 20px;
}

.kg-header-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.kg-header-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: var(--color-primary-500, #2d8c5e);
  box-shadow: 0 0 0 3px var(--color-primary-50, #e8f5ee);
}

.kg-header-title {
  margin: 0;
  font-size: var(--text-2xl, 22px);
  font-weight: 700;
  color: var(--color-text-primary, #1a1a1a);
  letter-spacing: -0.02em;
}

.kg-course-select {
  width: 240px;
}

/* ============================================================
   Toolbar
   ============================================================ */
.kg-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 16px;
  margin-bottom: 16px;
  background: var(--color-bg-card, #ffffff);
  border: 1px solid var(--color-border-light, #f0f0f0);
  border-radius: var(--radius-lg, 12px);
  box-shadow: var(--shadow-xs, 0 1px 2px rgba(0,0,0,0.03));
  overflow-x: auto;
  white-space: nowrap;
}

.kg-toolbar :deep(.ant-btn),
.kg-toolbar :deep(.ant-select-selector),
.kg-toolbar :deep(.ant-input-affix-wrapper) {
  height: 36px;
  border-radius: var(--radius-md, 8px);
}

.kg-toolbar :deep(.ant-radio-button-wrapper) {
  height: 32px;
  line-height: 30px;
  font-size: var(--text-sm, 13px);
}

.kg-toolbar :deep(.ant-radio-group),
.kg-toolbar :deep(.ant-btn),
.kg-toolbar :deep(.ant-select),
.kg-toolbar :deep(.ant-input-search) {
  flex: 0 0 auto;
}

.kg-toolbar-group {
  display: flex;
  align-items: center;
  gap: 8px;
}

.kg-toolbar-divider {
  width: 1px;
  height: 24px;
  background: var(--color-border-light, #f0f0f0);
  flex-shrink: 0;
}

.kg-toolbar-spacer {
  flex: 1 1 auto;
  min-width: 8px;
}

.kg-filter-select {
  width: 130px;
}

.kg-search {
  width: 200px;
}

/* ============================================================
   Main Content Area
   ============================================================ */
.kg-main {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 320px;
  gap: 16px;
  min-height: 0;
}

/* ============================================================
   Graph Canvas
   ============================================================ */
.kg-graph-stage {
  position: relative;
  min-width: 0;
  height: clamp(620px, calc(100vh - 280px), 840px);
  min-height: 620px;
  overflow: hidden;
  border: 1px solid var(--color-border-light, #f0f0f0);
  border-radius: var(--radius-lg, 12px);
  background: #fafbfc;
  box-shadow: var(--shadow-sm, 0 1px 4px rgba(0,0,0,0.06));
}

.kg-chart,
.kg-center {
  width: 100%;
  height: 100%;
}

.kg-center {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
}

/* ============================================================
   Detail Panel
   ============================================================ */
.kg-detail {
  min-height: 540px;
  max-height: clamp(540px, calc(100vh - 320px), 720px);
  overflow-y: auto;
  background: var(--color-bg-card, #ffffff);
  border: 1px solid var(--color-border-light, #f0f0f0);
  border-radius: var(--radius-lg, 12px);
  box-shadow: var(--shadow-sm, 0 1px 4px rgba(0,0,0,0.06));
}

.kg-detail-header {
  padding: 16px 20px 12px;
  border-bottom: 1px solid var(--color-border-light, #f0f0f0);
}

.kg-detail-header h3 {
  margin: 0;
  font-size: var(--text-md, 15px);
  font-weight: 600;
  color: var(--color-text-primary, #1a1a1a);
  letter-spacing: -0.01em;
}

.kg-detail-body {
  padding: 0 20px 20px;
}

.kg-detail-name {
  margin: 18px 0 14px;
  font-size: var(--text-lg, 16px);
  font-weight: 700;
  color: var(--color-text-primary, #1a1a1a);
  letter-spacing: -0.01em;
  line-height: 1.4;
}

.kg-detail-meta {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px 16px;
  background: var(--color-bg-hover, #f8f9fa);
  border-radius: var(--radius-md, 8px);
  margin-bottom: 16px;
}

.kg-meta-row {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  font-size: var(--text-sm, 13px);
}

.kg-meta-label {
  flex-shrink: 0;
  width: 36px;
  color: var(--color-text-muted, #999999);
  font-size: var(--text-xs, 12px);
  line-height: 1.6;
}

.kg-meta-value {
  color: var(--color-text-primary, #1a1a1a);
  line-height: 1.6;
}

.kg-meta-desc {
  flex-direction: column;
  gap: 4px;
}

.kg-meta-desc .kg-meta-value {
  color: var(--color-text-secondary, #666666);
  font-size: var(--text-sm, 13px);
  line-height: 1.65;
}

.kg-meta-tag {
  border-radius: var(--radius-sm, 6px) !important;
}

.kg-detail-relations {
  margin-top: 4px;
}

.kg-detail-relations :deep(.ant-collapse-header) {
  font-size: var(--text-sm, 13px) !important;
  font-weight: 600;
  color: var(--color-text-primary, #1a1a1a) !important;
  padding: 8px 0 !important;
}

.kg-relation-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 0;
  border-bottom: 1px solid var(--color-border-light, #f0f0f0);
}

.kg-relation-row:last-child {
  border-bottom: none;
}

.kg-relation-name {
  font-size: var(--text-sm, 13px);
  color: var(--color-text-primary, #1a1a1a);
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kg-relation-empty {
  padding: 8px 0;
  color: var(--color-text-muted, #999999);
  font-size: var(--text-xs, 12px);
}

/* ============================================================
   Empty State
   ============================================================ */
.kg-empty-detail {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-height: 400px;
  gap: 16px;
}

.kg-empty-icon {
  opacity: 0.6;
}

.kg-empty-hint {
  margin: 0;
  color: var(--color-text-muted, #999999);
  font-size: var(--text-sm, 13px);
}

/* ============================================================
   Footer Status Bar
   ============================================================ */
.kg-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-top: 16px;
  padding: 12px 20px;
  background: var(--color-bg-card, #ffffff);
  border: 1px solid var(--color-border-light, #f0f0f0);
  border-radius: var(--radius-lg, 12px);
  box-shadow: var(--shadow-xs, 0 1px 2px rgba(0,0,0,0.03));
}

.kg-status {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.kg-status-icon {
  color: var(--color-text-muted, #999999);
  font-size: var(--text-sm, 13px);
  flex-shrink: 0;
}

.kg-status-text {
  color: var(--color-text-secondary, #666666);
  font-size: var(--text-xs, 12px);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kg-status-filter {
  color: var(--color-primary-500, #2d8c5e);
  font-weight: 500;
}

.kg-zoom-controls {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 4px;
}

.kg-zoom-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  border: 1px solid var(--color-border, #e8e8e8);
  border-radius: var(--radius-sm, 6px);
  background: var(--color-bg-card, #ffffff);
  color: var(--color-text-secondary, #666666);
  cursor: pointer;
  font-size: 13px;
  transition: all var(--transition-fast, 0.15s ease);
}

.kg-zoom-btn:hover {
  border-color: var(--color-primary-300, #70c19a);
  color: var(--color-primary-600, #247a4f);
  background: var(--color-primary-50, #e8f5ee);
}

.kg-zoom-value {
  min-width: 48px;
  height: 32px;
  border: none;
  background: transparent;
  color: var(--color-text-secondary, #666666);
  cursor: pointer;
  font-size: var(--text-sm, 13px);
  font-weight: 500;
  font-variant-numeric: tabular-nums;
  transition: color var(--transition-fast, 0.15s ease);
}

.kg-zoom-value:hover {
  color: var(--color-primary-500, #2d8c5e);
}

.kg-zoom-divider {
  width: 1px;
  height: 16px;
  background: var(--color-border-light, #f0f0f0);
  margin: 0 2px;
}

/* ============================================================
   Responsive
   ============================================================ */
@media (max-width: 1280px) {
  .kg-toolbar {
    flex-wrap: wrap;
  }

  .kg-toolbar-spacer {
    display: none;
  }

  .kg-toolbar-divider {
    display: none;
  }

  .kg-main {
    grid-template-columns: minmax(0, 1fr);
  }

  .kg-detail {
    min-height: 260px;
    max-height: 360px;
  }

  .kg-empty-detail {
    min-height: 210px;
  }
}

@media (max-width: 760px) {
  .kg-page {
    padding: 16px;
  }

  .kg-header {
    flex-direction: column;
    align-items: flex-start;
    gap: 12px;
  }

  .kg-course-select,
  .kg-search,
  .kg-filter-select {
    width: 100%;
  }

  .kg-toolbar-group {
    flex-wrap: wrap;
    width: 100%;
  }

  .kg-footer {
    flex-direction: column;
    align-items: flex-start;
    padding: 14px 16px;
    gap: 10px;
  }

  .kg-status-text {
    white-space: normal;
  }
}
</style>
