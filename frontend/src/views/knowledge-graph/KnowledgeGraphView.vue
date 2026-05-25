<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import VChart from "vue-echarts";
import { use } from "echarts/core";
import { GraphChart } from "echarts/charts";
import { TooltipComponent, LegendComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import type { EChartsOption } from "echarts";
import {
  SearchOutlined,
  ReloadOutlined,
  DeleteOutlined,
  BuildOutlined,
} from "@ant-design/icons-vue";
import { message } from "ant-design-vue";
import {
  getGraphData,
  getNodeDetail,
  buildGraph,
  getBuildStatus,
  deleteGraph,
  type GraphData,
  type GraphNode,
  type NodeDetail,
} from "@/api/knowledgeGraph";

use([GraphChart, TooltipComponent, LegendComponent, CanvasRenderer]);

// 状态
const graphData = ref<GraphData>({ nodes: [], edges: [] });
const selectedNode = ref<NodeDetail | null>(null);
const loading = ref(false);
const building = ref(false);
const error = ref<string | null>(null);
const searchKeyword = ref("");
const categoryFilter = ref<string | null>(null);

// 分类颜色映射
const categoryColors: Record<string, string> = {
  concept: "#667eea",
  technique: "#52c41a",
  algorithm: "#fa8c16",
  theory: "#722ed1",
  tool: "#13c2c2",
};

const categoryLabels: Record<string, string> = {
  concept: "概念",
  technique: "技术",
  algorithm: "算法",
  theory: "理论",
  tool: "工具",
};

// 关系标签
const relationLabels: Record<string, string> = {
  prerequisite_of: "前置知识",
  contains: "包含",
  related_to: "相关",
  applies_to: "应用",
};

const relationLineStyle = {
  prerequisite_of: { curveness: 0.2, color: "#ff6b6b", type: "solid" as const },
  contains: { curveness: 0.1, color: "#667eea", type: "dashed" as const },
  related_to: { curveness: 0.2, color: "#aaa", type: "dotted" as const },
  applies_to: { curveness: 0.15, color: "#52c41a", type: "solid" as const },
};

const categories = computed(() => {
  const cats = new Set(graphData.value.nodes.map((n) => n.category));
  return Array.from(cats).map((name) => ({
    name,
    itemStyle: { color: categoryColors[name] || "#999" },
  }));
});

const filteredData = computed(() => {
  let nodes = graphData.value.nodes;
  if (searchKeyword.value) {
    const kw = searchKeyword.value.toLowerCase();
    nodes = nodes.filter(
      (n) =>
        n.name.toLowerCase().includes(kw) ||
        (n.description && n.description.toLowerCase().includes(kw))
    );
  }
  if (categoryFilter.value) {
    nodes = nodes.filter((n) => n.category === categoryFilter.value);
  }

  if (searchKeyword.value || categoryFilter.value) {
    const nodeIds = new Set(nodes.map((n) => n.id));
    const edges = graphData.value.edges.filter(
      (e) => nodeIds.has(e.source) && nodeIds.has(e.target)
    );
    return { nodes, edges };
  }
  return { nodes, edges: graphData.value.edges };
});

const chartOption = computed<EChartsOption>(() => {
  const { nodes, edges } = filteredData.value;

  return {
    tooltip: {
      trigger: "item",
      formatter: (params: any) => {
        if (params.dataType === "node") {
          const cat = categoryLabels[params.data.category] || params.data.category;
          return `<b>${params.data.name}</b><br/>类别: ${cat}<br/>${params.data.description || ""}`;
        }
        const rel = relationLabels[params.data.relation] || params.data.relation;
        return `${params.data.source} → ${params.data.target}<br/>${rel}: ${params.data.description || ""}`;
      },
    },
    legend: {
      data: categories.value.map((c) => ({
        name: categoryLabels[c.name] || c.name,
        icon: "circle",
      })),
      bottom: 10,
    },
    series: [
      {
        type: "graph",
        layout: "force",
        roam: true,
        draggable: true,
        categories: categories.value.map((c) => ({
          ...c,
          name: categoryLabels[c.name] || c.name,
        })),
        data: nodes.map((n) => ({
          id: n.id,
          name: n.name,
          category: categoryLabels[n.category] || n.category,
          symbolSize: 30,
          description: n.description,
          itemStyle: { color: categoryColors[n.category] || "#999" },
          label: { show: true, fontSize: 12, color: "#333" },
        })),
        links: edges.map((e) => {
          const style = relationLineStyle[e.relation as keyof typeof relationLineStyle] || relationLineStyle.related_to;
          return {
            source: e.source,
            target: e.target,
            relation: e.relation,
            description: e.description,
            lineStyle: {
              color: style.color,
              type: style.type,
              curveness: style.curveness,
            },
            label: {
              show: true,
              formatter: relationLabels[e.relation] || e.relation,
              fontSize: 10,
              color: "#888",
            },
          };
        }),
        force: {
          repulsion: 500,
          gravity: 0.1,
          edgeLength: [150, 300],
          layoutAnimation: true,
          friction: 0.6,
        },
        emphasis: {
          focus: "adjacency",
          lineStyle: { width: 3 },
        },
      },
    ],
  };
});

// 方法
async function fetchGraph() {
  loading.value = true;
  error.value = null;
  try {
    const res = await getGraphData();
    if (res.data.code === 0 && res.data.data) {
      graphData.value = res.data.data;
      if (!res.data.data.nodes.length) {
        error.value = "empty";
      }
    }
  } catch (e: any) {
    if (e?.response?.status === 500) {
      error.value = "connect";
    } else {
      error.value = "load_error";
    }
  } finally {
    loading.value = false;
  }
}

async function handleBuild() {
  building.value = true;
  error.value = null;
  try {
    const res = await buildGraph();
    if (res.data.code !== 0) {
      message.error(res.data.message || "构建失败");
      return;
    }
    message.success("知识图谱构建已启动，请稍后...");

    // 轮询构建结果（最多等 60 秒）
    let attempts = 0;
    const maxAttempts = 12;
    while (attempts < maxAttempts) {
      await new Promise((r) => setTimeout(r, 5000));
      const statusRes = await getBuildStatus();
      const status = statusRes.data.data;
      if (!status || status.status === "building") {
        attempts++;
        continue;
      }
      if (status.status === "completed") {
        message.success(`构建完成！${status.node_count} 个知识点，${status.edge_count} 条关系`);
        await fetchGraph();
        return;
      }
      if (status.status === "error") {
        message.error(`构建失败: ${status.message}`);
        return;
      }
      // 其他状态 (no_knowledge_base, no_completed_materials, no_chunks 等)
      message.warning(status.message || `构建未完成: ${status.status}`);
      return;
    }
    message.info("构建仍在进行中，请稍后手动刷新");
  } catch {
    message.error("构建请求失败，请检查后端服务");
  } finally {
    building.value = false;
  }
}

async function handleDelete() {
  try {
    await deleteGraph();
    graphData.value = { nodes: [], edges: [] };
    selectedNode.value = null;
    error.value = "empty";
    message.success("图谱已清除");
  } catch {
    message.error("删除失败");
  }
}

async function handleNodeClick(params: any) {
  if (params.dataType !== "node") return;
  try {
    const res = await getNodeDetail(params.data.id);
    if (res.data.code === 0 && res.data.data) {
      selectedNode.value = res.data.data;
    }
  } catch {
    // 忽略加载失败
  }
}

function handleChartClick(params: any) {
  handleNodeClick(params);
}

// 空状态判断
const showEmpty = computed(
  () => error.value === "empty" || (!loading.value && !graphData.value.nodes.length && !building.value)
);

onMounted(() => {
  fetchGraph();
});
</script>

<template>
  <a-card title="课程知识图谱">
    <!-- 工具栏 -->
    <template #extra>
      <a-space>
        <a-button type="primary" :loading="building" @click="handleBuild">
          <BuildOutlined /> 构建图谱
        </a-button>
        <a-button :loading="loading" @click="fetchGraph">
          <ReloadOutlined /> 刷新
        </a-button>
        <a-popconfirm title="确定要清除当前课程的知识图谱吗？" @confirm="handleDelete">
          <a-button danger>
            <DeleteOutlined /> 删除
          </a-button>
        </a-popconfirm>
        <a-select
          v-model:value="categoryFilter"
          placeholder="按类别筛选"
          allowClear
          style="width: 130px"
        >
          <a-select-option
            v-for="(label, cat) in categoryLabels"
            :key="cat"
            :value="cat"
          >
            {{ label }}
          </a-select-option>
        </a-select>
        <a-input-search
          v-model:value="searchKeyword"
          placeholder="搜索知识点"
          style="width: 200px"
        />
      </a-space>
    </template>

    <!-- 内容区 -->
    <div style="display: flex; gap: 16px; height: 520px">
      <!-- 图谱画布 -->
      <div style="flex: 1; position: relative; min-width: 0">
        <!-- 空状态 -->
        <a-empty
          v-if="showEmpty"
          :description="'尚未构建知识图谱，请点击「构建图谱」开始'"
          style="position: absolute; inset: 0; display: flex; align-items: center; justify-content: center"
        />
        <!-- 连接错误 -->
        <a-result
          v-else-if="error === 'connect'"
          status="warning"
          title="无法连接 Neo4j"
          sub-title="请确认 Neo4j 数据库已启动"
        >
          <template #extra>
            <a-button @click="fetchGraph">重试</a-button>
          </template>
        </a-result>
        <!-- 加载中 -->
        <a-spin v-else-if="loading" size="large" style="position: absolute; inset: 0; display: flex; align-items: center; justify-content: center" />
        <!-- 构建中 -->
        <div
          v-else-if="building"
          style="position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; flex-direction: column; gap: 12px"
        >
          <a-spin size="large" />
          <span style="color: #888">正在从课程材料中抽取知识图谱...</span>
        </div>
        <!-- ECharts 图谱 -->
        <v-chart
          v-else
          :option="chartOption"
          autoresize
          style="width: 100%; height: 100%"
          @click="handleChartClick"
        />
      </div>

      <!-- 节点详情面板 -->
      <div style="width: 300px; flex-shrink: 0; overflow-y: auto; border-left: 1px solid #f0f0f0; padding-left: 16px">
        <div v-if="!selectedNode" style="color: #bbb; text-align: center; padding-top: 100px">
          点击图谱中的节点<br/>查看详情
        </div>
        <div v-else>
          <h3 style="margin-bottom: 12px">{{ selectedNode.name }}</h3>
          <a-descriptions :column="1" size="small" bordered>
            <a-descriptions-item label="类别">
              <a-tag :color="categoryColors[selectedNode.category]">
                {{ categoryLabels[selectedNode.category] || selectedNode.category }}
              </a-tag>
            </a-descriptions-item>
            <a-descriptions-item label="描述">
              {{ selectedNode.description || "暂无描述" }}
            </a-descriptions-item>
            <a-descriptions-item label="知识点ID">
              <code>{{ selectedNode.id }}</code>
            </a-descriptions-item>
          </a-descriptions>

          <!-- 邻居节点 -->
          <div v-if="selectedNode.neighbors && selectedNode.neighbors.length" style="margin-top: 16px">
            <h4>关联知识点</h4>
            <div
              v-for="nb in selectedNode.neighbors"
              :key="nb.id + nb.relation"
              style="padding: 6px 0; border-bottom: 1px solid #f5f5f5"
            >
              <div style="display: flex; align-items: center; gap: 6px">
                <a-tag :color="categoryColors[nb.category]" style="margin: 0; font-size: 11px">
                  {{ categoryLabels[nb.category] || nb.category }}
                </a-tag>
                <span style="font-weight: 500">{{ nb.name }}</span>
              </div>
              <div style="font-size: 12px; color: #888; margin-top: 2px">
                {{ relationLabels[nb.relation] || nb.relation }}
                <span v-if="nb.relation_description">: {{ nb.relation_description }}</span>
              </div>
            </div>
          </div>

          <div v-else style="margin-top: 16px">
            <a-divider />
            <span style="color: #bbb">暂无关联知识点</span>
          </div>
        </div>
      </div>
    </div>

    <!-- 状态栏 -->
    <div style="margin-top: 8px; color: #999; font-size: 12px">
      {{ graphData.nodes.length }} 个知识点，
      {{ graphData.edges.length }} 条关系
      <span v-if="searchKeyword || categoryFilter" style="color: #667eea; margin-left: 8px">
        （已筛选，显示 {{ filteredData.nodes.length }} 个节点）
      </span>
    </div>
  </a-card>
</template>
