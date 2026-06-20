<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  ApartmentOutlined,
  BookOutlined,
  CheckCircleFilled,
  ClockCircleOutlined,
  EditOutlined,
  ExpandOutlined,
  LockFilled,
  MinusOutlined,
  PlayCircleFilled,
  PlusOutlined,
  ReloadOutlined,
  RocketOutlined,
  SafetyCertificateOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons-vue";
import { message, Modal } from "ant-design-vue";
import { h } from "vue";
import { listCourses, type CourseItem } from "@/api/courses";
import {
  adjustPath,
  getCourseProgress,
  getCurrentPath,
  planPath,
  type CourseProgress,
  type LearningPath,
  type PathNode,
} from "@/api/path";
import { getCourseAssessment, type CourseAssessmentResult } from "@/api/assessment";
import { getGraphData, type GraphData, type GraphNode } from "@/api/knowledgeGraph";
import { useCourseStore } from "@/stores/course";

const route = useRoute();
const router = useRouter();
const courseStore = useCourseStore();
const courseId = ref(Number(route.params.courseId) || 0);
const courses = ref<CourseItem[]>([]);
const path = ref<LearningPath | null>(null);
const progress = ref<CourseProgress | null>(null);
const graph = ref<GraphData>({ nodes: [], edges: [] });
const assessment = ref<CourseAssessmentResult | null>(null);
const loading = ref(false);
const adjusting = ref(false);
const graphMode = ref<"path" | "mastery">("path");
const graphScale = ref(1);

const completedNodes = computed(() =>
  path.value?.nodes.filter((node) => node.status === "passed" || node.status === "completed") || [],
);
const currentNode = computed(() =>
  path.value?.nodes.find((node) => node.status === "active" || node.status === "branching")
  || path.value?.nodes.find((node) => node.status !== "locked" && node.status !== "passed" && node.status !== "completed")
  || null,
);
const totalNodes = computed(() => (path.value?.nodes.length || 0) + (path.value?.candidate_nodes?.length || 0));
const progressPercent = computed(() => totalNodes.value
  ? Math.round((completedNodes.value.length / totalNodes.value) * 100)
  : 0,
);
const learningCount = computed(() =>
  path.value?.nodes.filter((node) => node.status === "active" || node.status === "branching").length || 0,
);
const lockedCount = computed(() =>
  (path.value?.nodes.filter((node) => node.status === "locked").length || 0)
  + (path.value?.candidate_nodes?.length || 0),
);
const estimatedHours = computed(() => {
  const minutes = path.value?.nodes.reduce((sum, node) => sum + (node.suggested_duration_minutes || 0), 0) || 0;
  return (minutes / 60).toFixed(1);
});

const pathNodeMap = computed(() => {
  const map = new Map<string, PathNode>();
  path.value?.nodes.forEach((node) => map.set(node.knowledge_node_id, node));
  return map;
});

interface DisplayGraphNode extends GraphNode {
  x: number;
  y: number;
  status: "mastered" | "learning" | "locked";
  pathNode?: PathNode;
}

const displayGraph = computed(() => {
  const source: GraphNode[] = graph.value.nodes.length
    ? graph.value.nodes
    : (path.value?.nodes || []).map((node) => ({
        id: node.knowledge_node_id,
        name: node.knowledge_node_name,
        category: node.category,
        description: node.description,
        course_id: courseId.value,
        chapter_name: node.chapter_name,
        mastery_status: undefined,
      }));
  const limited = source.slice(0, 13);
  const activeId = currentNode.value?.knowledge_node_id;
  const centerIndex = Math.max(0, limited.findIndex((node) => node.id === activeId));
  const ordered = centerIndex > 0
    ? [limited[centerIndex], ...limited.filter((_, index) => index !== centerIndex)]
    : limited;
  const center = { x: 390, y: 225 };
  const nodes: DisplayGraphNode[] = ordered.map((node, index) => {
    const linked = pathNodeMap.value.get(node.id);
    const status = linked
      ? linked.status === "passed" || linked.status === "completed"
        ? "mastered"
        : linked.status === "active" || linked.status === "branching"
          ? "learning"
          : "locked"
      : node.mastery_status === "mastered"
        ? "mastered"
        : node.mastery_status === "learning" || node.mastery_status === "weak"
          ? "learning"
          : "locked";
    if (index === 0) return { ...node, ...center, status, pathNode: linked };
    const angle = ((index - 1) / Math.max(1, ordered.length - 1)) * Math.PI * 2 - Math.PI / 2;
    const radiusX = index % 2 ? 270 : 210;
    const radiusY = index % 2 ? 155 : 112;
    return {
      ...node,
      x: center.x + Math.cos(angle) * radiusX,
      y: center.y + Math.sin(angle) * radiusY,
      status,
      pathNode: linked,
    };
  });
  const ids = new Set(nodes.map((node) => node.id));
  let edges = graph.value.edges
    .filter((edge) => ids.has(edge.source) && ids.has(edge.target))
    .slice(0, 18);
  if (!edges.length && nodes.length > 1) {
    edges = nodes.slice(1).map((node) => ({
      source: nodes[0].id,
      target: node.id,
      relation: "prerequisite_of",
      description: null,
    }));
  }
  return { nodes, edges };
});

function nodeById(id: string) {
  return displayGraph.value.nodes.find((node) => node.id === id);
}

const currentIndex = computed(() => {
  if (!path.value || !currentNode.value) return -1;
  return path.value.nodes.findIndex((node) => node.id === currentNode.value?.id);
});
const nextNode = computed(() => {
  if (!path.value || currentIndex.value < 0) return null;
  return path.value.nodes.slice(currentIndex.value + 1).find((node) => node.status !== "passed" && node.status !== "completed") || null;
});
const currentLearningTasks = computed(() => {
  const status = currentNode.value?.status || "";
  const passed = status === "passed" || status === "completed";
  const branching = status === "branching";
  return [
    {
      label: "进入当前知识点学习",
      status: passed || status === "active" || branching ? "done" : "active",
    },
    {
      label: branching ? "完成个性化补强学习" : "完成资源学习、AI 课堂与练习",
      status: passed ? "done" : "active",
    },
    {
      label: "通过学习评估并解锁下一步",
      status: passed ? "done" : "pending",
    },
  ];
});

const diagnosticItems = computed(() => {
  const dimensions = assessment.value?.dimension_scores || {};
  const labelMap: Record<string, string> = {
    concept_understanding: "概念理解",
    detail_recall: "细节记忆",
    application: "实践应用",
    overall_mastery: "综合掌握",
    concept_completeness: "知识完整度",
    practical_ability: "实践能力",
  };
  const rows = Object.entries(dimensions)
    .map(([key, value]) => ({ label: labelMap[key] || key, value: Math.round(value) }))
    .sort((a, b) => a.value - b.value)
    .slice(0, 3);
  return rows.length ? rows : [
    { label: "核心概念", value: Math.max(38, progressPercent.value) },
    { label: "实践应用", value: Math.max(46, Math.min(72, progressPercent.value + 12)) },
    { label: "知识关联", value: Math.max(55, Math.min(80, progressPercent.value + 20)) },
  ];
});

const chapterMilestones = computed(() => {
  if (path.value?.chapters?.length) {
    return path.value.chapters.slice(0, 3).map((chapter) => ({
      name: chapter.chapter_name,
      status: chapter.completed_count === chapter.total_count
        ? "done"
        : chapter.nodes.some((node) => node.status === "active" || node.status === "branching")
          ? "active"
          : "pending",
    }));
  }
  return [
    { name: "基础知识", status: progressPercent.value > 20 ? "done" : "active" },
    { name: "核心应用", status: progressPercent.value > 55 ? "active" : "pending" },
    { name: "综合实践", status: "pending" },
  ];
});

function goToStudy(node = currentNode.value) {
  if (!node || node.status === "locked") return;
  router.push(`/learning/${courseId.value}/node/${node.id}${node.status === "branching" ? "?branch=1" : ""}`);
}

function handleGraphNode(node: DisplayGraphNode) {
  if (node.pathNode && node.pathNode.status !== "locked") goToStudy(node.pathNode);
}

async function fetchAll() {
  if (!courseId.value) {
    path.value = null;
    progress.value = null;
    graph.value = { nodes: [], edges: [] };
    assessment.value = null;
    return;
  }
  loading.value = true;
  try {
    const [pathRes, progressRes, graphRes, assessmentRes] = await Promise.all([
      getCurrentPath(courseId.value).catch(() => null),
      getCourseProgress(courseId.value).catch(() => null),
      getGraphData(courseId.value, true).catch(() => null),
      getCourseAssessment(courseId.value).catch(() => null),
    ]);
    path.value = pathRes?.data?.code === 0 ? pathRes.data.data : null;
    progress.value = progressRes?.data?.code === 0 ? progressRes.data.data : null;
    if (graphRes?.data?.code === 0 && graphRes.data.data) graph.value = graphRes.data.data;
    if (assessmentRes?.data?.code === 0) assessment.value = assessmentRes.data.data;
  } finally {
    loading.value = false;
  }
}

async function fetchCourses() {
  try {
    const { data } = await listCourses();
    if (data.code === 0 && data.data) {
      courses.value = data.data;
      if (courses.value.length && !courses.value.some((course) => course.id === courseId.value)) {
        courseId.value = courses.value[0].id;
      }
    }
  } catch {
    courses.value = [];
  }
}

async function createPath() {
  if (!courseId.value) return;
  loading.value = true;
  try {
    const { data } = await planPath(courseId.value);
    if (data.code === 0 && data.data) {
      path.value = data.data;
      message.success("学习路径生成成功");
      await fetchAll();
    } else message.error(data.message || "路径生成失败");
  } catch {
    message.error("路径生成失败");
  } finally {
    loading.value = false;
  }
}

function regeneratePath() {
  Modal.confirm({
    title: "重新生成学习路径？",
    icon: () => h(EditOutlined),
    content: "系统会基于最新学习画像重新规划课程节点，请确认后继续。",
    okText: "重新生成",
    cancelText: "取消",
    onOk: createPath,
  });
}

async function handleAdjust() {
  if (!path.value) return;
  adjusting.value = true;
  try {
    const { data } = await adjustPath(path.value.id);
    if (data.code === 0 && data.data?.adjusted) {
      message.success(data.data.summary || "学习路径已调整");
      await fetchAll();
    } else message.info(data.data?.reason || "当前路径无需调整");
  } catch {
    message.error("路径调整失败");
  } finally {
    adjusting.value = false;
  }
}

watch(courseId, async (value) => {
  if (!value) return;
  courseStore.setActiveCourse(value);
  if (Number(route.params.courseId) !== value) router.replace(`/learning/${value}`);
  await fetchAll();
});

onMounted(async () => {
  await fetchCourses();
  if (courseId.value) {
    courseStore.setActiveCourse(courseId.value);
    await fetchAll();
  } else {
    loading.value = false;
  }
});
</script>

<template>
  <div class="path-page">
    <a-spin :spinning="loading">
      <header class="page-heading">
        <div>
          <div class="title-line">
            <h1>学习路径</h1>
            <span>基于知识图谱与学习画像的个性化课程规划</span>
          </div>
          <a-select v-model:value="courseId" class="course-select">
            <a-select-option v-for="course in courses" :key="course.id" :value="course.id">
              <BookOutlined /> {{ course.name }}
            </a-select-option>
          </a-select>
        </div>
        <div class="heading-actions">
          <a-button v-if="path" :loading="adjusting" @click="handleAdjust"><ReloadOutlined />调整路径</a-button>
          <a-button v-if="path" type="primary" @click="goToStudy()"><PlayCircleFilled />继续学习</a-button>
          <a-button v-else type="primary" size="large" @click="createPath">生成学习路径</a-button>
        </div>
      </header>

      <template v-if="path">
        <section class="stats-card surface">
          <div class="stat progress-stat">
            <div class="stat-icon green"><ApartmentOutlined /></div>
            <div><span>路径进度</span><strong>{{ progressPercent }}%</strong></div>
            <div class="mini-progress"><i :style="{ width: `${progressPercent}%` }" /></div>
          </div>
          <div class="stat"><div class="stat-icon green"><CheckCircleFilled /></div><div><span>已掌握</span><strong>{{ completedNodes.length }}</strong></div></div>
          <div class="stat"><div class="stat-icon amber"><ClockCircleOutlined /></div><div><span>学习中</span><strong>{{ learningCount }}</strong></div></div>
          <div class="stat"><div class="stat-icon gray"><LockFilled /></div><div><span>待解锁</span><strong>{{ lockedCount }}</strong></div></div>
          <div class="stat"><div class="stat-icon green"><ClockCircleOutlined /></div><div><span>预计时长</span><strong>{{ estimatedHours }}h</strong></div></div>
        </section>

        <div class="dashboard-grid">
          <section class="graph-card surface">
            <div class="section-head">
              <div><h2>知识图谱 · 学习路径</h2><p>节点状态随学习表现动态更新</p></div>
              <a-radio-group v-model:value="graphMode" size="small">
                <a-radio-button value="path">路径视图</a-radio-button>
                <a-radio-button value="mastery">掌握度视图</a-radio-button>
              </a-radio-group>
            </div>
            <div class="graph-legend">
              <span><i class="dot mastered" />已掌握</span><span><i class="dot learning" />学习中</span><span><i class="dot locked" />待解锁</span>
            </div>
            <div class="graph-stage">
              <svg viewBox="0 0 780 450" :style="{ transform: `scale(${graphScale})` }">
                <defs>
                  <marker id="path-arrow" markerWidth="8" markerHeight="8" refX="6" refY="3" orient="auto">
                    <path d="M0,0 L0,6 L7,3 z" fill="#9aa9a0" />
                  </marker>
                </defs>
                <line
                  v-for="(edge, index) in displayGraph.edges"
                  :key="`${edge.source}-${edge.target}-${index}`"
                  :x1="nodeById(edge.source)?.x"
                  :y1="nodeById(edge.source)?.y"
                  :x2="nodeById(edge.target)?.x"
                  :y2="nodeById(edge.target)?.y"
                  :class="['graph-edge', edge.relation !== 'prerequisite_of' && 'related']"
                  marker-end="url(#path-arrow)"
                />
                <g
                  v-for="node in displayGraph.nodes"
                  :key="node.id"
                  class="graph-node"
                  :class="[node.status, { clickable: node.pathNode && node.pathNode.status !== 'locked' }]"
                  :transform="`translate(${node.x},${node.y})`"
                  @click="handleGraphNode(node)"
                >
                  <circle class="node-halo" r="43" />
                  <circle class="node-core" r="32" />
                  <text class="node-icon" text-anchor="middle" y="-3">{{ node.status === 'mastered' ? '✓' : node.status === 'locked' ? '⌁' : '◆' }}</text>
                  <text class="node-label" text-anchor="middle" y="51">{{ node.name }}</text>
                </g>
              </svg>
              <div class="zoom-controls">
                <button @click="graphScale = Math.min(1.25, graphScale + 0.1)"><PlusOutlined /></button>
                <button @click="graphScale = Math.max(0.75, graphScale - 0.1)"><MinusOutlined /></button>
                <button @click="graphScale = 1"><ExpandOutlined /></button>
              </div>
            </div>
          </section>

          <aside class="current-card surface">
            <div class="section-head compact"><div><h2>当前学习</h2><p>{{ currentNode?.chapter_name || "个性化课程" }}</p></div></div>
            <template v-if="currentNode">
              <div class="current-title"><h3>{{ currentNode.knowledge_node_name }}</h3><span>学习中</span></div>
              <div class="current-progress"><b>路径进度 {{ progressPercent }}%</b><i><em :style="{ width: `${progressPercent}%` }" /></i></div>
              <div class="task-list">
                <div
                  v-for="(task, index) in currentLearningTasks"
                  :key="task.label"
                  :class="{ done: task.status === 'done', active: task.status === 'active' }"
                >
                  <CheckCircleFilled v-if="task.status === 'done'" />
                  <span v-else-if="task.status === 'active'" class="task-num">{{ index + 1 }}</span>
                  <LockFilled v-else />
                  <span>{{ task.label }}</span>
                  <b>{{ task.status === "done" ? "已完成" : task.status === "active" ? "进行中" : "待解锁" }}</b>
                </div>
              </div>
              <p class="current-meta">预计 {{ currentNode.suggested_duration_minutes || 45 }} 分钟 · 动态学习资源</p>
              <a-button type="primary" size="large" block @click="goToStudy()"><PlayCircleFilled />继续学习</a-button>
              <div v-if="nextNode" class="next-node"><span>下一步</span><b>{{ nextNode.knowledge_node_name }}</b><RocketOutlined /></div>
            </template>
            <a-empty v-else description="当前课程已完成" />
          </aside>

          <section class="diagnosis-card surface">
            <div class="section-head"><div><h2>AI 学习诊断</h2><p>根据测验表现与学习行为实时更新</p></div></div>
            <div class="diagnosis-body">
              <div class="weakness">
                <h3>薄弱知识</h3>
                <div v-for="item in diagnosticItems" :key="item.label" class="score-row">
                  <span>{{ item.label }}</span><i><em :style="{ width: `${item.value}%` }" /></i><b>{{ item.value }}%</b>
                </div>
              </div>
              <div class="recommendations">
                <h3>推荐学习动作</h3>
                <div><BookOutlined /><span>复习当前知识点的核心概念</span><button @click="goToStudy()">去复习</button></div>
                <div><ThunderboltOutlined /><span>完成 2 道针对性练习</span><button @click="goToStudy()">开始练习</button></div>
                <div><SafetyCertificateOutlined /><span>查看测验薄弱项解析</span><button @click="goToStudy()">查看</button></div>
              </div>
            </div>
            <div class="ai-tip"><ThunderboltOutlined />先补强 {{ diagnosticItems[0]?.label }}，再继续后续节点，预计可提升 <b>18%</b> 学习效率</div>
          </section>

          <aside class="milestone-card surface">
            <div class="section-head compact"><div><h2>阶段目标</h2><p>完成阶段可获得积分</p></div></div>
            <div class="milestone-body">
              <div class="progress-ring" :style="{ '--progress': `${progressPercent * 3.6}deg` }"><span>{{ progressPercent }}%</span></div>
              <div class="milestones">
                <div v-for="item in chapterMilestones" :key="item.name" :class="item.status">
                  <i>{{ item.status === "done" ? "✓" : item.status === "active" ? "●" : "○" }}</i>
                  <span>{{ item.name }}</span>
                  <b>{{ item.status === "done" ? "已完成" : item.status === "active" ? "进行中" : "未开始" }}</b>
                </div>
              </div>
            </div>
            <div class="reward">🎁 完成本阶段可获得 <b>+80 积分</b></div>
          </aside>
        </div>
        <button class="regenerate" @click="regeneratePath"><EditOutlined />重新规划路径</button>
      </template>

      <section v-else-if="!loading" class="empty-path surface">
        <ApartmentOutlined />
        <h2>生成你的个性化学习路径</h2>
        <p>系统将结合学习画像、课程知识图谱与目标，为你规划最合适的学习顺序。</p>
        <a-button type="primary" size="large" @click="createPath">开始规划</a-button>
      </section>
    </a-spin>
  </div>
</template>

<style scoped>
.path-page { min-height: 100%; padding: 28px 30px 46px; background: #f5f7f6; color: #17211c; }
.page-heading, .title-line, .heading-actions, .section-head, .current-title, .graph-legend, .current-progress, .next-node, .milestone-body { display: flex; align-items: center; }
.page-heading { justify-content: space-between; margin-bottom: 18px; }
.title-line { gap: 16px; margin-bottom: 12px; }
.title-line h1 { margin: 0; font-size: 28px; letter-spacing: -.5px; }
.title-line span, .section-head p { color: #7a8880; }
.course-select { width: 240px; }
.heading-actions { gap: 10px; }
.heading-actions :deep(.ant-btn-primary), .current-card :deep(.ant-btn-primary) { background: #168653; border-color: #168653; }
.surface { background: #fff; border: 1px solid #e2e9e5; border-radius: 14px; box-shadow: 0 5px 18px rgba(31, 71, 49, .055); }
.stats-card { display: grid; grid-template-columns: 1.25fr repeat(4, 1fr); padding: 20px 16px; margin-bottom: 18px; }
.stat { min-height: 72px; display: flex; align-items: center; gap: 14px; padding: 0 24px; border-right: 1px solid #edf1ef; position: relative; }
.stat:last-child { border: 0; }
.stat-icon { width: 46px; height: 46px; display: grid; place-items: center; border-radius: 13px; font-size: 22px; }
.stat-icon.green { color: #168653; background: #eaf6ef; } .stat-icon.amber { color: #ed951b; background: #fff3df; } .stat-icon.gray { color: #8d9792; background: #f1f3f2; }
.stat span { display: block; color: #738078; font-size: 13px; }.stat strong { display: block; margin-top: 2px; font-size: 26px; }
.progress-stat { padding-bottom: 10px; }
.mini-progress { position: absolute; left: 24px; right: 24px; bottom: 0; height: 5px; border-radius: 5px; background: #e7ece9; overflow: hidden; }
.mini-progress i { display: block; height: 100%; background: #168653; border-radius: inherit; }
.dashboard-grid { display: grid; grid-template-columns: minmax(0, 1fr) 360px; gap: 16px; }
.graph-card, .diagnosis-card { padding: 20px; }.current-card, .milestone-card { padding: 20px; }
.section-head { justify-content: space-between; margin-bottom: 12px; }
.section-head h2 { margin: 0; font-size: 19px; }.section-head p { margin: 4px 0 0; font-size: 12px; }.section-head.compact { align-items: flex-start; }
.graph-legend { justify-content: flex-end; gap: 18px; margin-bottom: -4px; color: #718078; font-size: 12px; }
.dot { width: 8px; height: 8px; display: inline-block; margin-right: 5px; border-radius: 50%; }.dot.mastered { background: #35a667; }.dot.learning { background: #ef9b24; }.dot.locked { background: #aeb8b2; }
.graph-stage { height: 430px; position: relative; overflow: hidden; background: radial-gradient(circle at 50% 50%, #f8fcf9, #fff 58%); border-radius: 10px; }
.graph-stage svg { width: 100%; height: 100%; transform-origin: center; transition: transform .2s ease; }
.graph-edge { stroke: #9eaca4; stroke-width: 1.5; opacity: .72; }.graph-edge.related { stroke-dasharray: 5 5; opacity: .42; }
.graph-node { cursor: default; }.graph-node.clickable { cursor: pointer; }.node-halo { fill: transparent; }.node-core { fill: #fff; stroke-width: 2; filter: drop-shadow(0 4px 6px rgba(31,70,49,.12)); }
.graph-node.mastered .node-core { fill: #eef9f2; stroke: #4eae76; }.graph-node.mastered .node-icon { fill: #168653; }
.graph-node.learning .node-halo { fill: rgba(22,134,83,.11); }.graph-node.learning .node-core { fill: #168653; stroke: #168653; }.graph-node.learning .node-icon { fill: #fff; }
.graph-node.locked .node-core { fill: #f5f6f5; stroke: #bdc6c1; }.graph-node.locked .node-icon { fill: #89948e; }
.node-icon { font-size: 17px; font-weight: 800; }.node-label { fill: #34433b; font-size: 12px; font-weight: 600; }
.zoom-controls { position: absolute; left: 0; bottom: 0; display: flex; gap: 6px; }.zoom-controls button { width: 34px; height: 34px; border: 1px solid #dfe6e2; background: #fff; border-radius: 7px; cursor: pointer; }
.current-card { min-height: 478px; }.current-title { justify-content: space-between; margin: 28px 0 14px; }.current-title h3 { margin: 0; font-size: 23px; }.current-title span { padding: 4px 10px; color: #168653; background: #eaf6ef; border-radius: 20px; font-size: 12px; }
.current-progress { gap: 12px; margin-bottom: 18px; color: #168653; }.current-progress i { flex: 1; height: 6px; background: #e6ece8; border-radius: 6px; overflow: hidden; }.current-progress em { display: block; width: 65%; height: 100%; background: #168653; }
.task-list { border: 1px solid #e1e8e4; border-radius: 9px; overflow: hidden; }.task-list div { display: grid; grid-template-columns: 24px 1fr auto; align-items: center; gap: 8px; min-height: 48px; padding: 0 12px; border-bottom: 1px solid #edf1ef; color: #68766e; }.task-list div:last-child { border: 0; }.task-list b { font-size: 12px; font-weight: 500; }.task-list .done { color: #168653; }.task-list .active { color: #168653; background: #f2faf5; }.task-num { width: 20px; height: 20px; display: grid; place-items: center; color: #fff; background: #168653; border-radius: 50%; font-size: 11px; }
.current-meta { color: #7c8982; font-size: 12px; }.next-node { gap: 10px; margin-top: 12px; padding: 12px; border: 1px solid #e2e9e5; border-radius: 8px; }.next-node span { color: #7c8982; }.next-node b { flex: 1; }
.diagnosis-card { min-height: 300px; }.diagnosis-body { display: grid; grid-template-columns: 1fr 1.15fr; gap: 26px; }.diagnosis-body h3 { margin: 0 0 14px; font-size: 15px; }.weakness { padding-right: 24px; border-right: 1px solid #e8edea; }.score-row { display: grid; grid-template-columns: 90px 1fr 40px; align-items: center; gap: 10px; margin: 13px 0; color: #59675f; }.score-row i { height: 6px; background: #e8ecea; border-radius: 8px; overflow: hidden; }.score-row em { display: block; height: 100%; background: #ef9b24; border-radius: inherit; }
.recommendations > div { display: grid; grid-template-columns: 22px 1fr auto; align-items: center; gap: 8px; min-height: 42px; border-bottom: 1px solid #edf1ef; }.recommendations button { padding: 4px 12px; color: #168653; background: #fff; border: 1px solid #8bc4a5; border-radius: 6px; cursor: pointer; }
.ai-tip { margin-top: 16px; padding: 11px 14px; color: #815515; background: #fff8e9; border: 1px solid #f2d8a6; border-radius: 8px; }.ai-tip b { color: #e78512; }
.milestone-card { min-height: 300px; }.milestone-body { gap: 24px; }.progress-ring { --progress: 0deg; width: 120px; height: 120px; flex: 0 0 auto; display: grid; place-items: center; border-radius: 50%; background: conic-gradient(#168653 var(--progress), #e6ebe8 0); position: relative; }.progress-ring::after { content: ""; position: absolute; inset: 10px; background: #fff; border-radius: 50%; }.progress-ring span { position: relative; z-index: 1; font-size: 24px; font-weight: 800; }
.milestones { flex: 1; }.milestones div { display: grid; grid-template-columns: 20px 1fr auto; gap: 8px; padding: 8px 0; color: #7a8780; }.milestones .done { color: #168653; }.milestones .active { color: #ef9518; }.milestones b { font-size: 11px; font-weight: 500; }.reward { margin-top: 18px; padding: 12px; color: #835719; border: 1px solid #f0dcc0; border-radius: 8px; }.reward b { color: #e88a13; }
.regenerate { margin-top: 14px; color: #7b8781; background: transparent; border: 0; cursor: pointer; }
.empty-path { max-width: 680px; margin: 80px auto; padding: 72px 32px; text-align: center; }.empty-path > span { color: #168653; font-size: 60px; }.empty-path h2 { margin: 20px 0 8px; }.empty-path p { margin: 0 0 28px; color: #718078; }
@media (max-width: 1180px) { .stats-card { grid-template-columns: repeat(3, 1fr); }.stat { border-bottom: 1px solid #edf1ef; }.dashboard-grid { grid-template-columns: 1fr; }.current-card, .milestone-card { min-height: auto; } }
</style>
