<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import VChart from "vue-echarts";
import { use } from "echarts/core";
import { GraphChart } from "echarts/charts";
import { LegendComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import type { EChartsOption } from "echarts";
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
import { listCourses, type CourseItem } from "@/api/courses";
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
import { layoutDependencyGraph } from "@/lib/graphLayout";
import { summarizeGraphRelations } from "@/lib/graphStats";

use([GraphChart, TooltipComponent, LegendComponent, CanvasRenderer]);

const courses = ref<CourseItem[]>([]);
const selectedCourseId = ref(1);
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
const zoomPercent = ref(100);

const categoryColors: Record<string, string> = {
  concept: "#5b7cfa",
  technique: "#16a085",
  algorithm: "#d97706",
  theory: "#7c3aed",
  tool: "#0891b2",
};

const categoryLabels: Record<string, string> = {
  concept: "概念",
  technique: "技术",
  algorithm: "算法",
  theory: "理论",
  tool: "工具",
};

const masteryColors: Record<string, string> = {
  not_started: "#9ca3af",
  weak: "#ef4444",
  learning: "#f59e0b",
  mastered: "#22c55e",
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

const relationLineStyle = {
  prerequisite_of: { curveness: 0.18, color: "#64748b", type: "solid" as const },
  contains: { curveness: 0.12, color: "#60a5fa", type: "dashed" as const },
  related_to: { curveness: 0.2, color: "#94a3b8", type: "dotted" as const },
  applies_to: { curveness: 0.14, color: "#22c55e", type: "solid" as const },
};

const chapterPalette = [
  "#2563eb",
  "#16a34a",
  "#f59e0b",
  "#dc2626",
  "#0891b2",
  "#7c3aed",
  "#db2777",
  "#475569",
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

const chapterColorMap = computed(() => {
  const result: Record<string, string> = {};
  chapterList.value.forEach((chapter) => {
    result[chapter.name] = chapter.color;
  });
  return result;
});

const categories = computed(() => {
  if (masteryMode.value) {
    return Object.entries(masteryLabels).map(([key, label]) => ({
      name: label,
      itemStyle: { color: masteryColors[key] },
    }));
  }
  if (viewMode.value === "chapter") {
    return chapterList.value.map((chapter) => ({
      name: chapter.name,
      itemStyle: { color: chapter.color },
    }));
  }
  return Array.from(new Set(graphData.value.nodes.map((node) => node.category))).map((category) => ({
    name: categoryLabels[category] || category,
    itemStyle: { color: categoryColors[category] || "#64748b" },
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
  let nodeIds = new Set(nodes.map((node) => node.id));
  let edges = graphData.value.edges.filter((edge) => nodeIds.has(edge.source) && nodeIds.has(edge.target));
  if (relationFilter.value !== "all") {
    edges = edges.filter((edge) => edge.relation === relationFilter.value);
    const connectedIds = new Set<string>();
    for (const edge of edges) {
      connectedIds.add(edge.source);
      connectedIds.add(edge.target);
    }
    nodes = nodes.filter((node) => connectedIds.has(node.id));
    nodeIds = new Set(nodes.map((node) => node.id));
    edges = edges.filter((edge) => nodeIds.has(edge.source) && nodeIds.has(edge.target));
  }
  return {
    nodes,
    edges,
  };
});

const relationSummary = computed(() => summarizeGraphRelations(graphData.value.edges));
const filteredRelationSummary = computed(() => summarizeGraphRelations(filteredData.value.edges));

const chartOption = computed<EChartsOption>(() => {
  const { nodes, edges } = filteredData.value;
  const positions = layoutDependencyGraph(nodes, graphData.value.edges);
  const pointValues = Object.values(positions);
  const xValues = pointValues.map((point) => point.x);
  const yValues = pointValues.map((point) => point.y);
  const chartCenter = pointValues.length
    ? [
        (Math.min(...xValues) + Math.max(...xValues)) / 2,
        (Math.min(...yValues) + Math.max(...yValues)) / 2,
      ]
    : [0, 0];
  const showAllLabels = nodes.length <= 45 || Boolean(searchKeyword.value || categoryFilter.value || chapterFilter.value);
  const initialZoom = nodes.length > 70 ? 1.35 : nodes.length > 35 ? 1.25 : 1.1;
  const chartZoom = initialZoom * (zoomPercent.value / 100);
  return {
    tooltip: {
      trigger: "item",
      formatter: (params: any) => {
        if (params.dataType === "node") {
          const mastery = params.data.masteryStatus
            ? `<br/>掌握度: ${masteryLabels[params.data.masteryStatus] || params.data.masteryStatus} ${Math.round((params.data.masteryScore || 0) * 100)}%`
            : "";
          return `<b>${params.data.name}</b><br/>章节: ${params.data.rawChapter || "未分类"}${mastery}<br/>${params.data.description || ""}`;
        }
        const rel = relationLabels[params.data.relation] || params.data.relation;
        return `${params.data.source} -> ${params.data.target}<br/>${rel}${params.data.weight ? ` (${params.data.weight})` : ""}`;
      },
    },
    legend: {
      data: categories.value.map((item) => item.name),
      top: 14,
      right: 16,
      orient: "vertical",
      type: "scroll",
    },
    series: [{
      type: "graph",
      layout: "none",
      roam: true,
      draggable: true,
      center: chartCenter,
      zoom: chartZoom,
      scaleLimit: {
        min: 0.45,
        max: 7,
      },
      nodeScaleRatio: 0.18,
      categories: categories.value,
      force: {
        repulsion: 1200,
        gravity: 0,
        edgeLength: [260, 520],
        friction: 0.25,
        layoutAnimation: true,
      },
      labelLayout: {
        hideOverlap: true,
      },
      edgeLabel: {
        show: false,
        formatter: (params: any) => relationLabels[params.data.relation] || params.data.relation,
        fontSize: 10,
        color: "#64748b",
      },
      data: nodes.map((node) => {
        const chapter = node.chapter_name || "未分类";
        const masteryStatus = node.mastery_status || "not_started";
        const categoryName = masteryMode.value
          ? (masteryLabels[masteryStatus] || masteryStatus)
          : viewMode.value === "chapter"
            ? chapter
            : (categoryLabels[node.category] || node.category);
        const color = masteryMode.value
          ? (masteryColors[masteryStatus] || masteryColors.not_started)
          : viewMode.value === "chapter"
            ? (chapterColorMap.value[chapter] || "#64748b")
            : (categoryColors[node.category] || "#64748b");
        return {
          id: node.id,
          name: node.name,
          x: positions[node.id]?.x || 0,
          y: positions[node.id]?.y || 0,
          category: categoryName,
          symbolSize: masteryMode.value ? 20 + Math.round((node.mastery_score || 0) * 14) : 24,
          description: node.description,
          rawChapter: chapter,
          masteryScore: node.mastery_score,
          masteryStatus,
          itemStyle: {
            color,
            borderColor: "#ffffff",
            borderWidth: 2,
            shadowBlur: 4,
            shadowColor: "rgba(15, 23, 42, 0.14)",
          },
          label: {
            show: showAllLabels,
            position: "right",
            distance: 10,
            fontSize: 12,
            color: "#1f2937",
            width: 128,
            overflow: "truncate",
            ellipsis: "...",
            backgroundColor: "rgba(255, 255, 255, 0.9)",
            borderColor: "rgba(226, 232, 240, 0.9)",
            borderWidth: 1,
            borderRadius: 4,
            padding: [3, 6],
          },
        };
      }),
      links: edges.map((edge) => {
        const style = relationLineStyle[edge.relation as keyof typeof relationLineStyle] || relationLineStyle.related_to;
        return {
          source: edge.source,
          target: edge.target,
          relation: edge.relation,
          weight: edge.weight,
          edgeSymbol: edge.relation === "prerequisite_of" ? ["none", "arrow"] : ["none", "none"],
          edgeSymbolSize: edge.relation === "prerequisite_of" ? 8 : 0,
          lineStyle: {
            color: style.color,
            type: style.type,
            curveness: edge.relation === "prerequisite_of" ? 0.18 : style.curveness,
            width: 1,
            opacity: relationFilter.value === "all" && edge.relation !== "prerequisite_of" ? 0.22 : 0.4,
          },
        };
      }),
      emphasis: {
        focus: "adjacency",
        itemStyle: {
          borderColor: "#ffffff",
          borderWidth: 3,
          shadowBlur: 12,
          shadowColor: "rgba(15, 23, 42, 0.24)",
        },
        label: {
          show: true,
          width: 168,
          overflow: "break",
          backgroundColor: "rgba(255, 255, 255, 0.96)",
          color: "#111827",
          fontWeight: 600,
          borderColor: "rgba(148, 163, 184, 0.55)",
          borderWidth: 1,
          borderRadius: 4,
          padding: [4, 7],
        },
        lineStyle: { width: 2, opacity: 0.95 },
      },
      blur: {
        itemStyle: { opacity: 0.1 },
        lineStyle: { opacity: 0.08 },
        label: { opacity: 0.1 },
      },
    }],
  };
});

const showEmpty = computed(() =>
  error.value === "empty" || (!loading.value && !building.value && graphData.value.nodes.length === 0)
);

async function fetchCourses() {
  try {
    const { data } = await listCourses();
    if (data.code === 0 && data.data) {
      courses.value = data.data;
      if (courses.value.length && !courses.value.some((course) => course.id === selectedCourseId.value)) {
        selectedCourseId.value = courses.value[0].id;
      }
    }
  } catch {
    // Course selector is optional for the graph surface.
  }
}

async function fetchGraph() {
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
      const statusRes = await getBuildStatus();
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

async function handleChartClick(params: any) {
  if (params.dataType !== "node") return;
  try {
    const res = await getNodeDetail(params.data.id);
    if (res.data.code === 0 && res.data.data) selectedNode.value = res.data.data;
  } catch {
    message.warning("节点详情加载失败");
  }
}

function relationTitle(title: string, items?: NodeRelation[]) {
  return `${title} ${items?.length || 0}`;
}

function zoomOut() {
  zoomPercent.value = Math.max(60, zoomPercent.value - 10);
}

function zoomIn() {
  zoomPercent.value = Math.min(180, zoomPercent.value + 10);
}

function resetZoom() {
  zoomPercent.value = 100;
}

function requestGraphFullscreen() {
  document.querySelector(".kg-graph-stage")?.requestFullscreen?.();
}

watch([selectedCourseId, masteryMode], () => fetchGraph());

onMounted(async () => {
  selectedNode.value = null;
  zoomPercent.value = 100;
  await fetchCourses();
  fetchGraph();
});
</script>

<template>
  <a-card class="kg-shell" :bordered="false">
    <div class="kg-title">课程知识图谱</div>

    <div class="kg-toolbar">
      <a-select v-model:value="selectedCourseId" class="kg-course-select">
        <a-select-option v-for="course in courses" :key="course.id" :value="course.id">
          <BookOutlined style="margin-right: 6px" />{{ course.name }}
        </a-select-option>
      </a-select>
      <a-button type="primary" :loading="building" @click="handleBuild">
        <BuildOutlined /> 构建图谱
      </a-button>
      <a-button :loading="loading" @click="fetchGraph">
        <ReloadOutlined /> 刷新
      </a-button>
      <a-popconfirm title="确定清除当前课程的知识图谱吗？" @confirm="handleDelete">
        <a-button danger><DeleteOutlined /> 清除</a-button>
      </a-popconfirm>

      <div class="kg-toolbar-spacer" />

      <a-radio-group v-model:value="masteryMode" button-style="solid">
        <a-radio-button :value="false">结构</a-radio-button>
        <a-radio-button :value="true">掌握度</a-radio-button>
      </a-radio-group>
      <a-radio-group v-if="!masteryMode" v-model:value="viewMode" button-style="solid">
        <a-radio-button value="category">类别</a-radio-button>
        <a-radio-button value="chapter">章节</a-radio-button>
      </a-radio-group>
      <a-select v-if="!masteryMode && viewMode === 'category'" v-model:value="categoryFilter" allow-clear placeholder="类别" class="kg-compact-select">
        <a-select-option v-for="(label, key) in categoryLabels" :key="key" :value="key">{{ label }}</a-select-option>
      </a-select>
      <a-select v-if="!masteryMode && viewMode === 'chapter'" v-model:value="chapterFilter" allow-clear placeholder="章节" class="kg-compact-select">
        <a-select-option v-for="chapter in chapterList" :key="chapter.name" :value="chapter.name">{{ chapter.name }} ({{ chapter.count }})</a-select-option>
      </a-select>
      <a-select v-model:value="relationFilter" class="kg-relation-select">
        <a-select-option value="prerequisite_of">前置关系</a-select-option>
        <a-select-option value="all">全部关系</a-select-option>
        <a-select-option value="contains">包含</a-select-option>
        <a-select-option value="related_to">相关</a-select-option>
        <a-select-option value="applies_to">应用</a-select-option>
      </a-select>
      <a-input-search v-model:value="searchKeyword" placeholder="搜索知识点" class="kg-search" />
    </div>

    <div class="kg-main">
      <div class="kg-graph-stage">
        <a-empty v-if="showEmpty" description="尚未构建知识图谱" class="kg-center" />
        <a-result v-else-if="error === 'connect'" status="warning" title="无法连接 Neo4j" sub-title="请确认后端图数据库可用" />
        <a-spin v-else-if="loading || building" size="large" class="kg-center" />
        <v-chart v-else :option="chartOption" autoresize class="kg-chart" @click="handleChartClick" />
      </div>

      <aside class="kg-detail">
        <h3>知识点详情</h3>
        <div v-if="!selectedNode" class="kg-empty-detail">
          <div class="kg-empty-illustration">
            <span />
          </div>
          <p>点击图中的节点查看详情</p>
        </div>
        <template v-else>
          <h4>{{ selectedNode.name }}</h4>
          <a-descriptions :column="1" size="small" bordered>
            <a-descriptions-item label="类别">
              <a-tag :color="categoryColors[selectedNode.category]">{{ categoryLabels[selectedNode.category] || selectedNode.category }}</a-tag>
            </a-descriptions-item>
            <a-descriptions-item label="章节">{{ selectedNode.chapter_name || "未分类" }}</a-descriptions-item>
            <a-descriptions-item label="描述">{{ selectedNode.description || "暂无描述" }}</a-descriptions-item>
            <a-descriptions-item label="ID"><code>{{ selectedNode.id }}</code></a-descriptions-item>
          </a-descriptions>

          <a-collapse ghost style="margin-top: 14px">
            <a-collapse-panel key="pre" :header="relationTitle('前置知识', selectedNode.prerequisites)">
              <div v-for="item in selectedNode.prerequisites || []" :key="item.id" class="relation-row">
                <span>{{ item.name }}</span><a-tag color="red">指向当前</a-tag>
              </div>
              <div v-if="!selectedNode.prerequisites?.length" class="relation-empty">该节点暂无前置知识</div>
            </a-collapse-panel>
            <a-collapse-panel key="next" :header="relationTitle('后继知识', selectedNode.successors)">
              <div v-for="item in selectedNode.successors || []" :key="item.id" class="relation-row">
                <span>{{ item.name }}</span><a-tag color="blue">由当前指向</a-tag>
              </div>
              <div v-if="!selectedNode.successors?.length" class="relation-empty">该节点暂无后继知识</div>
            </a-collapse-panel>
            <a-collapse-panel key="rel" :header="relationTitle('相关知识', selectedNode.related)">
              <div v-for="item in selectedNode.related || []" :key="item.id + item.relation" class="relation-row">
                <span>{{ item.name }}</span><a-tag>{{ relationLabels[item.relation] || item.relation }}</a-tag>
              </div>
              <div v-if="!selectedNode.related?.length" class="relation-empty">暂无其他类型关系</div>
            </a-collapse-panel>
          </a-collapse>
        </template>
      </aside>
    </div>

    <div class="kg-footer">
      <div class="kg-status">
        <InfoCircleOutlined />
        <span>
          {{ graphData.nodes.length }} 个知识点，{{ relationSummary.total }} 条关系，其中 {{ relationSummary.prerequisite }} 条前置关系
          <template v-if="searchKeyword || categoryFilter || chapterFilter || relationFilter !== 'all'">
            ，当前显示 {{ filteredData.nodes.length }} 个节点，{{ filteredRelationSummary.total }} 条关系
          </template>
        </span>
      </div>
      <div class="kg-zoom-controls">
        <a-button size="small" @click="zoomOut"><MinusOutlined /></a-button>
        <button class="kg-zoom-value" type="button" @click="resetZoom">{{ zoomPercent }}%</button>
        <a-button size="small" @click="zoomIn"><PlusOutlined /></a-button>
        <a-button size="small" @click="requestGraphFullscreen"><FullscreenOutlined /></a-button>
      </div>
    </div>
  </a-card>
</template>

<style scoped>
.kg-shell {
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  box-shadow: 0 10px 28px rgba(15, 23, 42, 0.04);
}

.kg-title {
  margin-bottom: 14px;
  color: #111827;
  font-size: 18px;
  font-weight: 700;
  line-height: 1.35;
}

.kg-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
  min-width: 0;
  overflow-x: auto;
  padding-bottom: 2px;
  white-space: nowrap;
}

.kg-toolbar :deep(.ant-btn),
.kg-toolbar :deep(.ant-select-selector),
.kg-toolbar :deep(.ant-input-affix-wrapper) {
  height: 40px;
  border-radius: 5px;
}

.kg-toolbar :deep(.ant-radio-button-wrapper) {
  height: 40px;
  line-height: 38px;
}

.kg-toolbar :deep(.ant-radio-group),
.kg-toolbar :deep(.ant-btn),
.kg-toolbar :deep(.ant-select),
.kg-toolbar :deep(.ant-input-search) {
  flex: 0 0 auto;
}

.kg-course-select {
  width: 258px;
}

.kg-compact-select {
  width: 122px;
}

.kg-relation-select {
  width: 144px;
}

.kg-search {
  width: 206px;
}

.kg-toolbar-spacer {
  flex: 1 1 auto;
  min-width: 12px;
}

.kg-main {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 304px;
  gap: 16px;
  min-height: 0;
}

.kg-graph-stage {
  position: relative;
  min-width: 0;
  height: clamp(520px, calc(100vh - 360px), 680px);
  min-height: 520px;
  overflow: hidden;
  border: 1px solid #e2e8f0;
  border-radius: 5px;
  background: #f8fafc;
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

.kg-detail {
  min-height: 520px;
  max-height: clamp(520px, calc(100vh - 360px), 680px);
  overflow-y: auto;
  border: 1px solid #e2e8f0;
  border-radius: 5px;
  background: #ffffff;
  padding: 18px 18px;
}

.kg-detail h3 {
  margin: 0;
  color: #111827;
  font-size: 16px;
  font-weight: 700;
  line-height: 1.35;
}

.kg-detail h4 {
  margin: 18px 0 12px;
  color: #111827;
  font-size: 17px;
  font-weight: 700;
  line-height: 1.35;
}

.kg-empty-detail {
  display: flex;
  min-height: 420px;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 16px;
  color: #94a3b8;
  text-align: center;
}

.kg-empty-detail p {
  margin: 0;
}

.kg-empty-illustration {
  position: relative;
  width: 104px;
  height: 88px;
  border-radius: 48% 52% 48% 52%;
  background: #f1f5f9;
}

.kg-empty-illustration::before {
  position: absolute;
  top: 24px;
  left: 36px;
  width: 34px;
  height: 44px;
  content: "";
  border-radius: 5px;
  background: linear-gradient(180deg, #d8dee8 0%, #eef2f7 100%);
  transform: rotate(-12deg);
}

.kg-empty-illustration::after {
  position: absolute;
  right: 24px;
  bottom: 18px;
  width: 26px;
  height: 26px;
  content: "";
  border: 4px solid #cbd5e1;
  border-radius: 50%;
  box-shadow: 18px 18px 0 -10px #cbd5e1;
}

.kg-empty-illustration span {
  position: absolute;
  top: 42px;
  left: 46px;
  z-index: 1;
  width: 22px;
  height: 3px;
  border-radius: 999px;
  background: #cbd5e1;
  box-shadow: 0 10px 0 #cbd5e1, 0 20px 0 #cbd5e1;
}

.relation-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 6px 0;
  border-bottom: 1px solid #f1f5f9;
}

.relation-empty {
  padding: 6px 0;
  color: #94a3b8;
  font-size: 12px;
}

.kg-status {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 10px;
  color: #64748b;
  font-size: 12px;
}

.kg-status span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kg-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-top: 16px;
  min-height: 60px;
  border: 1px solid #e2e8f0;
  border-radius: 5px;
  padding: 0 22px;
  background: #ffffff;
}

.kg-zoom-controls {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 8px;
}

.kg-zoom-controls :deep(.ant-btn) {
  width: 32px;
  height: 32px;
  border-radius: 4px;
}

.kg-zoom-value {
  min-width: 48px;
  border: 0;
  background: transparent;
  color: #64748b;
  cursor: pointer;
  font-size: 13px;
}

@media (max-width: 1280px) {
  .kg-toolbar {
    flex-wrap: wrap;
  }

  .kg-toolbar-spacer {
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
  .kg-course-select,
  .kg-search,
  .kg-compact-select,
  .kg-relation-select {
    width: 100%;
  }

  .kg-toolbar > * {
    flex: 1 1 100%;
  }

  .kg-footer {
    align-items: flex-start;
    flex-direction: column;
    padding: 14px 16px;
  }

  .kg-status span {
    white-space: normal;
  }
}
</style>
