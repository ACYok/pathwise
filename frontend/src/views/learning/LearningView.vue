<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  ApartmentOutlined,
  BookOutlined,
  CheckCircleFilled,
  ClockCircleOutlined,
  EditOutlined,
  LockFilled,
  PlayCircleFilled,
  ReloadOutlined,
  RocketOutlined,
  SafetyCertificateOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons-vue";
import { message, Modal } from "ant-design-vue";
import { h } from "vue";
import { listCourses, type CourseItem } from "@/api/courses";
import { getProfileDashboard, type ProfileDashboardData } from "@/api/profile";
import {
  adjustPath,
  getCourseProgress,
  getCurrentPath,
  planPath,
  setGoalCompletionDecision,
  type CourseProgress,
  type LearningPath,
  type PathNode,
} from "@/api/path";
import { getCourseAssessment, type CourseAssessmentResult } from "@/api/assessment";
import { getGraphData, type GraphData } from "@/api/knowledgeGraph";
import {
  getSelfAssessmentStatus,
  saveSelfAssessment,
  type SelfAssessmentLevel,
} from "@/api/mastery";
import { getLearningGoalProgress } from "@/lib/learningGoalProgress";
import { getPathAdjustmentSuccessMessage } from "@/lib/pathAdjustment";
import { buildRecommendedLearningActions, type RecommendedLearningAction } from "@/lib/recommendedLearningActions";
import { buildLearningPathRoute, type LearningPathRouteNode } from "@/lib/learningPathGraph";
import { buildNodeStudyLocation, isCompletedLearningNode } from "@/lib/learningNodeMode";
import { getProfileCompletionGate } from "@/lib/profileCompletionGate";
import { isPathRequestFailure } from "@/lib/learningPathLoad";
import { useCourseStore } from "@/stores/course";

const route = useRoute();
const router = useRouter();
const courseStore = useCourseStore();
const courseId = ref(Number(route.params.courseId) || 0);
const courses = ref<CourseItem[]>([]);
const coursesLoaded = ref(false);
const coursesError = ref(false);
const hasCourses = computed(() => courses.value.length > 0);

function goToCourses() {
  router.push("/courses");
}
const path = ref<LearningPath | null>(null);
const progress = ref<CourseProgress | null>(null);
const graph = ref<GraphData>({ nodes: [], edges: [] });
const assessment = ref<CourseAssessmentResult | null>(null);
const profileDashboard = ref<ProfileDashboardData | null>(null);
const profileChecked = ref(false);
const pathLoadFailed = ref(false);
const loading = ref(false);
const adjusting = ref(false);
const masterySelfAssessmentVisible = ref(false);
const selfAssessmentSubmitting = ref(false);
const selfAssessmentItems = ref<Array<{
  knowledge_node_id: string;
  name: string;
  category: string;
  chapter_name?: string;
  level: SelfAssessmentLevel;
  confidence: number;
}>>([]);

const masteryLevelOptions: Array<{ value: SelfAssessmentLevel; label: string; hint: string }> = [
  { value: "unknown", label: "不了解", hint: "需要从基础学起" },
  { value: "heard", label: "听过", hint: "知道概念但不熟" },
  { value: "weak", label: "薄弱", hint: "学过但容易错" },
  { value: "basic", label: "基本掌握", hint: "能完成常规题" },
  { value: "mastered", label: "熟练", hint: "可快速复习" },
];

const completedNodes = computed(() =>
  path.value?.nodes.filter((node) => isCompletedLearningNode(node)) || [],
);
const currentNode = computed(() => {
  if (path.value?.goal_coverage?.fully_completed) return null;
  if (path.value?.goal_completion_decision === "finish_at_threshold") return null;
  return path.value?.nodes.find((node) => node.status === "active" || node.status === "branching")
    || path.value?.nodes.find((node) => node.status !== "locked" && !isCompletedLearningNode(node))
    || null;
});
const goalProgress = computed(() => getLearningGoalProgress(path.value));
const progressPercent = computed(() => goalProgress.value.progressPercent);
const requiredCompletedCount = computed(() => goalProgress.value.requiredCompleted);
const goalPendingCount = computed(() => goalProgress.value.pendingRequired);
const optionalSupplementCount = computed(() => goalProgress.value.optionalCount);
const goalAchieved = computed(() => goalProgress.value.goalAchieved);
const thresholdPercent = computed(() => goalProgress.value.thresholdPercent);
const thresholdMet = computed(() => goalProgress.value.thresholdMet);
const fullyCompleted = computed(() => goalProgress.value.fullyCompleted);
const remainingRequiredCount = computed(() => goalProgress.value.remainingRequiredCount);
const needsCompletionDecision = computed(() => goalProgress.value.needsCompletionDecision);
const hasGoalContract = computed(() => goalProgress.value.hasGoalContract);
const optionalNodeNames = computed(() => goalProgress.value.optionalNodeNames);
const progressTitle = computed(() => hasGoalContract.value ? "\u76ee\u6807\u8fbe\u6210\u5ea6" : "\u8def\u5f84\u8fdb\u5ea6");
const completedStatLabel = computed(() => hasGoalContract.value ? "\u5df2\u8fbe\u6210" : "\u5df2\u5b8c\u6210");
const pendingStatLabel = computed(() => hasGoalContract.value ? "\u76ee\u6807\u5185\u5f85\u5b66" : "\u8def\u5f84\u5f85\u5b66");
const optionalStatLabel = computed(() => hasGoalContract.value ? "\u53ef\u9009\u8865\u5145" : "\u5019\u9009\u8865\u5145");
const currentProgressText = computed(() => `${progressTitle.value} ${progressPercent.value}%`);
const optionalNodesNotice = computed(() => {
  if (!optionalNodeNames.value.length) return "本次目标内没有剩余必学节点，后续内容可按兴趣自主拓展。";
  return `以下可选节点不再是本次目标的必学内容：${optionalNodeNames.value.join("、")}`;
});
const goalAchievedDescription = computed(() => {
  const goal = goalProgress.value.goalText ? `「${goalProgress.value.goalText}」` : "本次学习目标";
  return `你已满足${goal}，目标内必学节点已经完成。${optionalNodesNotice.value}`;
});
const goalProgressHint = computed(() => {
  if (!hasGoalContract.value) return "\u5f53\u524d\u8def\u5f84\u672a\u7ed1\u5b9a\u5b66\u4e60\u76ee\u6807\uff0c\u8fdb\u5ea6\u6309\u5f53\u524d\u8def\u5f84\u8282\u70b9\u8ba1\u7b97\u3002\u91cd\u65b0\u89c4\u5212\u5e76\u9009\u62e9\u5b66\u4e60\u76ee\u6807\u540e\uff0c\u5c06\u4f7f\u7528\u76ee\u6807\u5185\u5fc5\u9700\u77e5\u8bc6\u70b9\u7edf\u8ba1\u3002";
  if (fullyCompleted.value) return "目标内任务已全部完成，后续内容可作为拓展或复习。";
  if (needsCompletionDecision.value) {
    return `已达到本次目标阈值 ${thresholdPercent.value}%，还剩 ${remainingRequiredCount.value} 个目标内任务可冲刺 100%。`;
  }
  if (thresholdMet.value) return `已达到本次目标阈值 ${thresholdPercent.value}%，正在继续完成 100%。`;
  return `距离本次目标阈值 ${thresholdPercent.value}% 还差 ${goalPendingCount.value} 个目标内任务。`;
});
const primaryActionText = computed(() => goalAchieved.value ? "回顾达成节点" : currentNode.value ? "继续学习" : "回顾已学");
const currentPanelTitle = computed(() => goalAchieved.value ? "目标达成" : "当前学习");
const currentPanelSubtitle = computed(() => goalAchieved.value ? "已满足学习目标" : currentNode.value?.chapter_name || "个性化课程");
const learningCount = computed(() => goalAchieved.value
  ? 0
  : path.value?.nodes.filter((node) => node.status === "active" || node.status === "branching").length || 0,
);
const latestCompletedNode = computed(() =>
  [...completedNodes.value].sort((a, b) => b.order_index - a.order_index)[0] || null,
);
const primaryActionNode = computed(() => currentNode.value || latestCompletedNode.value);
const recommendedLearningActions = computed(() => buildRecommendedLearningActions({
  courseId: courseId.value,
  nodes: path.value?.nodes || [],
  assessment: assessment.value,
}));
const selfAssessmentProgress = computed(() => {
  const total = selfAssessmentItems.value.length;
  if (!total) return 0;
  const assessed = selfAssessmentItems.value.filter((item) => item.level !== "unknown").length;
  return Math.round((assessed / total) * 100);
});
const profileGate = computed(() =>
  getProfileCompletionGate(profileDashboard.value?.profile, profileChecked.value),
);
const requiresProfileCollection = computed(() => profileGate.value.checked && !profileGate.value.ready);

const strategyLabels: Record<string, string> = {
  quick_review: "快速复习",
  reinforce: "补强学习",
  practice_heavy: "实践优先",
  exam_heavy: "题库巩固",
  deep: "深入学习",
  standard: "标准学习",
};
const pathNodeMap = computed(() => {
  const map = new Map<string, PathNode>();
  path.value?.nodes.forEach((node) => map.set(node.knowledge_node_id, node));
  return map;
});

const learningPathRoute = computed(() => buildLearningPathRoute({
  path: path.value,
  graph: graph.value,
  currentNodeId: currentNode.value?.knowledge_node_id,
  limit: 8,
  courseId: courseId.value,
}));
const currentIndex = computed(() => {
  if (!path.value || !currentNode.value) return -1;
  return path.value.nodes.findIndex((node) => node.id === currentNode.value?.id);
});
const nextNode = computed(() => {
  if (!path.value || currentIndex.value < 0) return null;
  return path.value.nodes.slice(currentIndex.value + 1).find((node) => !isCompletedLearningNode(node)) || null;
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
      label: branching ? "完成个性化补强学习" : "完成资源学习、智径互动课堂与练习",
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

function goToStudy(node = primaryActionNode.value) {
  if (!node || node.status === "locked") return;
  router.push(buildNodeStudyLocation(courseId.value, node));
}

function goToRecommendedAction(action: RecommendedLearningAction) {
  if (!action.location) return;
  router.push(action.location);
}

function handlePathRouteNodeClick(node: LearningPathRouteNode) {
  const pathNode = node.pathNodeId
    ? path.value?.nodes.find((item) => item.id === node.pathNodeId)
    : pathNodeMap.value.get(node.id);
  if (pathNode && pathNode.status !== "locked") goToStudy(pathNode);
}
function goToProfileCollection() {
  router.push("/profile/chat");
}

async function fetchAll() {
  if (!courseId.value) {
    path.value = null;
    progress.value = null;
    graph.value = { nodes: [], edges: [] };
    assessment.value = null;
    profileDashboard.value = null;
    profileChecked.value = false;
    return;
  }
  loading.value = true;
  profileChecked.value = false;
  pathLoadFailed.value = false;
  try {
    const [pathRes, progressRes, graphRes, assessmentRes, profileRes] = await Promise.all([
      getCurrentPath(courseId.value).catch(() => null),
      getCourseProgress(courseId.value).catch(() => null),
      getGraphData(courseId.value, true).catch(() => null),
      getCourseAssessment(courseId.value).catch(() => null),
      getProfileDashboard(courseId.value).catch(() => null),
    ]);
    pathLoadFailed.value = isPathRequestFailure(pathRes);
    path.value = pathRes?.data?.code === 0 ? pathRes.data.data : null;
    progress.value = progressRes?.data?.code === 0 ? progressRes.data.data : null;
    if (graphRes?.data?.code === 0 && graphRes.data.data) graph.value = graphRes.data.data;
    if (assessmentRes?.data?.code === 0) assessment.value = assessmentRes.data.data;
    profileDashboard.value = profileRes?.data?.code === 0 && profileRes.data.data
      ? profileRes.data.data
      : null;
    profileChecked.value = profileRes?.data?.code === 0;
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
      coursesLoaded.value = true;
      coursesError.value = false;
    } else {
      coursesError.value = true;
    }
  } catch {
    courses.value = [];
    coursesError.value = true;
  }
}

async function retryCourses() {
  loading.value = true;
  try {
    await fetchCourses();
    await fetchAll();
  } finally {
    loading.value = false;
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

function levelFromStatus(status?: string, score = 0): SelfAssessmentLevel {
  if (status === "mastered" || score >= 0.85) return "mastered";
  if (status === "weak") return "weak";
  if (status === "learning" || score >= 0.55) return "basic";
  return "unknown";
}

function buildSelfAssessmentItemsFromGraph() {
  selfAssessmentItems.value = graph.value.nodes.map((node) => ({
    knowledge_node_id: node.id,
    name: node.name,
    category: node.category,
    chapter_name: node.chapter_name || "",
    level: levelFromStatus(node.mastery_status, node.mastery_score || 0),
    confidence: 3,
  }));
}

async function startPlanningWithSelfAssessment() {
  if (!courseId.value) return;
  if (profileChecked.value && !profileGate.value.ready) {
    message.info("请先完成画像采集，再生成学习路径。");
    goToProfileCollection();
    return;
  }
  loading.value = true;
  try {
    const [graphRes, statusRes] = await Promise.all([
      getGraphData(courseId.value, true).catch(() => null),
      getSelfAssessmentStatus(courseId.value).catch(() => null),
    ]);
    if (graphRes?.data?.code === 0 && graphRes.data.data) graph.value = graphRes.data.data;
    const statusItems = statusRes?.data?.code === 0 ? statusRes.data.data?.items || [] : [];
    if (statusItems.length) {
      selfAssessmentItems.value = statusItems.map((item) => ({
        knowledge_node_id: item.knowledge_node_id,
        name: item.name,
        category: item.category,
        chapter_name: item.chapter_name || "",
        level: levelFromStatus(item.mastery_status, item.mastery_score),
        confidence: item.assessed ? 4 : 3,
      }));
    } else {
      buildSelfAssessmentItemsFromGraph();
    }
    if (!selfAssessmentItems.value.length) {
      message.warning("请先构建课程知识图谱，再进行路径规划。");
      return;
    }
    masterySelfAssessmentVisible.value = true;
  } finally {
    loading.value = false;
  }
}

async function submitSelfAssessmentAndPlan() {
  if (!courseId.value) return;
  selfAssessmentSubmitting.value = true;
  try {
    const { data } = await saveSelfAssessment(
      courseId.value,
      selfAssessmentItems.value.map((item) => ({
        knowledge_node_id: item.knowledge_node_id,
        level: item.level,
        confidence: item.confidence,
      })),
    );
    if (data.code !== 0) {
      message.error(data.message || "知识点摸底保存失败");
      return;
    }
    masterySelfAssessmentVisible.value = false;
    message.success("知识点摸底已保存，正在生成个性化路径");
    await createPath();
  } catch {
    message.error("知识点摸底保存失败");
  } finally {
    selfAssessmentSubmitting.value = false;
  }
}

function regeneratePath() {
  if (profileChecked.value && !profileGate.value.ready) {
    message.info("请先完成画像采集，再重新规划学习路径。");
    goToProfileCollection();
    return;
  }
  Modal.confirm({
    title: "重新生成学习路径？",
    icon: () => h(EditOutlined),
    content: "系统会基于最新学习画像和知识点摸底重新规划课程节点，请确认后继续。",
    okText: "重新生成",
    cancelText: "取消",
    onOk: startPlanningWithSelfAssessment,
  });
}

async function handleAdjust() {
  if (!path.value) return;
  adjusting.value = true;
  try {
    const { data } = await adjustPath(path.value.id);
    if (data.code === 0 && data.data?.adjusted) {
      message.success(getPathAdjustmentSuccessMessage(data.data));
      await fetchAll();
    } else message.info(data.data?.reason || "当前路径无需调整");
  } catch {
    message.error("路径调整失败");
  } finally {
    adjusting.value = false;
  }
}

async function handleGoalDecision(decision: "continue_to_full" | "finish_at_threshold") {
  if (!path.value) return;
  loading.value = true;
  try {
    const { data } = await setGoalCompletionDecision(path.value.id, decision);
    if (data.code === 0 && data.data) {
      path.value = data.data;
      message.success(decision === "continue_to_full" ? "已继续冲刺 100%" : "已按当前达标状态结束目标");
      await fetchAll();
    } else {
      message.error(data.message || "目标状态更新失败");
    }
  } catch {
    message.error("目标状态更新失败");
  } finally {
    loading.value = false;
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
          <a-button v-if="requiresProfileCollection" type="primary" size="large" @click="goToProfileCollection">
            完成画像采集
          </a-button>
          <template v-else>
            <a-button v-if="path" :loading="adjusting" @click="handleAdjust"><ReloadOutlined />调整路径</a-button>
            <a-button v-if="path && primaryActionNode" type="primary" @click="goToStudy()"><PlayCircleFilled />{{ primaryActionText }}</a-button>
            <a-button v-else-if="path && goalAchieved" type="primary" disabled><CheckCircleFilled />目标已达成</a-button>
            <a-button v-else type="primary" size="large" @click="startPlanningWithSelfAssessment">生成学习路径</a-button>
          </template>
        </div>
      </header>

      <section v-if="requiresProfileCollection && !loading" class="profile-required surface">
        <div class="profile-required__icon"><ApartmentOutlined /></div>
        <div>
          <h2>{{ profileGate.title }}</h2>
          <p>{{ profileGate.description }}</p>
        </div>
        <a-button type="primary" size="large" @click="goToProfileCollection">
          {{ profileGate.actionText }}
        </a-button>
      </section>

      <template v-else-if="path">
        <section class="stats-card surface">
          <div class="stat progress-stat">
            <div class="stat-icon green"><ApartmentOutlined /></div>
            <div>
              <span>{{ progressTitle }}</span>
              <strong>{{ progressPercent }}%</strong>
              <small class="goal-progress-hint">{{ goalProgressHint }}</small>
              <div v-if="needsCompletionDecision" class="goal-decision-actions">
                <a-button size="small" type="primary" @click="handleGoalDecision('continue_to_full')">继续完成 100%</a-button>
                <a-button size="small" @click="handleGoalDecision('finish_at_threshold')">按当前达标结束</a-button>
              </div>
            </div>
            <div class="mini-progress"><i :style="{ width: `${progressPercent}%` }" /></div>
          </div>
          <div class="stat"><div class="stat-icon green"><CheckCircleFilled /></div><div><span>{{ completedStatLabel }}</span><strong>{{ requiredCompletedCount }}</strong></div></div>
          <div class="stat"><div class="stat-icon amber"><ClockCircleOutlined /></div><div><span>学习中</span><strong>{{ learningCount }}</strong></div></div>
          <div class="stat"><div class="stat-icon gray"><LockFilled /></div><div><span>{{ pendingStatLabel }}</span><strong>{{ goalPendingCount }}</strong></div></div>
          <div class="stat"><div class="stat-icon green"><ClockCircleOutlined /></div><div><span>{{ optionalStatLabel }}</span><strong>{{ optionalSupplementCount }}</strong></div></div>
        </section>
        <div class="dashboard-grid">
          <section class="graph-card surface">
            <div class="section-head">
              <div><h2>知识图谱 · 学习路径</h2><p>展示已学回顾、当前学习与后续知识节点</p></div>
              <span class="path-window">{{ learningPathRoute.nodes.length }} 个路径节点</span>
            </div>
            <div class="graph-legend">
              <span><i class="dot review" />已学回顾</span><span><i class="dot learning" />当前学习</span><span><i class="dot reinforcement" />补强练习</span><span><i class="dot locked" />后续节点</span>
            </div>
            <div class="path-route-stage">
              <a-empty v-if="!learningPathRoute.nodes.length" :description="goalAchieved ? '目标已达成，可选补充不再必学' : '暂无后续学习节点'" class="graph-empty" />
              <div v-else class="path-route-scroll">
                <svg
                  class="path-route-svg"
                  :viewBox="`0 0 ${learningPathRoute.width} ${learningPathRoute.height}`"
                  :style="{ minWidth: `${learningPathRoute.width}px` }"
                  role="img"
                  aria-label="已学、当前与后续学习路径"
                >
                  <defs>
                    <marker id="route-arrow" markerWidth="12" markerHeight="12" refX="9" refY="6" orient="auto">
                      <path d="M2,2 L10,6 L2,10 Z" fill="#5ba6d8" />
                    </marker>
                  </defs>
                  <path
                    v-for="edge in learningPathRoute.edges"
                    :key="edge.id"
                    class="route-edge"
                    :d="edge.path"
                    marker-end="url(#route-arrow)"
                  />
                  <g
                    v-for="node in learningPathRoute.nodes"
                    :key="node.id"
                    :class="['route-node', node.status, { clickable: node.status === 'review' || node.status === 'learning' || node.status === 'reinforcement' }]"
                    :transform="`translate(${node.x}, ${node.y})`"
                    @click="handlePathRouteNodeClick(node)"
                  >
                    <title>{{ node.fullLabel }}</title>
                    <circle class="route-ring" r="42" />
                    <circle class="route-core" r="34" />
                    <text class="route-seq" y="-4" text-anchor="middle">{{ node.sequence }}</text>
                    <text class="route-status" y="16" text-anchor="middle">
                      {{ node.status === "review" ? "回顾" : node.status === "reinforcement" ? "补强中" : node.status === "learning" ? "学习中" : node.status === "candidate" ? "可选" : "待解锁" }}
                    </text>
                    <text class="route-label" y="64" text-anchor="middle">{{ node.label }}</text>
                    <text class="route-meta" y="86" text-anchor="middle">
                      {{ node.durationMinutes ? `${node.durationMinutes} 分钟` : strategyLabels[node.strategy || ""] || "个性化任务" }}
                    </text>
                  </g>
                </svg>
              </div>
            </div>
          </section>

          <aside class="current-card surface">
            <div class="section-head compact"><div><h2>{{ currentPanelTitle }}</h2><p>{{ currentPanelSubtitle }}</p></div></div>
            <template v-if="currentNode">
              <div class="current-title"><h3>{{ currentNode.knowledge_node_name }}</h3><span>学习中</span></div>
              <div class="current-progress"><b>{{ currentProgressText }}</b><i><em :style="{ width: `${progressPercent}%` }" /></i></div>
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
            <template v-else-if="goalAchieved">
              <div class="goal-achieved-card">
                <CheckCircleFilled />
                <h3>学习目标已达成</h3>
                <p>{{ goalAchievedDescription }}</p>
                <div v-if="optionalNodeNames.length" class="optional-node-list">
                  <b>不再必学的可选节点</b>
                  <i v-for="item in optionalNodeNames" :key="item">{{ item }}</i>
                </div>
                <a-button v-if="latestCompletedNode" type="primary" size="large" block @click="goToStudy(latestCompletedNode)"><PlayCircleFilled />回顾达成节点</a-button>
              </div>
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
                <h3>{{ goalAchieved ? "可选巩固动作" : "推荐学习动作" }}</h3>
                <div v-for="action in recommendedLearningActions" :key="action.kind">
                  <BookOutlined v-if="action.kind === 'review'" />
                  <ThunderboltOutlined v-else-if="action.kind === 'practice'" />
                  <SafetyCertificateOutlined v-else />
                  <span>{{ action.description }}</span>
                  <button :disabled="!action.location" @click="goToRecommendedAction(action)">{{ action.cta }}</button>
                </div>
              </div>
            </div>
            <div v-if="goalAchieved" class="ai-tip goal-achieved-tip"><CheckCircleFilled />已满足本次目标。{{ optionalNodesNotice }}</div>
            <div v-else class="ai-tip"><ThunderboltOutlined />先补强 {{ diagnosticItems[0]?.label }}，再继续后续节点，预计可提升 <b>18%</b> 学习效率</div>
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

      <section v-else-if="!loading && coursesError" class="empty-path surface">
        <ReloadOutlined />
        <h2>课程列表加载失败</h2>
        <p>请检查网络连接后重试。</p>
        <a-button type="primary" size="large" :loading="loading" @click="retryCourses">重新加载</a-button>
      </section>

      <section v-else-if="!loading && coursesLoaded && !hasCourses" class="empty-path surface">
        <BookOutlined />
        <h2>还没有选择课程</h2>
        <p>请先去课程中心创建或选择课程，再生成学习路径。</p>
        <a-button type="primary" size="large" @click="goToCourses">去课程中心</a-button>
      </section>

      <section v-else-if="!loading && pathLoadFailed" class="empty-path surface">
        <ReloadOutlined />
        <h2>学习路径加载失败</h2>
        <p>网络或服务暂时不可用，现有学习进度会保留，请重新加载。</p>
        <a-button type="primary" size="large" :loading="loading" @click="fetchAll">重新加载</a-button>
      </section>

      <section v-else-if="!loading" class="empty-path surface">
        <ApartmentOutlined />
        <h2>生成你的个性化学习路径</h2>
        <p>系统将先完成知识点摸底，再结合学习画像、课程知识图谱与目标规划学习顺序。</p>
        <a-button type="primary" size="large" @click="startPlanningWithSelfAssessment">开始规划</a-button>
      </section>
    </a-spin>

    <a-modal
      v-model:open="masterySelfAssessmentVisible"
      width="820px"
      title="知识点摸底"
      ok-text="保存并生成路径"
      cancel-text="稍后再说"
      :confirm-loading="selfAssessmentSubmitting"
      @ok="submitSelfAssessmentAndPlan"
    >
      <div class="self-assessment-panel">
        <div class="self-assessment-summary">
          <div>
            <b>先标记你对课程知识点的熟悉程度</b>
            <span>这些自评会写入掌握度档案，直接影响路径中的快速复习、补强和学习顺序。</span>
          </div>
          <a-progress type="circle" :percent="selfAssessmentProgress" :size="64" />
        </div>
        <div class="self-assessment-list">
          <div
            v-for="item in selfAssessmentItems"
            :key="item.knowledge_node_id"
            class="self-assessment-row"
          >
            <div class="self-assessment-node">
              <strong>{{ item.name }}</strong>
              <span>{{ item.chapter_name || item.category || "课程知识点" }}</span>
            </div>
            <a-radio-group v-model:value="item.level" button-style="solid" size="small" class="self-assessment-options">
              <a-radio-button
                v-for="option in masteryLevelOptions"
                :key="option.value"
                :value="option.value"
                :title="option.hint"
              >
                {{ option.label }}
              </a-radio-button>
            </a-radio-group>
          </div>
        </div>
      </div>
    </a-modal>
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
.goal-progress-hint { display: block; max-width: 280px; margin-top: 4px; color: #5f6d65; font-size: 12px; line-height: 1.45; }
.goal-decision-actions { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
.dashboard-grid { display: grid; grid-template-columns: minmax(0, 1fr) 360px; gap: 16px; }
.graph-card, .diagnosis-card { padding: 20px; }.current-card, .milestone-card { padding: 20px; }
.section-head { justify-content: space-between; margin-bottom: 12px; }
.section-head h2 { margin: 0; font-size: 19px; }.section-head p { margin: 4px 0 0; font-size: 12px; }.section-head.compact { align-items: flex-start; }
.path-window { padding: 4px 10px; color: #247a4f; background: #edf7f1; border: 1px solid #cfe6d8; border-radius: 999px; font-size: 12px; }
.graph-legend { justify-content: flex-end; gap: 18px; margin-bottom: 10px; color: #718078; font-size: 12px; }
.dot { width: 8px; height: 8px; display: inline-block; margin-right: 5px; border-radius: 50%; }.dot.mastered { background: #35a667; }.dot.review { background: #4b9b6d; }.dot.learning { background: #ef9b24; }.dot.reinforcement { background: #e07b16; }.dot.locked { background: #aeb8b2; }.dot.candidate { background: #3498db; }
.path-route-stage { height: 430px; position: relative; overflow: hidden; background: radial-gradient(circle at 1px 1px, #dfe8e3 1px, transparent 0) 0 0 / 28px 28px, #fbfcfd; border: 1px solid #edf1ef; border-radius: 10px; }
.path-route-scroll { width: 100%; height: 100%; overflow-x: auto; overflow-y: hidden; }
.path-route-svg { width: 100%; height: 100%; display: block; }
.graph-empty { height: 100%; display: grid; place-items: center; }
.route-edge { fill: none; stroke: #8bc7ef; stroke-width: 3; stroke-linecap: round; stroke-dasharray: 8 8; }
.route-node { color: #6b7a72; cursor: default; }.route-node.clickable { cursor: pointer; }
.route-ring { fill: rgba(255,255,255,.88); stroke: #dde7e2; stroke-width: 8; filter: drop-shadow(0 8px 16px rgba(22, 55, 38, .10)); }
.route-core { fill: #fff; stroke: #b8c6d2; stroke-width: 2; }
.route-seq { fill: #4e5c55; font-size: 20px; font-weight: 800; }
.route-status { fill: #7b8982; font-size: 12px; }
.route-label { fill: #18241e; font-size: 14px; font-weight: 700; }
.route-meta { fill: #7a8880; font-size: 12px; }
.route-node.review .route-ring { stroke: rgba(75, 155, 109, .20); }.route-node.review .route-core { stroke: #4b9b6d; }.route-node.review .route-seq, .route-node.review .route-status { fill: #28764e; }
.route-node.learning .route-ring { stroke: rgba(22, 134, 83, .22); }.route-node.learning .route-core { stroke: #168653; }.route-node.learning .route-seq, .route-node.learning .route-status { fill: #168653; }
.route-node.reinforcement .route-ring { stroke: rgba(224, 123, 22, .24); }.route-node.reinforcement .route-core { stroke: #e07b16; }.route-node.reinforcement .route-seq, .route-node.reinforcement .route-status { fill: #c8640d; }
.route-node.candidate .route-ring { stroke: rgba(52, 152, 219, .18); }.route-node.candidate .route-core { stroke: #5ba6d8; }.route-node.candidate .route-seq, .route-node.candidate .route-status { fill: #2d7fb6; }
.route-node.locked .route-ring { stroke: rgba(174,184,178,.24); }.route-node.locked .route-core { stroke: #aeb8b2; }
.current-card { min-height: 478px; }.current-title { justify-content: space-between; margin: 28px 0 14px; }.current-title h3 { margin: 0; font-size: 23px; }.current-title span { padding: 4px 10px; color: #168653; background: #eaf6ef; border-radius: 20px; font-size: 12px; }
.current-progress { gap: 12px; margin-bottom: 18px; color: #168653; }.current-progress i { flex: 1; height: 6px; background: #e6ece8; border-radius: 6px; overflow: hidden; }.current-progress em { display: block; width: 65%; height: 100%; background: #168653; }
.task-list { border: 1px solid #e1e8e4; border-radius: 9px; overflow: hidden; }.task-list div { display: grid; grid-template-columns: 24px 1fr auto; align-items: center; gap: 8px; min-height: 48px; padding: 0 12px; border-bottom: 1px solid #edf1ef; color: #68766e; }.task-list div:last-child { border: 0; }.task-list b { font-size: 12px; font-weight: 500; }.task-list .done { color: #168653; }.task-list .active { color: #168653; background: #f2faf5; }.task-num { width: 20px; height: 20px; display: grid; place-items: center; color: #fff; background: #168653; border-radius: 50%; font-size: 11px; }
.current-meta { color: #7c8982; font-size: 12px; }.next-node { gap: 10px; margin-top: 12px; padding: 12px; border: 1px solid #e2e9e5; border-radius: 8px; }.next-node span { color: #7c8982; }.next-node b { flex: 1; }
.goal-achieved-card { margin-top: 26px; display: flex; flex-direction: column; gap: 12px; color: #405047; }.goal-achieved-card > span { color: #168653; font-size: 42px; }.goal-achieved-card h3 { margin: 0; font-size: 24px; }.goal-achieved-card p { margin: 0; line-height: 1.7; color: #526058; }.optional-node-list { display: flex; flex-wrap: wrap; gap: 8px; padding: 12px; background: #f5fbf7; border: 1px solid #dbeae2; border-radius: 8px; }.optional-node-list b { flex: 0 0 100%; color: #5f6d65; font-size: 12px; }.optional-node-list i { padding: 3px 9px; color: #17663f; background: #fff; border: 1px solid #cfe3d7; border-radius: 999px; font-style: normal; font-size: 12px; }.diagnosis-card { min-height: 300px; }.diagnosis-body { display: grid; grid-template-columns: 1fr 1.15fr; gap: 26px; }.diagnosis-body h3 { margin: 0 0 14px; font-size: 15px; }.weakness { padding-right: 24px; border-right: 1px solid #e8edea; }.score-row { display: grid; grid-template-columns: 90px 1fr 40px; align-items: center; gap: 10px; margin: 13px 0; color: #59675f; }.score-row i { height: 6px; background: #e8ecea; border-radius: 8px; overflow: hidden; }.score-row em { display: block; height: 100%; background: #ef9b24; border-radius: inherit; }
.recommendations > div { display: grid; grid-template-columns: 22px 1fr auto; align-items: center; gap: 8px; min-height: 42px; border-bottom: 1px solid #edf1ef; }.recommendations button { padding: 4px 12px; color: #168653; background: #fff; border: 1px solid #8bc4a5; border-radius: 6px; cursor: pointer; }.recommendations button:disabled { color: #9aa7a0; border-color: #d7dfdb; cursor: not-allowed; }
.ai-tip { margin-top: 16px; padding: 11px 14px; color: #815515; background: #fff8e9; border: 1px solid #f2d8a6; border-radius: 8px; }.goal-achieved-tip { color: #17663f; background: #edf8f1; border-color: #cfe6d8; }.ai-tip b { color: #e78512; }
.milestone-card { min-height: 300px; }.milestone-body { gap: 24px; }.progress-ring { --progress: 0deg; width: 120px; height: 120px; flex: 0 0 auto; display: grid; place-items: center; border-radius: 50%; background: conic-gradient(#168653 var(--progress), #e6ebe8 0); position: relative; }.progress-ring::after { content: ""; position: absolute; inset: 10px; background: #fff; border-radius: 50%; }.progress-ring span { position: relative; z-index: 1; font-size: 24px; font-weight: 800; }
.milestones { flex: 1; }.milestones div { display: grid; grid-template-columns: 20px 1fr auto; gap: 8px; padding: 8px 0; color: #7a8780; }.milestones .done { color: #168653; }.milestones .active { color: #ef9518; }.milestones b { font-size: 11px; font-weight: 500; }.reward { margin-top: 18px; padding: 12px; color: #835719; border: 1px solid #f0dcc0; border-radius: 8px; }.reward b { color: #e88a13; }
.regenerate { margin-top: 14px; color: #7b8781; background: transparent; border: 0; cursor: pointer; }
.profile-required { max-width: 780px; margin: 72px auto; padding: 34px 36px; display: grid; grid-template-columns: 58px minmax(0, 1fr) auto; align-items: center; gap: 22px; }
.profile-required__icon { width: 58px; height: 58px; display: grid; place-items: center; color: #168653; background: #eaf6ef; border-radius: 14px; font-size: 28px; }
.profile-required h2 { margin: 0 0 8px; font-size: 23px; }
.profile-required p { margin: 0; color: #66756d; line-height: 1.7; }
.empty-path { max-width: 680px; margin: 80px auto; padding: 72px 32px; text-align: center; }.empty-path > span { color: #168653; font-size: 60px; }.empty-path h2 { margin: 20px 0 8px; }.empty-path p { margin: 0 0 28px; color: #718078; }
.self-assessment-panel { display: flex; flex-direction: column; gap: 16px; }
.self-assessment-summary { display: flex; align-items: center; justify-content: space-between; gap: 18px; padding: 16px 18px; background: #f5fbf7; border: 1px solid #dbeae2; border-radius: 10px; }
.self-assessment-summary div { display: flex; flex-direction: column; gap: 5px; }
.self-assessment-summary b { color: #17211c; font-size: 15px; }
.self-assessment-summary span { color: #66756d; font-size: 13px; line-height: 1.6; }
.self-assessment-list { max-height: min(520px, 58vh); overflow: auto; border: 1px solid #e4ebe7; border-radius: 10px; }
.self-assessment-row { display: grid; grid-template-columns: minmax(160px, 1fr) auto; align-items: center; gap: 14px; min-height: 68px; padding: 12px 14px; border-bottom: 1px solid #edf2ef; }
.self-assessment-row:last-child { border-bottom: 0; }
.self-assessment-node { min-width: 0; display: flex; flex-direction: column; gap: 3px; }
.self-assessment-node strong { color: #17211c; font-size: 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.self-assessment-node span { color: #7a8880; font-size: 12px; }
.self-assessment-options { white-space: nowrap; }
@media (max-width: 1180px) { .stats-card { grid-template-columns: repeat(3, 1fr); }.stat { border-bottom: 1px solid #edf1ef; }.dashboard-grid { grid-template-columns: 1fr; }.current-card, .milestone-card { min-height: auto; } }
@media (max-width: 760px) { .profile-required { grid-template-columns: 1fr; text-align: center; justify-items: center; }.self-assessment-row { grid-template-columns: 1fr; align-items: stretch; }.self-assessment-options { white-space: normal; } }
</style>
