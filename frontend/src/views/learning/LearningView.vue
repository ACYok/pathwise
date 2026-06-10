<script setup lang="ts">
import { ref, computed, onMounted, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  LockOutlined,
  CheckCircleFilled,
  PlayCircleFilled,
  ReloadOutlined,
  TrophyFilled,
  HistoryOutlined,
  RightOutlined,
  ArrowRightOutlined,
  FormOutlined,
  ExclamationCircleOutlined,
  BookOutlined,
} from "@ant-design/icons-vue";
import { message, Modal } from "ant-design-vue";
import { notifyError } from "@/utils/notify";
import { h } from "vue";
import {
  planPath,
  getCurrentPath,
  getCourseProgress,
  adjustPath,
  getAdjustmentHistory,
  type LearningPath,
  type PathNode,
  type CourseProgress,
  type PathAdjustmentLog,
} from "@/api/path";
import {
  assessCourse,
  getCourseAssessment,
  type CourseAssessmentResult,
} from "@/api/assessment";
import { listCourses, type CourseItem } from "@/api/courses";

const route = useRoute();
const router = useRouter();
const routeCourseId = computed(() => Number(route.params.courseId) || 1);
const courseId = ref(routeCourseId.value);
const courses = ref<CourseItem[]>([]);

const path = ref<LearningPath | null>(null);
const progress = ref<CourseProgress | null>(null);
const loading = ref(false);
const courseAssessment = ref<CourseAssessmentResult | null>(null);
const assessing = ref(false);
const adjustmentDrawerVisible = ref(false);
const adjustmentHistory = ref<PathAdjustmentLog[]>([]);
const adjusting = ref(false);

// 章节折叠状态
const collapsedChapters = ref<Set<string>>(new Set());

const categoryColors: Record<string, string> = {
  concept: "#4f6ef6", technique: "#14b8a6", algorithm: "#8b5cf6", theory: "#f59e0b", tool: "#22c55e",
};
const categoryLabels: Record<string, string> = {
  concept: "概念", technique: "技术", algorithm: "算法", theory: "理论", tool: "工具",
};

const completedCount = computed(() => {
  if (!path.value) return 0;
  return path.value.nodes.filter((n) => n.status === "passed" || n.status === "completed").length;
});
const totalCount = computed(() => path.value?.nodes.length || 0);
const confirmedCount = computed(() => path.value?.nodes.length || 0);
const candidateCount = computed(() => path.value?.candidate_nodes?.length || 0);
const progressPercent = computed(() => {
  const total = totalCount.value + candidateCount.value;
  if (total === 0) return 0;
  return Math.round((completedCount.value / total) * 100);
});
const isAllCompleted = computed(() =>
  path.value?.status === "completed" || (totalCount.value > 0 && completedCount.value === totalCount.value)
);

// 章节分组（用于时间轴显示）
interface ChapterGroupDisplay {
  chapter_name: string;
  chapter_order: number;
  nodes: PathNode[];
  completed_count: number;
  total_count: number;
  expanded: boolean;
  isActive: boolean;  // 包含当前活跃节点
}
const chapterGroups = computed<ChapterGroupDisplay[]>(() => {
  if (!path.value?.chapters?.length) return [];
  return path.value.chapters.map((ch) => ({
    ...ch,
    expanded: !collapsedChapters.value.has(ch.chapter_name),
    isActive: ch.nodes.some((n) => n.status === "active" || n.status === "branching"),
  }));
});

function toggleChapter(chapterName: string) {
  if (collapsedChapters.value.has(chapterName)) {
    collapsedChapters.value.delete(chapterName);
  } else {
    collapsedChapters.value.add(chapterName);
  }
  // 触发响应式更新
  collapsedChapters.value = new Set(collapsedChapters.value);
}

function goToStudy(node: PathNode) {
  router.push(`/learning/${courseId.value}/node/${node.id}`);
}
function goToBranch(node: PathNode) {
  router.push(`/learning/${courseId.value}/node/${node.id}?branch=1`);
}

function handleNodeClick(node: PathNode) {
  if (node.status === "locked") return;
  if (node.status === "branching") { goToBranch(node); return; }
  goToStudy(node);
}

function getNodeActionLabel(node: PathNode): string {
  if (node.status === "locked") return "待解锁";
  if (node.status === "branching") return "巩固练习";
  if (node.status === "passed" || node.status === "completed") return "回顾";
  return "继续学习";
}

function getTimelineDotClass(node: PathNode) {
  return {
    "tl-dot": true,
    "tl-done": node.status === "passed" || node.status === "completed",
    "tl-active": node.status === "active" || node.status === "branching",
    "tl-locked": node.status === "locked",
  };
}

async function handleAdjustPath() {
  if (!path.value) return;
  adjusting.value = true;
  try {
    const { data } = await adjustPath(path.value.id);
    if (data.code === 0 && data.data) {
      if (data.data.adjusted) {
        message.success("路径已调整！" + (data.data.summary || ""));
        await fetchData();
      } else {
        message.info(data.data.reason || "当前无需调整");
      }
    }
  } catch (err) { notifyError(err, "路径调整失败"); } finally { adjusting.value = false; }
}

async function loadAdjustmentHistory() {
  if (!path.value) return;
  try {
    const { data } = await getAdjustmentHistory(path.value.id);
    if (data.code === 0 && data.data) {
      adjustmentHistory.value = data.data;
    }
  } catch (e) { console.warn("[LearningView] adjustment history error", e); }
  adjustmentDrawerVisible.value = true;
}

async function handlePlanPath() {
  loading.value = true;
  try {
    const { data } = await planPath(courseId.value);
    if (data.code === 0 && data.data) {
      path.value = data.data;
      message.success("学习路径生成成功！");
    } else {
      message.error(data.message || "路径规划失败");
    }
  } catch (err) { notifyError(err, "路径规划请求失败"); } finally { loading.value = false; }
}

function handleRegeneratePath() {
  Modal.confirm({
    title: "确认重新生成学习路径？",
    icon: () => h(ExclamationCircleOutlined),
    content: "这将丢弃当前所有学习进度，根据你的最新画像重新规划全新的学习路径。此操作不可撤销。",
    okText: "确认重新生成",
    cancelText: "取消",
    okType: "danger",
    onOk: () => handlePlanPath(),
  });
}

async function loadAssessment() {
  try {
    const { data } = await getCourseAssessment(courseId.value);
    if (data.code === 0 && data.data) courseAssessment.value = data.data;
  } catch (e) { console.warn("[LearningView] course assessment error", e); }
}

async function handleAssessCourse() {
  assessing.value = true;
  try {
    const { data } = await assessCourse(courseId.value);
    if (data.code === 0 && data.data) {
      courseAssessment.value = data.data;
      message.success("课程评估完成！");
    }
  } catch (err) { notifyError(err, "课程评估失败"); } finally { assessing.value = false; }
}

/* ────── 候选节点关系图计算 ────── */
interface GraphNode {
  id: string; name: string; category: string; x: number; y: number; r: number;
  labelAbove?: boolean;
}
interface GraphEdge {
  from: string; to: string; type: 'prereq' | 'assoc' | 'extend';
}

const candidateGraph = computed(() => {
  const nodes = path.value?.candidate_nodes || [];
  if (nodes.length === 0) return { nodes: [] as GraphNode[], edges: [] as GraphEdge[] };

  const w = 340, h = 280; // SVG viewport
  const cats = [...new Set(nodes.map((n) => n.category).filter(Boolean))];
  // 每个分类分配一个松散 x 区间中心
  const catCenter = new Map<string, number>();
  const totalCats = cats.length || 1;
  cats.forEach((cat, ci) => {
    // 分类中心均匀分布，留充足边距
    catCenter.set(cat, 50 + (ci / (totalCats - 1 || 1)) * (w - 100));
  });
  if (cats.length === 1) catCenter.set(cats[0], w / 2);

  // 按 order_index 排序后分配位置
  const graphNodes: GraphNode[] = nodes.map((n, ni) => {
    const cx = catCenter.get(n.category) || w / 2;
    // 同分类节点：纵向分散 + 横向扇形散开
    const sameCat = nodes.filter((x) => (x.category || '') === (n.category || ''));
    const idxInCat = sameCat.findIndex((x) => x.knowledge_node_id === n.knowledge_node_id);
    const catCount = sameCat.length;

    // 纵向：充分利用全高
    const topPad = 36, bottomPad = 36;
    const usableH = h - topPad - bottomPad;
    const cy = catCount <= 1
      ? h / 2
      : topPad + (idxInCat / (catCount - 1)) * usableH;

    // 横向：同分类节点左右错开，避免竖线感
    const stagger = catCount <= 1 ? 0 : (idxInCat % 2 === 0 ? -1 : 1) * 28;
    const px = cx + stagger + (ni * 7 % 11 - 5); // 伪随机偏移

    return {
      id: n.knowledge_node_id,
      name: n.name || n.knowledge_node_id,
      category: n.category || '',
      x: Math.max(24, Math.min(w - 24, px)),
      y: Math.max(20, Math.min(h - 20, cy)),
      r: 7,
      labelAbove: idxInCat % 2 === 1, // 奇偶交替标签位置
    };
  });

  // 推断关系边
  const edges: GraphEdge[] = [];
  const sorted = [...graphNodes].sort((a, b) => {
    const oa = nodes.findIndex((x) => x.knowledge_node_id === a.id);
    const ob = nodes.findIndex((x) => x.knowledge_node_id === b.id);
    return oa - ob;
  });
  // 前置：相邻 order_index
  for (let si = 0; si < sorted.length - 1; si++) {
    if (sorted[si].category !== sorted[si + 1].category) {
      edges.push({ from: sorted[si].id, to: sorted[si + 1].id, type: 'prereq' });
    }
  }
  // 关联：同分类非相邻
  for (let i = 0; i < graphNodes.length; i++) {
    for (let j = i + 1; j < graphNodes.length; j++) {
      if (graphNodes[i].category === graphNodes[j].category && graphNodes[i].category) {
        // 检查是否已经有前置边连接
        const alreadyPrereq = edges.some(
          (e) =>
            (e.from === graphNodes[i].id && e.to === graphNodes[j].id) ||
            (e.from === graphNodes[j].id && e.to === graphNodes[i].id)
        );
        if (!alreadyPrereq) {
          edges.push({ from: graphNodes[i].id, to: graphNodes[j].id, type: 'assoc' });
        }
      }
    }
  }
  // 扩展：跨分类但 order_index 不连续（随机选 1-2 条作为视觉丰富）
  const crossCat = graphNodes.filter((n) => n.category !== graphNodes[0]?.category);
  if (crossCat.length > 0 && graphNodes.length > 2) {
    const src = graphNodes[0];
    const tgt = crossCat[crossCat.length - 1];
    const already = edges.some((e) =>
      (e.from === src.id && e.to === tgt.id) || (e.from === tgt.id && e.to === src.id)
    );
    if (!already) edges.push({ from: src.id, to: tgt.id, type: 'extend' });
  }

  return { nodes: graphNodes, edges };
});

/* ────── 缓存 + 生命周期 ────── */
const CACHE_KEY = 'learning_path_cache';

function cachePath(data: LearningPath | null) {
  if (data) {
    try { sessionStorage.setItem(CACHE_KEY, JSON.stringify(data)); } catch { /* quota */ }
  }
}

function loadCachedPath(): LearningPath | null {
  try {
    const raw = sessionStorage.getItem(CACHE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch { return null; }
}

async function fetchData() {
  loading.value = true;
  try {
    const [pathRes, progressRes] = await Promise.all([
      getCurrentPath(courseId.value).catch(() => null),
      getCourseProgress(courseId.value).catch(() => null),
    ]);
    if (pathRes?.data?.code === 0) {
      path.value = pathRes.data.data;
      cachePath(pathRes.data.data);
    }
    if (progressRes?.data?.code === 0) progress.value = progressRes.data.data;
  } catch (e) { console.warn("[LearningView] init error", e); } finally { loading.value = false; }
}

async function fetchCourseList() {
  try {
    const { data } = await listCourses();
    if (data.code === 0 && data.data) {
      courses.value = data.data;
      if (courses.value.length > 0 && !courses.value.find(c => c.id === courseId.value)) {
        courseId.value = courses.value[0].id;
      }
    }
  } catch { /* ignore */ }
}

watch(courseId, () => {
  fetchData();
  loadAssessment();
});

onMounted(async () => {
  await fetchCourseList();
  const cached = loadCachedPath();
  if (cached) path.value = cached;
  fetchData();
  loadAssessment();
});
</script>

<template>
  <div class="learning-root" :class="{
    'has-path': path,
    'has-sidebar': path && candidateCount > 0 && !isAllCompleted
  }">
    <!-- ═══════ 左侧：路径概览迷你导航 ═══════ -->
    <div v-if="path" class="path-overview">
      <div class="overview-card">
        <!-- 进度环 -->
        <div class="overview-ring">
          <svg viewBox="0 0 100 100" class="ring-svg">
            <circle cx="50" cy="50" r="42" fill="none" stroke="var(--color-border-light)" stroke-width="6" />
            <circle
              cx="50" cy="50" r="42"
              fill="none"
              stroke="var(--color-primary-500)"
              stroke-width="6"
              stroke-linecap="round"
              :stroke-dasharray="2 * Math.PI * 42"
              :stroke-dashoffset="2 * Math.PI * 42 * (1 - progressPercent / 100)"
              class="ring-progress"
            />
          </svg>
          <div class="ring-inner">
            <span class="ring-percent">{{ progressPercent }}%</span>
          </div>
        </div>

        <!-- 统计 -->
        <div class="overview-stats">
          <div class="ostat">
            <span class="ostat-val">{{ completedCount }}/{{ totalCount }}</span>
            <span class="ostat-label">已通过</span>
          </div>
          <div class="ostat" v-if="candidateCount > 0">
            <span class="ostat-val sub">{{ candidateCount }}</span>
            <span class="ostat-label">待定</span>
          </div>
          <div class="ostat" v-if="(path.path_version || 1) > 1">
            <span class="ostat-val sub">v{{ path.path_version }}</span>
            <span class="ostat-label">版本</span>
          </div>
        </div>

        <!-- 节点快览列表 -->
        <div class="overview-nodes">
          <div
            v-for="(n, i) in path.nodes"
            :key="'ov-' + n.id"
            class="ov-node"
            :class="{
              'ov-done': n.status === 'passed' || n.status === 'completed',
              'ov-active': n.status === 'active' || n.status === 'branching',
              'ov-locked': n.status === 'locked',
            }"
            @click="handleNodeClick(n)"
          >
            <span class="ov-dot">
              <CheckCircleFilled v-if="n.status === 'passed' || n.status === 'completed'" style="font-size:10px;color:var(--color-success);" />
              <LockOutlined v-else-if="n.status === 'locked'" style="font-size:9px;color:var(--color-text-muted);" />
              <span v-else style="font-size:10px;font-weight:700;color:#fff;">{{ i + 1 }}</span>
            </span>
            <span class="ov-name">{{ n.knowledge_node_name }}</span>
          </div>
        </div>

        <!-- 图例 -->
        <div class="overview-legend">
          <span class="leg-item"><span class="leg-dot done"></span>已通过</span>
          <span class="leg-item"><span class="leg-dot active"></span>当前</span>
          <span class="leg-item"><span class="leg-dot locked"></span>待解锁</span>
        </div>
      </div>
    </div>

    <!-- ═══════ 中间：主内容区（时间轴） ═══════ -->
    <div class="main-content">
      <a-spin :spinning="loading">
        <!-- ═══════ 顶部标题栏 ═══════ -->
        <div class="page-header">
          <div class="header-left">
            <a-select
              v-model:value="courseId"
              style="width: 200px"
              size="small"
            >
              <a-select-option v-for="c in courses" :key="c.id" :value="c.id">
                <BookOutlined style="margin-right:6px;" />{{ c.name }}
              </a-select-option>
            </a-select>
            <span class="header-subtitle">学习路径</span>
            <a-tag v-if="path" color="blue" class="header-tag">{{ confirmedCount }} 节点</a-tag>
            <a-tag v-if="path && candidateCount > 0" color="processing" class="header-tag">+{{ candidateCount }} 待定</a-tag>
            <a-tag v-if="path" :color="(path.path_version || 1) > 1 ? 'purple' : 'default'" class="header-tag">v{{ path.path_version || 1 }}</a-tag>
            <a-tag v-if="path?.status === 'completed'" color="success" class="header-tag">已完成</a-tag>
          </div>
          <div class="header-actions">
            <a-button v-if="!path" type="primary" size="large" :loading="loading" @click="handlePlanPath">
              生成学习路径
            </a-button>
            <template v-else>
              <a-button size="small" @click="loadAdjustmentHistory">
                <HistoryOutlined /> 调整历史
              </a-button>
              <a-button size="small" :loading="adjusting" @click="handleAdjustPath">手动调整</a-button>
              <a-button size="small" danger @click="handleRegeneratePath">
                <FormOutlined /> 重新规划
              </a-button>
              <a-button size="small" @click="fetchData" :loading="loading"><ReloadOutlined /></a-button>
            </template>
          </div>
        </div>

        <!-- ═══════ 进度条 ═══════ -->
        <div v-if="path" class="progress-section">
          <div class="progress-stats">
            <span class="progress-label">学习进度</span>
            <span class="progress-text">{{ completedCount }}/{{ totalCount + candidateCount }}</span>
          </div>
          <a-progress
            :percent="progressPercent"
            :stroke-color="{ from: 'var(--color-primary-400)', to: 'var(--color-success)' }"
            :show-info="false"
            :status="isAllCompleted ? 'success' : 'active'"
            :stroke-width="8"
          />
        </div>

        <!-- ═══════ 动态路径提示 ═══════ -->
        <div v-if="path && !isAllCompleted" class="dynamic-tip">
          <span class="dynamic-tip-icon">🔄</span>
          <span class="dynamic-tip-text">
            <strong>动态学习路径</strong>
            — 每完成一个节点评估后，系统会根据你的表现自动调整后续路径
          </span>
        </div>

        <!-- ═══════ 空状态 ═══════ -->
        <div v-if="!path && !loading" class="empty-state">
          <div class="empty-icon">
            <PlayCircleFilled />
          </div>
          <h3>尚未生成学习路径</h3>
          <p>需要先完成画像采集和知识图谱构建</p>
          <a-button type="primary" size="large" @click="handlePlanPath">生成学习路径</a-button>
        </div>

        <!-- ═══════ 已确认节点时间轴（按章节分组） ═══════ -->
        <div v-if="path" class="timeline">
          <!-- 有章节数据时按章节分组显示 -->
          <template v-if="chapterGroups.length > 0">
            <div v-for="(chapter, chIdx) in chapterGroups" :key="'ch-' + chIdx" class="chapter-group">
              <!-- 章节头部 -->
              <div
                class="chapter-header"
                :class="{ 'ch-active': chapter.isActive }"
                @click="toggleChapter(chapter.chapter_name)"
              >
                <span class="ch-caret">{{ chapter.expanded ? '▼' : '▶' }}</span>
                <span class="ch-icon">📁</span>
                <span class="ch-name">{{ chapter.chapter_name }}</span>
                <span class="ch-progress">{{ chapter.completed_count }}/{{ chapter.total_count }}</span>
              </div>

              <!-- 章节内的节点 -->
              <template v-if="chapter.expanded">
                <div v-for="node in chapter.nodes" :key="node.id" class="tl-row">
                  <div class="tl-left">
                    <div :class="getTimelineDotClass(node)">
                      <CheckCircleFilled v-if="node.status === 'passed' || node.status === 'completed'" style="font-size:18px;color:var(--color-success);" />
                      <LockOutlined v-else-if="node.status === 'locked'" style="font-size:12px;color:#c0c0c0;" />
                      <span v-else style="font-size:12px;font-weight:700;color:#fff;">{{ node.order_index + 1 }}</span>
                    </div>
                    <!-- 章内连接线（仅当前章节内部） -->
                    <div
                      v-if="chapter.nodes.indexOf(node) < chapter.nodes.length - 1"
                      class="tl-line"
                      :class="{
                        'line-done': node.status === 'passed' || node.status === 'completed',
                        'line-pending': node.status !== 'passed' && node.status !== 'completed'
                      }"
                    ></div>
                  </div>

                  <div class="tl-right">
                    <div
                      class="tl-card"
                      :class="{
                        'card-done': node.status === 'passed' || node.status === 'completed',
                        'card-active': node.status === 'active',
                        'card-branching': node.status === 'branching',
                        'card-locked': node.status === 'locked',
                      }"
                      @click="handleNodeClick(node)"
                    >
                      <div class="card-body">
                        <div class="card-main">
                          <div class="card-title-row">
                            <span class="card-num">{{ node.order_index + 1 }}.</span>
                            <span class="card-name">{{ node.knowledge_node_name }}</span>
                            <span v-if="node.node_source === 'adjusted'" class="card-source" title="动态调整插入">
                              <ReloadOutlined style="font-size:10px;" /> 动态插入
                            </span>
                            <span v-if="node.depth === 'deep'" class="card-depth deep">深入</span>
                            <span v-else-if="node.depth === 'basic'" class="card-depth basic">快速</span>
                          </div>
                          <div class="card-meta">
                            <span v-if="node.category" class="meta-category" :style="{ color: categoryColors[node.category], background: categoryColors[node.category] + '18' }">
                              {{ categoryLabels[node.category] || node.category }}
                            </span>
                            <span class="meta-duration">⏱ {{ node.suggested_duration_minutes }}分钟</span>
                            <span v-if="node.description" class="meta-desc">{{ node.description }}</span>
                          </div>
                        </div>

                        <div class="card-actions">
                          <a-tag v-if="node.status === 'active'" color="blue">学习中</a-tag>
                          <a-tag v-else-if="node.status === 'branching'" color="warning">补强中</a-tag>
                          <a-tag v-else-if="node.status === 'passed'" color="success">已通过</a-tag>
                          <span v-else-if="node.status === 'locked'" class="locked-hint">
                            <LockOutlined style="font-size:11px;" /> 待解锁
                          </span>
                          <a-button
                            v-if="node.status !== 'locked'"
                            :type="node.status === 'passed' ? 'default' : 'primary'"
                            size="small"
                            class="card-btn"
                          >
                            {{ getNodeActionLabel(node) }}
                            <RightOutlined style="font-size:10px;" />
                          </a-button>
                        </div>
                      </div>

                      <div v-if="node.status === 'branching'" class="branch-strip" @click.stop="goToBranch(node)">
                        <ReloadOutlined style="font-size:12px;color:var(--color-warning);" />
                        <span>进入巩固练习</span>
                        <ArrowRightOutlined style="font-size:10px;color:#ccc;margin-left:auto;" />
                      </div>
                    </div>
                  </div>
                </div>
              </template>
            </div>
          </template>

          <!-- 无章节数据时回退到扁平列表 -->
          <template v-else>
            <div v-for="(node, idx) in path.nodes" :key="node.id" class="tl-row">
              <div class="tl-left">
                <div :class="getTimelineDotClass(node)">
                  <CheckCircleFilled v-if="node.status === 'passed' || node.status === 'completed'" style="font-size:18px;color:var(--color-success);" />
                  <LockOutlined v-else-if="node.status === 'locked'" style="font-size:12px;color:#c0c0c0;" />
                  <span v-else style="font-size:12px;font-weight:700;color:#fff;">{{ idx + 1 }}</span>
                </div>
                <div v-if="idx < path.nodes.length - 1" class="tl-line" :class="{
                  'line-done': node.status === 'passed' || node.status === 'completed',
                  'line-pending': node.status !== 'passed' && node.status !== 'completed'
                }"></div>
              </div>
              <div class="tl-right">
                <div
                  class="tl-card"
                  :class="{
                    'card-done': node.status === 'passed' || node.status === 'completed',
                    'card-active': node.status === 'active',
                    'card-branching': node.status === 'branching',
                    'card-locked': node.status === 'locked',
                  }"
                  @click="handleNodeClick(node)"
                >
                  <div class="card-body">
                    <div class="card-main">
                      <div class="card-title-row">
                        <span class="card-num">{{ idx + 1 }}.</span>
                        <span class="card-name">{{ node.knowledge_node_name }}</span>
                        <span v-if="node.node_source === 'adjusted'" class="card-source"><ReloadOutlined style="font-size:10px;" /> 动态插入</span>
                        <span v-if="node.depth === 'deep'" class="card-depth deep">深入</span>
                        <span v-else-if="node.depth === 'basic'" class="card-depth basic">快速</span>
                      </div>
                      <div class="card-meta">
                        <span v-if="node.category" class="meta-category" :style="{ color: categoryColors[node.category], background: categoryColors[node.category] + '18' }">{{ categoryLabels[node.category] || node.category }}</span>
                        <span class="meta-duration">⏱ {{ node.suggested_duration_minutes }}分钟</span>
                        <span v-if="node.description" class="meta-desc">{{ node.description }}</span>
                      </div>
                    </div>
                    <div class="card-actions">
                      <a-tag v-if="node.status === 'active'" color="blue">学习中</a-tag>
                      <a-tag v-else-if="node.status === 'branching'" color="warning">补强中</a-tag>
                      <a-tag v-else-if="node.status === 'passed'" color="success">已通过</a-tag>
                      <span v-else-if="node.status === 'locked'" class="locked-hint"><LockOutlined style="font-size:11px;" /> 待解锁</span>
                      <a-button v-if="node.status !== 'locked'" :type="node.status === 'passed' ? 'default' : 'primary'" size="small" class="card-btn">{{ getNodeActionLabel(node) }}<RightOutlined style="font-size:10px;" /></a-button>
                    </div>
                  </div>
                  <div v-if="node.status === 'branching'" class="branch-strip" @click.stop="goToBranch(node)">
                    <ReloadOutlined style="font-size:12px;color:var(--color-warning);" />
                    <span>进入巩固练习</span>
                    <ArrowRightOutlined style="font-size:10px;color:#ccc;margin-left:auto;" />
                  </div>
                </div>
              </div>
            </div>
          </template>
        </div>

        <!-- ═══════ 全部完成 → 课程评估 ═══════ -->
        <div v-if="path && isAllCompleted" class="assessment-section">
          <a-divider />
          <div v-if="courseAssessment" class="assessment-card">
            <a-result
              :status="courseAssessment.overall_score >= 80 ? 'success' : courseAssessment.overall_score >= 60 ? 'info' : 'warning'"
              :title="`综合得分：${courseAssessment.overall_score} 分`"
            />
            <div class="dimension-scores">
              <h4>各维度评分</h4>
              <div v-for="(val, key) in courseAssessment.dimension_scores" :key="key" class="dim-row">
                <span class="dim-label">{{ key }}</span>
                <a-progress :percent="val" :size="'small'" :stroke-color="val >= 70 ? 'var(--color-success)' : 'var(--color-warning)'" style="flex:1;margin:0 12px;" />
                <span>{{ val }}分</span>
              </div>
            </div>
          </div>
          <div v-else class="assess-trigger">
            <TrophyFilled style="font-size: 48px; color: var(--color-warning); margin-bottom: 16px;" />
            <h3>恭喜完成所有学习节点！</h3>
            <p>生成课程综合评估，AI 将分析你的学习效果</p>
            <a-button type="primary" size="large" :loading="assessing" @click="handleAssessCourse">
              完成课程评估
            </a-button>
          </div>
        </div>
      </a-spin>
    </div>

    <!-- 右侧：后续待定节点（独立于 a-spin） -->
    <div v-if="path && candidateCount > 0 && !isAllCompleted" class="candidate-sidebar">
      <div class="candidate-panel">
        <div class="candidate-panel-header">
          <span class="candidate-panel-icon">📋</span>
          <span class="candidate-panel-title">后续待定节点</span>
          <a-tag color="processing">动态规划中</a-tag>
        </div>
        <p class="candidate-panel-tip">
          以下节点尚未确定，完成当前节点评估后，系统将根据你的表现<strong>自动调整</strong>（可能增删、调序、调整深度）
        </p>

        <!-- 关系图 -->
        <div v-if="candidateGraph.nodes.length > 0" class="relation-graph">
          <svg :viewBox="'0 0 340 280'" class="graph-svg">
            <!-- 边 -->
            <line
              v-for="(edge, ei) in candidateGraph.edges"
              :key="'e-'+ei"
              :x1="candidateGraph.nodes.find(n => n.id === edge.from)?.x || 0"
              :y1="candidateGraph.nodes.find(n => n.id === edge.from)?.y || 0"
              :x2="candidateGraph.nodes.find(n => n.id === edge.to)?.x || 0"
              :y2="candidateGraph.nodes.find(n => n.id === edge.to)?.y || 0"
              :class="'graph-edge edge-' + edge.type"
            />
            <!-- 节点 -->
            <g
              v-for="gn in candidateGraph.nodes"
              :key="gn.id"
              class="graph-node-group"
              :transform="'translate(' + gn.x + ',' + gn.y + ')'"
            >
              <circle
                :r="gn.r"
                class="graph-node-circle"
                :class="'gn-circle-' + gn.category"
                :style="{ fill: (categoryColors[gn.category] || '#5b6e8a'), stroke: (categoryColors[gn.category] || '#5b6e8a') }"
              />
              <circle
                :r="gn.r + 6"
                class="graph-node-halo"
                :style="{ stroke: (categoryColors[gn.category] || '#5b6e8a') }"
              />
              <text
                :dy="gn.labelAbove ? -(gn.r + 7) : (gn.r + 14)"
                text-anchor="middle"
                class="graph-node-label"
              >{{ gn.name.length > 6 ? gn.name.slice(0,6)+'…' : gn.name }}</text>
            </g>
          </svg>

          <!-- 图例 -->
          <div class="graph-legend">
            <span class="gleg-item"><span class="gleg-line prereq"></span>前置</span>
            <span class="gleg-item"><span class="gleg-line assoc"></span>关联</span>
            <span class="gleg-item"><span class="gleg-line extend"></span>扩展</span>
          </div>
        </div>

        <div class="candidate-cards">
          <div
            v-for="(cn, ci) in path.candidate_nodes"
            :key="'cand-' + cn.knowledge_node_id"
            class="candidate-ghost-card"
          >
            <span class="cand-num">{{ ci + 1 }}</span>
            <div class="cand-info">
              <span class="cand-name">{{ cn.name || cn.knowledge_node_id }}</span>
              <div class="cand-meta">
                <span v-if="cn.category" class="cand-cat" :style="{ color: categoryColors[cn.category] }">
                  {{ categoryLabels[cn.category] || cn.category }}
                </span>
                <span class="cand-dur">⏱ {{ cn.suggested_duration_minutes || 30 }}min</span>
              </div>
            </div>
            <span class="cand-badge">待定</span>
          </div>
        </div>
      </div>
    </div>

    <!-- ═══════ 调整历史抽屉 ═══════ -->
    <a-drawer v-model:visible="adjustmentDrawerVisible" title="路径调整历史" :width="420" placement="right">
      <div v-if="adjustmentHistory.length === 0" style="text-align:center;padding:40px;color:#9ca3af;">
        暂无调整记录
      </div>
      <a-timeline v-else>
        <a-timeline-item
          v-for="log in adjustmentHistory"
          :key="log.id"
          :color="log.trigger_event === 'node_passed' ? 'var(--color-success)' : 'var(--color-warning)'"
        >
          <template #dot>
            <CheckCircleFilled v-if="log.trigger_event === 'node_passed'" style="font-size:16px;color:var(--color-success);" />
            <ReloadOutlined v-else style="font-size:16px;color:var(--color-warning);" />
          </template>
          <div class="log-item">
            <div class="log-header">
              <a-tag :color="log.trigger_event === 'node_passed' ? 'success' : 'warning'" size="small">
                {{ log.trigger_event === 'node_passed' ? '节点通过' : '分支通过' }}
              </a-tag>
              <span class="log-version">v{{ log.path_version }}</span>
              <span class="log-time">{{ log.created_at?.slice(0, 16) || '' }}</span>
            </div>
            <p v-if="log.summary" class="log-summary">{{ log.summary }}</p>
            <div v-if="log.adjustments?.length" class="log-adjustments">
              <div v-for="(adj, i) in log.adjustments" :key="i" class="adj-row">
                <a-tag :color="adj.action === 'skip' ? 'default' : adj.action === 'insert' ? 'green' : adj.action === 'deepen' ? 'orange' : 'blue'" size="small">
                  {{ adj.action === 'skip' ? '跳过' : adj.action === 'insert' ? '插入' : adj.action === 'reorder' ? '排序' : adj.action === 'deepen' ? '深入' : adj.action === 'compress' ? '压缩' : adj.action }}
                </a-tag>
                <span>{{ adj.reason }}</span>
              </div>
            </div>
          </div>
        </a-timeline-item>
      </a-timeline>
    </a-drawer>
  </div>
</template>

<style scoped>
/* ═════════════════════════════════════════════════════════
   Design System — Scholarly Modern
   学术现代主义：沉静、温润、有书卷气
   ═════════════════════════════════════════════════════════ */
.learning-root {
  /* 使用全局 tokens.css 设计系统 */
}

/* ═══════════════════════════════════════════
   Layout — 三段式（有候选时）/ 两段式（无候选时）
   ═══════════════════════════════════════════ */
.learning-root.has-path {
  display: flex;
  gap: 28px;
  align-items: flex-start;
}

/* 左侧：路径概览迷你导航 */
.path-overview {
  width: 200px;
  flex-shrink: 0;
  position: sticky;
  top: 24px;
}

/* 中间：主内容（时间轴） */
.main-content {
  flex: 1;
  min-width: 0;
}

/* 右侧：候选面板 */
.candidate-sidebar {
  width: 370px;
  flex-shrink: 0;
  position: sticky;
  top: 24px;
}

/* ═══════════════════════════════════════════
   左侧路径概览迷你导航
   ═══════════════════════════════════════════ */
.overview-card {
  background: var(--color-bg-card);
  border: 1px solid var(--color-border-light);
  border-radius: 14px;
  padding: 20px 16px;
}

/* 进度环 */
.overview-ring {
  position: relative;
  width: 80px;
  height: 80px;
  margin: 0 auto 16px;
}

.ring-svg {
  width: 100%;
  height: 100%;
  transform: rotate(-90deg);
}

.ring-progress {
  transition: stroke-dashoffset 0.8s cubic-bezier(0.4, 0, 0.2, 1);
}

.ring-inner {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
}

.ring-percent {
  font-size: 18px;
  font-weight: 700;
  color: var(--color-text-primary);
  font-variant-numeric: tabular-nums;
}

/* 统计小方块 */
.overview-stats {
  display: flex;
  justify-content: center;
  gap: 8px;
  margin-bottom: 18px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--color-border-light);
}

.ostat {
  display: flex;
  flex-direction: column;
  align-items: center;
  min-width: 48px;
}

.ostat-val {
  font-size: 15px;
  font-weight: 700;
  color: var(--color-text-primary);
}

.ostat-val.sub {
  font-size: 13px;
  color: var(--color-text-secondary);
}

.ostat-label {
  font-size: 10px;
  color: var(--color-text-muted);
  text-transform: uppercase;
  letter-spacing: 0.5px;
  margin-top: 2px;
}

/* 节点快览列表 */
.overview-nodes {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin-bottom: 14px;
  max-height: 280px;
  overflow-y: auto;
}

.ov-node {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 8px;
  border-radius: 6px;
  cursor: pointer;
  transition: background 0.15s;
}

.ov-node:hover { background: var(--color-bg-hover); }

.ov-node.ov-locked {
  opacity: 0.4;
  cursor: default;
}
.ov-node.ov-locked:hover { background: transparent; }

.ov-dot {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  background: var(--color-bg-hover);
  border: 1.5px solid var(--color-border);
}

.ov-node.ov-done .ov-dot { background: var(--color-success-light); border-color: var(--color-success); }
.ov-node.ov-active .ov-dot { background: var(--color-primary-500); border-color: var(--color-primary-500); }

.ov-name {
  font-size: 12px;
  color: var(--color-text-secondary);
  line-height: 1.3;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ov-node.ov-active .ov-name {
  color: var(--color-text-primary);
  font-weight: 600;
}

/* 图例 */
.overview-legend {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
}

.leg-item {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 10px;
  color: var(--color-text-muted);
}

.leg-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}

.leg-dot.done { background: var(--color-success); }
.leg-dot.active { background: var(--color-primary-500); }
.leg-dot.locked { background: var(--color-border); }

/* ═══════════════════════════════════════════
   顶部标题栏
   ═══════════════════════════════════════════ */
.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 28px;
}

.header-left {
  display: flex;
  align-items: baseline;
  gap: 14px;
}

.header-left h2 {
  margin: 0;
  font-size: 24px;
  font-weight: 700;
  color: var(--color-text-primary);
  letter-spacing: -0.3px;
}

.header-subtitle {
  font-size: 15px;
  color: var(--color-text-muted);
  font-weight: 400;
}

.header-tag {
  margin: 0;
}

.header-actions {
  display: flex;
  gap: 8px;
}

/* ═══════════════════════════════════════════
   进度条
   ═══════════════════════════════════════════ */
.progress-section {
  margin-bottom: 24px;
  padding: 20px 24px;
  background: var(--color-bg-card);
  border: 1px solid var(--color-border-light);
  border-radius: 14px;
}

.progress-stats {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
}

.progress-label {
  font-size: 13px;
  color: var(--color-text-secondary);
  font-weight: 500;
  letter-spacing: 0.3px;
  text-transform: uppercase;
}

.progress-text {
  font-size: 15px;
  color: var(--color-primary-500);
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

/* ═══════════════════════════════════════════
   动态路径提示
   ═══════════════════════════════════════════ */
.dynamic-tip {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 18px;
  margin-bottom: 32px;
  background: var(--color-primary-50);
  border: 1px solid transparent;
  border-left: 3px solid var(--color-primary-500);
  border-radius: 0 10px 10px 0;
  font-size: 13px;
  color: var(--color-text-secondary);
  line-height: 1.6;
}

.dynamic-tip-icon {
  font-size: 16px;
  flex-shrink: 0;
  opacity: 0.7;
}

.dynamic-tip-text strong {
  color: var(--color-text-primary);
  font-weight: 600;
}

/* ═══════════════════════════════════════════
   空状态
   ═══════════════════════════════════════════ */
.empty-state {
  text-align: center;
  padding: 100px 24px;
}

.empty-icon {
  font-size: 64px;
  color: var(--color-border);
  margin-bottom: 20px;
}

.empty-state h3 {
  margin: 0 0 10px;
  font-size: 20px;
  color: var(--color-text-primary);
  font-weight: 600;
}

.empty-state p {
  color: var(--color-text-muted);
  margin: 0 0 28px;
  font-size: 15px;
}

/* ═══════════════════════════════════════════
   时间轴系统
   ═══════════════════════════════════════════ */
.timeline { padding: 0; }

/* ── 章节分组 ── */
.chapter-group {
  margin-bottom: 28px;
}

.chapter-header {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 18px;
  background: var(--color-bg-hover);
  border: 1px solid var(--color-border-light);
  border-radius: 12px;
  cursor: pointer;
  user-select: none;
  transition: all 0.2s;
  margin-bottom: 4px;
}

.chapter-header:hover {
  background: var(--color-bg-card);
  border-color: var(--color-border);
  box-shadow: 0 2px 8px rgba(0,0,0,0.03);
}

.chapter-header.ch-active {
  border-color: var(--color-primary-500);
  background: var(--color-primary-50);
  box-shadow: 0 0 0 1px var(--focus-ring-color);
}

.ch-caret {
  font-size: 10px;
  color: var(--color-text-muted);
  transition: transform 0.2s;
  width: 14px;
  flex-shrink: 0;
}

.ch-icon { font-size: 16px; flex-shrink: 0; }

.ch-name {
  font-size: 15px;
  font-weight: 650;
  color: var(--color-text-primary);
  flex: 1;
}

.ch-progress {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-primary-500);
  background: var(--color-bg-card);
  padding: 3px 12px;
  border-radius: 20px;
  border: 1px solid var(--color-border-light);
  font-variant-numeric: tabular-nums;
}

.tl-row {
  display: flex;
  gap: 0;
}

/* 圆点 + 连接线 */
.tl-left {
  width: 44px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
}

.tl-dot {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  z-index: 1;
  transition: all 0.35s cubic-bezier(0.4, 0, 0.2, 1);
  position: relative;
}

.tl-dot.tl-done {
  background: var(--color-success-light);
  border: 2px solid var(--color-success);
}

.tl-dot.tl-active {
  background: var(--color-primary-500);
  border: 2px solid var(--color-primary-500);
  box-shadow: 0 0 0 6px var(--focus-ring-color);
  animation: dotPulse 2.5s ease-in-out infinite;
}

@keyframes dotPulse {
  0%, 100% { box-shadow: 0 0 0 4px var(--focus-ring-color); }
  50% { box-shadow: 0 0 0 10px rgba(91,110,138,0.03); }
}

.tl-dot.tl-locked {
  background: var(--color-bg-hover);
  border: 2px solid var(--color-border);
}

/* 连接线 */
.tl-line {
  width: 2px;
  flex: 1;
  min-height: 20px;
  margin: 6px 0;
  border-radius: 1px;
  transition: background 0.4s;
}

.tl-line.line-done { background: var(--color-success); }
.tl-line.line-pending { background: var(--color-border); }

/* ═══════════════════════════════════════════
   节点卡片
   ═══════════════════════════════════════════ */
.tl-right {
  flex: 1;
  min-width: 0;
  padding-bottom: 12px;
}

.tl-card {
  background: var(--color-bg-card);
  border-radius: 14px;
  border: 1px solid var(--color-border-light);
  margin-left: 20px;
  transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
  overflow: hidden;
  position: relative;
}

/* 卡片左侧色条 */
.tl-card::before {
  content: '';
  position: absolute;
  left: 0;
  top: 12px;
  bottom: 12px;
  width: 3px;
  border-radius: 0 2px 2px 0;
  background: transparent;
  transition: background 0.25s;
}

.tl-card.card-active::before { background: var(--color-primary-500); }
.tl-card.card-branching::before { background: var(--color-warning); }

/* done */
.tl-card.card-done {
  opacity: 0.85;
}
.tl-card.card-done:hover {
  border-color: var(--color-primary-500);
  opacity: 1;
  cursor: pointer;
}

/* active */
.tl-card.card-active {
  border-color: var(--color-primary-500);
  box-shadow: 0 0 0 1px var(--focus-ring-color), 0 4px 20px rgba(91,110,138,0.06);
  cursor: pointer;
}
.tl-card.card-active:hover {
  box-shadow: 0 0 0 1px var(--focus-ring-color), 0 8px 30px rgba(91,110,138,0.1);
  transform: translateY(-1px);
}

/* branching */
.tl-card.card-branching {
  border-color: var(--color-warning);
  box-shadow: 0 0 0 1px rgba(200,132,60,0.06), 0 4px 16px rgba(200,132,60,0.04);
  cursor: pointer;
}
.tl-card.card-branching:hover {
  box-shadow: 0 0 0 1px rgba(200,132,60,0.1), 0 8px 24px rgba(200,132,60,0.08);
  transform: translateY(-1px);
}

/* locked */
.tl-card.card-locked {
  opacity: 0.45;
  cursor: default;
  filter: grayscale(0.3);
}

/* ── 卡片内部 ── */
.card-body {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 18px 22px;
  gap: 20px;
}

.card-main { flex: 1; min-width: 0; }

.card-title-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 8px;
  flex-wrap: wrap;
}

.card-num {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-text-muted);
  font-variant-numeric: tabular-nums;
  flex-shrink: 0;
  min-width: 24px;
}

.card-name {
  font-size: 16px;
  font-weight: 650;
  color: var(--color-text-primary);
  letter-spacing: -0.2px;
}

.card-source {
  font-size: 10px;
  color: var(--color-primary-500);
  background: var(--color-primary-50);
  padding: 3px 8px;
  border-radius: 5px;
  font-weight: 600;
  white-space: nowrap;
  letter-spacing: 0.2px;
}

.card-depth {
  font-size: 10px;
  padding: 3px 8px;
  border-radius: 5px;
  font-weight: 650;
  white-space: nowrap;
  letter-spacing: 0.3px;
}

.card-depth.deep { color: #b0702e; background: var(--color-warning-light); }
.card-depth.basic { color: #4a7c65; background: var(--color-success-light); }

.card-meta {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.meta-category {
  font-size: 11px;
  font-weight: 650;
  padding: 3px 10px;
  border-radius: 5px;
  white-space: nowrap;
  letter-spacing: 0.2px;
}

.meta-duration {
  font-size: 12px;
  color: var(--color-text-muted);
}

.meta-desc {
  font-size: 12px;
  color: var(--color-text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 220px;
}

/* 卡片操作区 */
.card-actions {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 10px;
  flex-shrink: 0;
}

.card-btn { white-space: nowrap; }

.locked-hint {
  font-size: 12px;
  color: var(--color-text-muted);
  display: flex;
  align-items: center;
  gap: 5px;
  opacity: 0.6;
}

/* ── 补强分支条 ── */
.branch-strip {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 22px;
  background: var(--color-warning-light);
  border-top: 1px solid rgba(200,132,60,0.12);
  font-size: 13px;
  color: #8b5e2e;
  cursor: pointer;
  transition: all 0.2s;
}

.branch-strip:hover {
  background: #fdf0df;
  padding-left: 26px;
}

/* ═══════════════════════════════════════════
   右侧候选面板
   ═══════════════════════════════════════════ */
.candidate-panel {
  padding: 26px;
  background: var(--color-bg-card);
  border: 1px solid var(--color-border-light);
  border-radius: 14px;
}

.candidate-panel-header {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
}

.candidate-panel-icon { font-size: 18px; }

.candidate-panel-title {
  font-size: 16px;
  font-weight: 650;
  color: var(--color-text-primary);
}

.candidate-panel-tip {
  font-size: 13px;
  color: var(--color-text-muted);
  margin: 0 0 22px 0;
  line-height: 1.7;
  padding-bottom: 18px;
  border-bottom: 1px solid var(--color-border-light);
}

.candidate-panel-tip strong {
  color: var(--color-primary-500);
  font-weight: 600;
}

/* ── 关系图 ── */
.relation-graph {
  margin-bottom: 20px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--color-border-light);
}

.graph-svg {
  width: 100%;
  height: auto;
  display: block;
  margin-bottom: 10px;
}

/* 边 */
.graph-edge {
  transition: all 0.3s;
}

.graph-edge.edge-prereq {
  stroke: var(--color-primary-500);
  stroke-width: 1.8;
  stroke-dasharray: none;
  opacity: 0.5;
}

.graph-edge.edge-assoc {
  stroke: var(--color-text-muted);
  stroke-width: 1.2;
  stroke-dasharray: 4 3;
  opacity: 0.4;
}

.graph-edge.edge-extend {
  stroke: var(--color-warning);
  stroke-width: 1;
  stroke-dasharray: 2 4;
  opacity: 0.35;
}

/* 节点组 */
.graph-node-group {
  cursor: pointer;
}

.graph-node-circle {
  fill-opacity: 0.85;
  stroke-width: 2;
  stroke-opacity: 0.9;
  transition: r 0.25s ease, fill-opacity 0.25s;
}

.graph-node-group:hover .graph-node-circle {
  r: 11;
  fill-opacity: 1;
}

/* hover 光晕 */
.graph-node-halo {
  fill: none;
  stroke-width: 1;
  stroke-opacity: 0;
  transition: r 0.3s ease, stroke-opacity 0.3s;
}

.graph-node-group:hover .graph-node-halo {
  r: 16;
  stroke-width: 1.5;
  stroke-opacity: 0.25;
}

/* 节点标签 */
.graph-node-label {
  font-size: 10px;
  fill: var(--color-text-muted);
  transition: fill 0.2s;
  pointer-events: none;
  user-select: none;
}

.graph-node-group:hover .graph-node-label {
  fill: var(--color-text-primary);
  font-weight: 600;
}

/* 图例 */
.graph-legend {
  display: flex;
  gap: 14px;
  flex-wrap: wrap;
}

.gleg-item {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 10px;
  color: var(--color-text-muted);
}

.gleg-line {
  width: 16px;
  height: 0;
  border-top-width: 1.5px;
  flex-shrink: 0;
}

.gleg-line.prereq {
  border-top-style: solid;
  border-top-color: var(--color-primary-500);
  opacity: 0.5;
}

.gleg-line.assoc {
  border-top-style: dashed;
  border-top-color: var(--color-text-muted);
  opacity: 0.5;
}

.gleg-line.extend {
  border-top-style: dotted;
  border-top-color: var(--color-warning);
  border-top-width: 2px;
  opacity: 0.5;
}

.candidate-cards {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.candidate-ghost-card {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 13px 16px;
  background: var(--color-bg-hover);
  border: 1px solid transparent;
  border-radius: 10px;
  transition: all 0.2s;
  cursor: default;
}

.candidate-ghost-card:hover {
  background: var(--color-bg-card);
  border-color: var(--color-border);
  box-shadow: 0 2px 8px rgba(0,0,0,0.03);
}

.cand-num {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: var(--color-bg-card);
  border: 1px solid var(--color-border);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 650;
  color: var(--color-text-muted);
  flex-shrink: 0;
}

.cand-info {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
  flex: 1;
}

.cand-name {
  font-size: 14px;
  font-weight: 550;
  color: var(--color-text-secondary);
  line-height: 1.4;
}

.cand-meta {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 12px;
}

.cand-cat {
  font-weight: 650;
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 4px;
}

.cand-dur { color: var(--color-text-muted); }

.cand-badge {
  font-size: 11px;
  color: var(--color-text-muted);
  background: var(--color-bg-card);
  border: 1px solid var(--color-border-light);
  padding: 3px 10px;
  border-radius: 5px;
  flex-shrink: 0;
  font-weight: 500;
}

/* ═══════════════════════════════════════════
   评估区域
   ═══════════════════════════════════════════ */
.assessment-section { margin-top: 8px; }

.assessment-card {
  background: var(--color-bg-card);
  border: 1px solid var(--color-border-light);
  border-radius: 14px;
  padding: 24px;
}

.dimension-scores h4 {
  margin-bottom: 14px;
  font-size: 16px;
  color: var(--color-text-primary);
}

.dim-row {
  display: flex;
  align-items: center;
  margin-bottom: 10px;
}

.dim-label {
  width: 100px;
  font-size: 13px;
  color: var(--color-text-secondary);
  flex-shrink: 0;
}

.assess-trigger {
  text-align: center;
  padding: 56px 24px;
  background: var(--color-bg-card);
  border: 1px solid var(--color-border-light);
  border-radius: 14px;
}

.assess-trigger h3 {
  margin: 0 0 10px;
  font-size: 20px;
  color: var(--color-text-primary);
}
.assess-trigger p {
  color: var(--color-text-muted);
  margin: 0 0 24px;
  font-size: 15px;
}

/* ═══════════════════════════════════════════
   调整历史
   ═══════════════════════════════════════════ */
.log-item { font-size: 13px; }
.log-header { display: flex; align-items: center; gap: 8px; margin-bottom: 4px; }
.log-version { color: var(--color-primary-500); font-weight: 600; font-size: 12px; }
.log-time { color: var(--color-text-muted); font-size: 12px; }
.log-summary { margin: 4px 0 8px; color: var(--color-text-secondary); line-height: 1.6; }
.log-adjustments { margin-top: 4px; }
.adj-row { display: flex; align-items: center; gap: 8px; margin-bottom: 4px; font-size: 13px; }

/* ═══════════════════════════════════════════
   响应式
   ═══════════════════════════════════════════ */
@media (max-width: 1100px) {
  /* 缩小三栏间距 */
  .learning-root.has-path {
    gap: 20px;
  }
  .path-overview {
    width: 170px;
  }
  .candidate-sidebar {
    width: 280px;
  }
}

@media (max-width: 900px) {
  .learning-root.has-path {
    flex-direction: column;
    gap: 24px;
  }
  .path-overview {
    width: 100%;
    position: static;
  }
  /* 窄屏下概览卡片改为横排 */
  .overview-card {
    display: flex;
    align-items: center;
    gap: 16px;
    padding: 14px 18px;
  }
  .overview-ring {
    width: 52px;
    height: 52px;
    margin: 0;
    flex-shrink: 0;
  }
  .ring-percent { font-size: 14px; }
  .overview-stats {
    flex-direction: row;
    gap: 16px;
    margin: 0;
    padding: 0 12px;
    border: none;
    border-left: 1px solid var(--color-border-light);
    border-right: 1px solid var(--color-border-light);
  }
  .overview-nodes { display: none; }
  .overview-legend { display: none; }

  .main-content,
  .candidate-sidebar {
    flex: 1 1 auto;
    width: 100%;
    position: static;
  }
}
</style>
