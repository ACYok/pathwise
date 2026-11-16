<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  ApartmentOutlined,
  ArrowLeftOutlined,
  BookOutlined,
  CheckCircleFilled,
  ClockCircleOutlined,
  CodeOutlined,
  FileTextOutlined,
  FormOutlined,
  PauseCircleOutlined,
  PlayCircleFilled,
  ReadOutlined,
  SafetyCertificateOutlined,
  SyncOutlined,
  ThunderboltOutlined,
  VideoCameraOutlined,
} from "@ant-design/icons-vue";
import { message } from "ant-design-vue";
import client from "@/api/client";
import { getCurrentPath, generateBranchContent, type LearningPath, type PathNode } from "@/api/path";
import {
  evaluateBranchWithQuiz,
  evaluateNodeWithQuiz,
  type CodePracticeResult,
  type NodeEvaluationResult,
  type QuizResult,
} from "@/api/assessment";
import {
  generatePersonalizedClassroom,
  getPersonalizedClassroomStatus,
  recordClassroomEvent,
  type ClassroomRunResponse,
} from "@/api/classroom";
import { resolveClassroomUrl } from "@/api/openmaic";
import {
  generateResources,
  getGenerationStatus,
  getNodeResources,
  type GenerationStatus,
  type ResourceItem,
} from "@/api/resource";
import { renderMarkdown } from "@/utils/markdown";
import { getResourceVideoUrl } from "@/utils/resourceMedia";
import { getVideoGenerationFeedback } from "@/utils/resourceGeneration";
import MindMapViewer from "@/components/resource/MindMapViewer.vue";
import QuizViewer from "@/components/resource/QuizViewer.vue";
import CodePracticeCard from "@/components/assessment/CodePracticeCard.vue";
import {
  buildAssessmentAnswerReviewItems,
  buildAssessmentTutoringEvent,
  getAssessmentQuestionAnswer,
  isAssessmentAnswerCorrect,
  resolveAssessmentSubmissionTarget,
  resolveAssessmentSubmitReadiness,
  type AssessmentAnswerReviewItem,
} from "@/lib/assessmentTutoring";
import { isLockedLearningNode, isReviewModeRequested, type NodeStudyStage } from "@/lib/learningNodeMode";
import {
  buildNodeResourceTabs,
  buildResourcePreferenceRows,
  findMissingResourceTypes,
  firstNodeResourceTab,
  orderResourcesByPlan,
  type ResourceFilterResult,
} from "@/lib/plannedResources";
import {
  buildResourceQualityBadge,
  buildResourceQualitySummary,
  type ResourceQualityBadge,
} from "@/lib/resourceQuality";
import {
  canStartOpenmaicClassroom,
  findOpenmaicClassroomResource,
  getOpenmaicClassroomUrl,
} from "@/lib/openmaicResourceBundle";
import { getLearningGoalProgress } from "@/lib/learningGoalProgress";
import { hasPollingExhausted, shouldCancelResourcePoll, shouldRegenerateResources } from "@/lib/resourceRegeneration";
import { canEnterStudyStage, nextStudyStage } from "@/lib/studyStages";
import { useCourseStore } from "@/stores/course";
import { useTutorContextStore } from "@/stores/tutor";

type StudyStage = NodeStudyStage;

const route = useRoute();
const router = useRouter();
const courseStore = useCourseStore();
const tutorContextStore = useTutorContextStore();
const courseId = computed(() => Number(route.params.courseId) || 0);
const nodeId = computed(() => Number(route.params.nodeId));
const isReviewMode = computed(() => isReviewModeRequested(route.query, node.value));
const isBranch = computed(() => !isReviewMode.value && (route.query.branch === "1" || node.value?.status === "branching"));

const loading = ref(true);
const node = ref<PathNode | null>(null);
const currentPath = ref<LearningPath | null>(null);
const branchContent = ref("");
const resources = ref<ResourceItem[]>([]);
const resourceFilter = ref<ResourceFilterResult | null>(null);
const resourcesLoading = ref(false);
const resourceRetrying = ref(false);
const resourceStatus = ref<GenerationStatus | null>(null);
const resourceErrorMessage = ref("");
const activeStage = ref<StudyStage>("concept");
const activeResource = ref("doc");
const completedStages = ref<Set<StudyStage>>(new Set());
const classroomLoading = ref(false);
const classroomError = ref(false);
const classroomStatus = ref("");
const classroomProgressPercent = ref(0);
const classroomProgressStep = ref("queued");
const classroomProgressMessage = ref("");
const classroomScenesGenerated = ref<number | null>(null);
const classroomTotalScenes = ref<number | null>(null);
const classroomUrl = ref("");
const classroomResourceId = ref<number | null>(null);
const classroomViewedRecorded = ref(false);
const codeResult = ref<CodePracticeResult | null>(null);
const quizQuestions = ref<any[]>([]);
const quizAnswers = ref<Record<number, string>>({});
const evaluating = ref(false);
const evaluation = ref<NodeEvaluationResult | null>(null);
const assessmentReviewItems = ref<AssessmentAnswerReviewItem[]>([]);
const studyTime = ref(0);
const sessionPaused = ref(false);
let timer: ReturnType<typeof setInterval> | null = null;
let sessionId: number | null = null;
let classroomPoll: ReturnType<typeof setInterval> | null = null;
let classroomPollAttempts = 0;
let resourcePoll: ReturnType<typeof setInterval> | null = null;

const enableClassroom = import.meta.env.VITE_ENABLE_CLASSROOM !== "false";
const classroomStage: { key: StudyStage; label: string } = { key: "classroom", label: "智径互动课堂" };
const stages: Array<{ key: StudyStage; label: string }> = [
  { key: "concept", label: "概念学习" },
  ...(enableClassroom ? [classroomStage] : []),
  { key: "practice", label: "实践练习" },
  { key: "assessment", label: "学习评估" },
];
const allResourceTabs = [
  { key: "doc", label: "讲解文档", icon: FileTextOutlined },
  { key: "mindmap", label: "思维导图", icon: ApartmentOutlined },
  { key: "video", label: "视频", icon: VideoCameraOutlined },
  { key: "quiz", label: "练习题", icon: FormOutlined },
  { key: "code", label: "代码案例", icon: CodeOutlined },
];
const reinforcementResourceTab = { key: "reinforcement", label: "个性化巩固材料", icon: ThunderboltOutlined };
const resourceTabs = computed(() => buildNodeResourceTabs(
  allResourceTabs,
  node.value?.resource_plan || [],
  isBranch.value ? reinforcementResourceTab : null,
));

const categoryLabels: Record<string, string> = {
  concept: "概念",
  technique: "技术",
  algorithm: "算法",
  theory: "理论",
  tool: "工具",
};
const dimensionLabels: Record<string, string> = {
  concept_understanding: "概念理解",
  detail_recall: "细节记忆",
  application: "应用能力",
  overall_mastery: "整体掌握",
  concept_completeness: "体系完整性",
  practical_ability: "实践能力",
};

const formattedTime = computed(() => {
  const hours = Math.floor(studyTime.value / 3600);
  const minutes = Math.floor((studyTime.value % 3600) / 60);
  const seconds = studyTime.value % 60;
  return hours
    ? `${hours}:${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`
    : `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
});
const stageIndex = computed(() => stages.findIndex((stage) => stage.key === activeStage.value));
const courseName = computed(() => courseStore.activeCourse?.name || "当前课程");
const progressPercent = computed(() => isReviewMode.value
  ? 100
  : evaluation.value?.passed
    ? 100
    : Math.round(((stageIndex.value + 0.35) / stages.length) * 100),
);
const nextStageLabel = computed(() => stages[stageIndex.value + 1]?.label || "完成学习");
const classroomResource = computed(() => findOpenmaicClassroomResource(resources.value));
const hasSavedClassroom = computed(() => Boolean(classroomResource.value || classroomUrl.value));
const visibleStages = computed(() => {
  if (!isReviewMode.value) return stages;
  return hasSavedClassroom.value
    ? stages.filter((stage) => stage.key === "concept" || stage.key === "classroom")
    : stages.filter((stage) => stage.key === "concept");
});
const nodeStateLabel = computed(() => isReviewMode.value ? "\u56de\u987e\u4e2d" : "\u5b66\u4e60\u4e2d");
const panelTitle = computed(() => isReviewMode.value ? "\u77e5\u8bc6\u5185\u5bb9\u56de\u987e" : stages[stageIndex.value]?.label || "\u6982\u5ff5\u5b66\u4e60");
const panelDescription = computed(() => {
  if (isReviewMode.value) {
    return "\u6d4f\u89c8\u5df2\u5b8c\u6210\u8282\u70b9\u7684\u77e5\u8bc6\u70b9\u4ecb\u7ecd\u548c\u5b66\u4e60\u8d44\u6e90\uff0c\u672c\u6b21\u56de\u987e\u4e0d\u4f1a\u89e6\u53d1\u8bc4\u4f30\u6216\u6539\u53d8\u5b66\u4e60\u8fdb\u5ea6\u3002";
  }
  if (activeStage.value === "concept") return "\u5b8c\u6210\u6838\u5fc3\u8d44\u6e90\u5b66\u4e60\u540e\u8fdb\u5165 AI \u4e92\u52a8\u8bfe\u5802";
  if (activeStage.value === "classroom") return "\u8ddf\u968f AI \u8bb2\u5e08\u5b8c\u6210\u53ef\u89c6\u5316\u7406\u89e3\u4e0e\u4e92\u52a8\u6f14\u793a";
  if (activeStage.value === "practice") return "\u901a\u8fc7\u4ee3\u7801\u64cd\u4f5c\u9a8c\u8bc1\u7406\u89e3\u5e76\u8bad\u7ec3\u5b9e\u8df5\u80fd\u529b";
  return "\u63d0\u4ea4\u8bc4\u4f30\u540e\uff0c\u7cfb\u7edf\u5c06\u66f4\u65b0\u638c\u63e1\u5ea6\u4e0e\u540e\u7eed\u5b66\u4e60\u8def\u5f84";
});
const currentResource = computed(() => resources.value.find((resource) => resource.resource_type === activeResource.value));
const currentResourceQuality = computed(() => currentResource.value ? buildResourceQualitySummary(currentResource.value) : null);
const videoGenerationFeedback = computed(() => getVideoGenerationFeedback(resourceStatus.value));
const showVideoGenerationFeedback = computed(() =>
  activeResource.value === "video"
  && videoGenerationFeedback.value.kind !== "idle"
  && (!currentResource.value || !getResourceVideoUrl(currentResource.value)),
);
const strategyLabels: Record<string, string> = {
  quick_review: "快速复习",
  reinforce: "补强学习",
  practice_heavy: "实践优先",
  exam_heavy: "题库巩固",
  deep: "深入学习",
  standard: "标准学习",
};
const classroomProgressStepLabels: Record<string, string> = {
  queued: "任务排队",
  running: "生成中",
  initializing: "初始化课堂任务",
  researching: "检索补充素材",
  generating_outlines: "规划课堂场景",
  generating_scenes: "生成互动场景",
  generating_media: "生成媒体素材",
  generating_tts: "生成语音讲解",
  generate_scene_content: "生成互动场景",
  persist_classroom: "保存课堂",
  persisting: "保存课堂",
  completed: "生成完成",
  failed: "生成失败",
};
const resourceTypeLabels: Record<string, string> = {
  doc: "文档",
  mindmap: "导图",
  video: "视频",
  quiz: "题库",
  code: "代码",
};
const taskTypeLabels: Record<string, string> = {
  diagnostic_review: "诊断复习",
  remediation: "补弱任务",
  project_practice: "项目实践",
  exam_drill: "刷题巩固",
  deep_dive: "深入理解",
  core_learning: "核心学习",
};
const recommendedResourceLabels = computed(() =>
  (node.value?.resource_plan || []).map((item) => resourceTypeLabels[item] || item),
);
const taskProfile = computed(() => node.value?.task_profile || {});
const taskTypeLabel = computed(() =>
  taskTypeLabels[taskProfile.value.task_type || ""] || "个性化任务",
);
const taskRequiredLabel = computed(() =>
  taskProfile.value.required === false ? "诊断通过可跳过" : "必学任务",
);
const taskResourcePreviewLabels = computed(() => recommendedResourceLabels.value.slice(0, 4));
const hiddenResourceCount = computed(() => Math.max(0, recommendedResourceLabels.value.length - taskResourcePreviewLabels.value.length));
const resourcePreferenceStatusLabels: Record<string, string> = {
  recommended: "推荐展示",
  weakened: "弱化",
  skipped: "跳过",
};
const resourcePreferenceRows = computed(() =>
  buildResourcePreferenceRows(
    node.value?.resource_plan || [],
    resourceFilter.value || taskProfile.value.resource_filter,
    resourceTypeLabels,
  ),
);
const activeLearningPath = computed(() => evaluation.value?.path || currentPath.value);
const goalProgress = computed(() => getLearningGoalProgress(activeLearningPath.value));
const goalAchieved = computed(() => Boolean(evaluation.value?.passed && goalProgress.value.goalAchieved));
const optionalNodeNames = computed(() => goalProgress.value.optionalNodeNames);
const optionalNodesNotice = computed(() => {
  if (!optionalNodeNames.value.length) return "本次目标内没有剩余必学节点，后续内容可按兴趣自主拓展。";
  return `可选补充「${optionalNodeNames.value.join("、")}」不再是本次目标的必学内容。`;
});
const goalAchievedDescription = computed(() => {
  const goal = goalProgress.value.goalText ? `「${goalProgress.value.goalText}」` : "本次学习目标";
  return `你已满足${goal}。${optionalNodesNotice.value}`;
});
const evaluationResultTitle = computed(() => {
  if (!evaluation.value) return "";
  return goalAchieved.value
    ? `学习目标已达成 · ${evaluation.value.score} 分`
    : `${evaluation.value.passed ? "评估通过" : "需要补强"} · ${evaluation.value.score} 分`;
});
const evaluationResultSubtitle = computed(() => goalAchieved.value
  ? goalAchievedDescription.value
  : evaluation.value?.understanding_summary || "",
);
const assessmentCorrectCount = computed(() => assessmentReviewItems.value.filter((item) => item.isCorrect).length);
const classroomProgressStepLabel = computed(() =>
  classroomProgressStepLabels[classroomProgressStep.value] || classroomProgressStep.value || "生成中",
);
const classroomSceneProgressText = computed(() => {
  if (classroomTotalScenes.value != null && classroomTotalScenes.value > 0) {
    return `${classroomScenesGenerated.value ?? 0}/${classroomTotalScenes.value} 个场景`;
  }
  if (classroomScenesGenerated.value != null) {
    return `已生成 ${classroomScenesGenerated.value} 个场景`;
  }
  return "等待场景规划";
});
const footerStatusText = computed(() => goalAchieved.value
  ? "已满足本次学习目标，可选补充不再必学"
  : `本次学习计时 · ${formattedTime.value}`,
);
const completionButtonText = computed(() => goalAchieved.value ? "查看目标达成结果" : "查看更新后的课程路径");
const goals = computed(() => {
  if (goalAchieved.value) {
    return [
      { label: "已满足本次学习目标", done: true, active: false },
      { label: optionalNodesNotice.value, done: true, active: false },
      { label: "可返回课程路径查看达成结果", done: true, active: false },
    ];
  }
  if (isReviewMode.value) {
    return [
      { label: "\u67e5\u770b\u77e5\u8bc6\u70b9\u4ecb\u7ecd", done: true, active: false },
      { label: "\u6d4f\u89c8\u5df2\u6709\u5b66\u4e60\u8d44\u6e90", done: true, active: false },
      { label: "\u4fdd\u6301\u5b66\u4e60\u8282\u70b9\u72b6\u6001\u4e0d\u53d8", done: true, active: false },
    ];
  }
  return [
    { label: "\u7406\u89e3\u5f53\u524d\u77e5\u8bc6\u70b9\u7684\u6838\u5fc3\u6982\u5ff5", done: completedStages.value.has("concept"), active: activeStage.value === "concept" },
    { label: "\u80fd\u591f\u5b8c\u6210\u4ee3\u7801\u5b9e\u8df5\u4e0e\u5e94\u7528", done: completedStages.value.has("practice"), active: activeStage.value === "practice" },
    { label: "\u901a\u8fc7\u5b66\u4e60\u8bc4\u4f30\u5e76\u66f4\u65b0\u8def\u5f84", done: Boolean(evaluation.value?.passed), active: activeStage.value === "assessment" },
  ];
});

function getResource(type: string) {
  return resources.value.find((resource) => resource.resource_type === type);
}

function getResourceQualityBadge(type: string): ResourceQualityBadge | null {
  const resource = getResource(type);
  return resource ? buildResourceQualityBadge(resource) : null;
}

function syncSavedClassroomUrl() {
  const resource = classroomResource.value;
  const url = getOpenmaicClassroomUrl(resource);
  if (url) {
    classroomUrl.value = url;
    if (resource?.id && classroomResourceId.value !== resource.id) {
      classroomResourceId.value = resource.id;
      classroomViewedRecorded.value = false;
    }
  }
}

function renderedResource(resource?: ResourceItem) {
  if (!resource?.content) return "";
  return renderMarkdown(resource.content);
}

function hasLegacyVideoResource(items: ResourceItem[]) {
  return items.some((resource) => resource.resource_type === "video" && !getResourceVideoUrl(resource));
}

function missingGeneratedResourceTypes(items: ResourceItem[]) {
  const availableTypes = new Set<string>();
  items.forEach((resource) => {
    if (resource.resource_type === "video") {
      if (getResourceVideoUrl(resource)) availableTypes.add("video");
      return;
    }
    availableTypes.add(resource.resource_type);
  });
  return findMissingResourceTypes(resourceTabs.value, [...availableTypes], ["reinforcement"]);
}

function updateCompleted(stage: StudyStage) {
  completedStages.value = new Set([...completedStages.value, stage]);
}

async function startSession() {
  if (!courseId.value) return;
  try {
    const { data } = await client.post("/api/statistics/session/start", null, {
      params: { course_id: courseId.value, node_id: nodeId.value },
    });
    if (data.code === 0 && data.data) sessionId = data.data.session_id;
  } catch {
    sessionId = null;
  }
  timer = setInterval(() => {
    if (!sessionPaused.value) studyTime.value += 1;
  }, 1000);
}

async function stopSession() {
  if (timer) clearInterval(timer);
  timer = null;
  if (!sessionId) return;
  try {
    await client.post(`/api/statistics/session/${sessionId}/stop`, null, {
      params: { duration_seconds: studyTime.value },
    });
  } catch {
    // Session persistence should not block navigation.
  }
  sessionId = null;
}

function clearResourcePoll() {
  if (resourcePoll) clearInterval(resourcePoll);
  resourcePoll = null;
}

async function refreshGeneratedResources() {
  if (!node.value || !courseId.value) return [];
  const result = await getNodeResources(
    node.value.knowledge_node_id,
    courseId.value,
    node.value.knowledge_node_name,
  );
  resourceFilter.value = result.data.data?.resource_filter || null;
  resources.value = orderResourcesByPlan(result.data.data?.resources || [], node.value?.resource_plan || []);
  syncSavedClassroomUrl();
  if (activeStage.value === "assessment" && !quizQuestions.value.length) {
    quizQuestions.value = extractQuiz();
  }
  return resources.value;
}

function startResourcePoll() {
  clearResourcePoll();
  resourcePoll = setInterval(async () => {
    if (!node.value) return;
    try {
      const status = await getGenerationStatus(node.value.knowledge_node_id, courseId.value);
      resourceStatus.value = status.data.data || null;

      if (shouldCancelResourcePoll(resourceStatus.value?.status)) {
        clearResourcePoll();
        resourcesLoading.value = false;
        return;
      }

      if (resourceStatus.value?.status === "stale") {
        await retryResourceGeneration(false);
        return;
      }

      const latestResources = await refreshGeneratedResources();
      if (latestResources.length) resourcesLoading.value = false;

      if (resourceStatus.value?.status === "completed") {
        clearResourcePoll();
        resourcesLoading.value = false;
        resourceErrorMessage.value = "";
      } else if (resourceStatus.value?.status === "error") {
        clearResourcePoll();
        resourcesLoading.value = false;
        resourceErrorMessage.value = videoGenerationFeedback.value.description || "视频生成失败，请重新生成视频资源。";
      }
    } catch {
      clearResourcePoll();
      resourcesLoading.value = false;
      resourceStatus.value = {
        knowledge_node_id: node.value?.knowledge_node_id || "",
        status: "error",
        tasks: { video: "error" },
        task_errors: { video: "学习资源状态查询失败" },
      };
      resourceErrorMessage.value = videoGenerationFeedback.value.description;
    }
  }, 5000);
}

async function retryResourceGeneration(showMessage = true) {
  if (!node.value || !courseId.value) return;
  resourcesLoading.value = true;
  resourceRetrying.value = true;
  resourceErrorMessage.value = "";
  resourceStatus.value = {
    knowledge_node_id: node.value.knowledge_node_id,
    status: "generating",
    tasks: { video: "pending" },
  };
  try {
    await generateResources(node.value.knowledge_node_id, courseId.value);
    startResourcePoll();
    if (showMessage) message.success("已重新提交视频生成任务");
  } catch {
    clearResourcePoll();
    resourcesLoading.value = false;
    resourceStatus.value = {
      knowledge_node_id: node.value.knowledge_node_id,
      status: "error",
      tasks: { video: "error" },
      task_errors: { video: "重新提交视频生成任务失败" },
    };
    resourceErrorMessage.value = videoGenerationFeedback.value.description;
  } finally {
    resourceRetrying.value = false;
  }
}

async function fetchResources() {
  if (!node.value || !courseId.value) return;
  resourcesLoading.value = true;
  resourceStatus.value = null;
  resourceErrorMessage.value = "";
  try {
    const existingResources = await refreshGeneratedResources();
    let backendStatus: GenerationStatus | null = null;
    try {
      const status = await getGenerationStatus(node.value.knowledge_node_id, courseId.value);
      backendStatus = status.data.data || null;
    } catch {
      backendStatus = null;
    }
    const hasLegacyVideo = hasLegacyVideoResource(existingResources);
    const missingResourceTypes = missingGeneratedResourceTypes(existingResources);
    const needsRegeneration = shouldRegenerateResources({
      hasLegacyVideo,
      missingResourceTypes,
      backendStatus: backendStatus?.status,
      staleResourceTypes: backendStatus?.stale_resource_types,
    });
    if (existingResources.length) {
      if (!needsRegeneration) {
        return;
      }
      message.info(
        hasLegacyVideo
          ? "检测到旧版视频脚本，正在重新生成可播放视频"
          : missingResourceTypes.length
            ? "检测到视频等学习资源缺失，正在补齐生成"
            : "检测到学习画像已更新，正在按新画像重新生成资源",
      );
    }
    await retryResourceGeneration(false);
  } catch {
    message.warning("学习资源暂时无法加载");
  } finally {
    if (!resourcePoll) resourcesLoading.value = false;
  }
}

async function fetchReviewResources() {
  if (!node.value || !courseId.value) return;
  resourcesLoading.value = true;
  resourceStatus.value = null;
  resourceErrorMessage.value = "";
  try {
    await refreshGeneratedResources();
  } catch {
    resources.value = [];
    resourceFilter.value = null;
  } finally {
    resourcesLoading.value = false;
  }
}

async function loadBranchContent() {
  if (!node.value?.branch_id) return;
  try {
    const { data } = await generateBranchContent(node.value.branch_id);
    if (data.code === 0 && data.data) branchContent.value = data.data.content;
  } catch {
    branchContent.value = "";
  }
}

function clearClassroomPoll() {
  if (classroomPoll) clearInterval(classroomPoll);
  classroomPoll = null;
}

function resetClassroomProgress() {
  classroomProgressPercent.value = 0;
  classroomProgressStep.value = "queued";
  classroomProgressMessage.value = "";
  classroomScenesGenerated.value = null;
  classroomTotalScenes.value = null;
}

function syncClassroomProgress(result: ClassroomRunResponse) {
  classroomProgressPercent.value = Math.max(0, Math.min(100, result.progress_percent ?? classroomProgressPercent.value));
  classroomProgressStep.value = result.progress_step || classroomProgressStep.value;
  classroomProgressMessage.value = result.progress_message || result.message || classroomProgressMessage.value;
  classroomScenesGenerated.value = result.scenes_generated ?? classroomScenesGenerated.value;
  classroomTotalScenes.value = result.total_scenes ?? classroomTotalScenes.value;
}

async function applyClassroomRunResult(result: ClassroomRunResponse): Promise<boolean> {
  syncClassroomProgress(result);
  classroomStatus.value = result.message || classroomStatus.value;
  if (result.status === "ready") {
    clearClassroomPoll();
    const url = resolveClassroomUrl({ url: result.classroom_url || "" });
    if (!url) {
      classroomError.value = true;
      classroomLoading.value = false;
      return true;
    }
    classroomUrl.value = url;
    if (result.resource_id) {
      classroomResourceId.value = result.resource_id;
      classroomViewedRecorded.value = false;
    }
    classroomError.value = false;
    classroomLoading.value = false;
    await refreshGeneratedResources();
    return true;
  }
  if (result.status === "error" || result.status === "not_found") {
    clearClassroomPoll();
    classroomError.value = true;
    classroomLoading.value = false;
    return true;
  }
  return false;
}

function startClassroomStatusPoll(run: ClassroomRunResponse) {
  clearClassroomPoll();
  classroomPollAttempts = 0;
  const pollInterval = Math.max(1000, run.poll_interval_ms || 3000);
  classroomPoll = setInterval(async () => {
    classroomPollAttempts += 1;
    if (hasPollingExhausted(classroomPollAttempts, 120)) {
      clearClassroomPoll();
      classroomError.value = true;
      classroomLoading.value = false;
      classroomStatus.value = "课堂生成超时，请稍后重试";
      return;
    }
    try {
      const status = await getPersonalizedClassroomStatus(run.run_id);
      await applyClassroomRunResult(status);
    } catch {
      clearClassroomPoll();
      classroomError.value = true;
      classroomLoading.value = false;
    }
  }, pollInterval);
}

async function ensureClassroom() {
  syncSavedClassroomUrl();
  if (classroomUrl.value) return;
  const currentNode = node.value;
  if (!canStartOpenmaicClassroom({
    hasNode: Boolean(currentNode),
    hasClassroomUrl: Boolean(classroomUrl.value),
    classroomLoading: classroomLoading.value,
    isReviewMode: isReviewMode.value,
    isBranch: isBranch.value,
  })) return;
  if (!currentNode) return;
  classroomLoading.value = true;
  classroomError.value = false;
  resetClassroomProgress();
  classroomStatus.value = "正在创建智径互动课堂...";
  try {
    const run = await generatePersonalizedClassroom({
      course_id: courseId.value,
      knowledge_node_id: currentNode.knowledge_node_id,
      node_name: currentNode.knowledge_node_name,
      branch_id: currentNode.branch_id || undefined,
      force_regenerate: false,
    });
    classroomStatus.value = run.message || "AI 正在准备演示内容...";
    const completed = await applyClassroomRunResult(run);
    if (!completed) startClassroomStatusPoll(run);
  } catch {
    classroomError.value = true;
    classroomLoading.value = false;
  }
}

async function handleClassroomLoaded() {
  if (classroomViewedRecorded.value || !classroomResourceId.value || !node.value || !courseId.value) return;
  classroomViewedRecorded.value = true;
  try {
    await recordClassroomEvent({
      resource_id: classroomResourceId.value,
      course_id: courseId.value,
      knowledge_node_id: node.value.knowledge_node_id,
      event_type: "viewed",
      progress_percent: 0,
      duration_seconds: studyTime.value,
    });
  } catch {
    // Learning-event telemetry should not interrupt classroom viewing.
  }
}

function extractQuiz() {
  const quiz = getResource("quiz");
  if (!quiz?.content) return [];
  try {
    return JSON.parse(quiz.content).questions || [];
  } catch {
    return [];
  }
}

function getRequestedStage(): StudyStage | null {
  const stage = route.query.stage;
  const requested = Array.isArray(stage) ? stage[0] : stage;
  return stages.some((item) => item.key === requested) ? requested as StudyStage : null;
}

function applyRequestedStage() {
  const requestedStage = getRequestedStage();
  if (!requestedStage || isReviewMode.value) return;
  const requestedIndex = stages.findIndex((item) => item.key === requestedStage);
  completedStages.value = new Set(stages.slice(0, Math.max(0, requestedIndex)).map((item) => item.key));
  activeStage.value = requestedStage;
  if (requestedStage === "assessment" && !quizQuestions.value.length) quizQuestions.value = extractQuiz();
}

function enterStage(stage: StudyStage) {
  if (isReviewMode.value && stage !== "concept" && !(stage === "classroom" && hasSavedClassroom.value)) return;
  if (!canEnterStudyStage(stages.map((item) => item.key), completedStages.value, stage)) {
    message.info("请先完成当前学习阶段");
    return;
  }
  activeStage.value = stage;
}

function advanceStage() {
  if (isReviewMode.value) return;
  updateCompleted(activeStage.value);
  const next = nextStudyStage(stages.map((item) => item.key), activeStage.value);
  if (!next) {
    if (evaluation.value?.passed) goBack();
    return;
  }
  if (next === "assessment") quizQuestions.value = extractQuiz();
  activeStage.value = next as StudyStage;
}

function handleCodeSubmit(result: CodePracticeResult) {
  codeResult.value = result;
  updateCompleted("practice");
  quizQuestions.value = extractQuiz();
  activeStage.value = "assessment";
}

function handleCodeSkip() {
  codeResult.value = null;
  updateCompleted("practice");
  quizQuestions.value = extractQuiz();
  activeStage.value = "assessment";
}

async function submitAssessment() {
  const readiness = resolveAssessmentSubmitReadiness({
    isReviewMode: isReviewMode.value,
    isEvaluating: evaluating.value,
    questionCount: quizQuestions.value.length,
  });
  if (!readiness.canSubmit) {
    if (readiness.reason === "missing-questions") message.warning("评估题正在生成，请稍后重试");
    return;
  }
  evaluating.value = true;
  assessmentReviewItems.value = [];
  const results: QuizResult[] = quizQuestions.value.map((question, index) => {
    const student = (quizAnswers.value[index] || "").trim();
    const correct = getAssessmentQuestionAnswer(question);
    return {
      question: question.question || "",
      student_answer: student,
      correct_answer: correct,
      is_correct: isAssessmentAnswerCorrect(student, correct),
    };
  });
  try {
    const target = resolveAssessmentSubmissionTarget({
      isBranch: isBranch.value,
      nodeId: nodeId.value,
      nodeBranchId: node.value?.branch_id ?? null,
      evaluationBranchId: evaluation.value?.branch_id ?? null,
    });
    if (target.type === "missing-branch") {
      message.error("补强分支尚未准备好，请返回课程路径后重新进入补强学习");
      return;
    }
    const response = target.type === "branch"
      ? await evaluateBranchWithQuiz(target.id, results, codeResult.value)
      : await evaluateNodeWithQuiz(target.id, results, codeResult.value);
    if (response.data.code === 0 && response.data.data) {
      evaluation.value = response.data.data;
      assessmentReviewItems.value = buildAssessmentAnswerReviewItems(quizQuestions.value, results);
      const tutoringEvent = buildAssessmentTutoringEvent({
        id: `assessment-${nodeId.value}-${Date.now()}`,
        courseId: courseId.value,
        nodeId: nodeId.value,
        nodeName: node.value?.knowledge_node_name || "当前知识点",
        quizQuestions: quizQuestions.value,
        quizResults: results,
        evaluation: evaluation.value,
      });
      if (tutoringEvent) {
        tutorContextStore.triggerAssessmentTutoring(tutoringEvent);
      }
      if (evaluation.value.passed) updateCompleted("assessment");
      message[evaluation.value.passed ? "success" : "warning"](
        goalAchieved.value
          ? `学习目标已达成：${evaluation.value.score} 分`
          : `${evaluation.value.passed ? "评估通过" : "需要补强"}：${evaluation.value.score} 分`,
      );
    } else message.error(response.data.message || "评估提交失败");
  } catch {
    message.error("评估提交失败");
  } finally {
    evaluating.value = false;
  }
}

function goBack() {
  router.push(courseId.value ? `/learning/${courseId.value}` : "/study-center");
}

watch(activeStage, (stage) => {
  if (stage === "classroom") ensureClassroom();
  if (stage === "assessment" && !quizQuestions.value.length) quizQuestions.value = extractQuiz();
});

onMounted(async () => {
  if (!courseId.value || !nodeId.value) {
    router.replace("/study-center");
    return;
  }
  try {
    courseStore.setActiveCourse(courseId.value);
    await courseStore.fetchCourses();
    const { data } = await getCurrentPath(courseId.value);
    currentPath.value = data.code === 0 && data.data ? data.data : null;
    const found = currentPath.value
      ? currentPath.value.nodes.find((item) => item.id === nodeId.value)
      : null;
    if (found) {
      if (isLockedLearningNode(found)) {
        message.warning("该学习节点尚未解锁，请先完成前置节点");
        router.replace(`/learning/${courseId.value}`);
        return;
      }
      node.value = found;
      tutorContextStore.setActiveNodeContext({
        courseId: courseId.value,
        nodeId: found.id,
        nodeName: found.knowledge_node_name,
      });
      activeResource.value = firstNodeResourceTab(
        allResourceTabs,
        found.resource_plan || [],
        isBranch.value ? reinforcementResourceTab : null,
      );
      await Promise.all([
        isReviewMode.value ? fetchReviewResources() : fetchResources(),
        !isReviewMode.value && isBranch.value ? loadBranchContent() : Promise.resolve(),
      ]);
      if (isReviewMode.value) completedStages.value = new Set(["concept"]);
      else {
        await startSession();
        applyRequestedStage();
      }
    }
  } finally {
    loading.value = false;
  }
});

onBeforeUnmount(() => {
  clearClassroomPoll();
  clearResourcePoll();
  stopSession();
  tutorContextStore.clearActiveNodeContext(courseId.value, nodeId.value);
});
</script>

<template>
  <div class="study-center">
    <a-spin :spinning="loading">
      <template v-if="node">
        <header class="study-header">
          <div class="breadcrumb">
            <span>{{ courseName }}</span><i>/</i><span>{{ node.chapter_name || "个性化课程" }}</span><i>/</i><b>{{ node.knowledge_node_name }}</b>
            <button @click="goBack"><ArrowLeftOutlined />返回课程路径</button>
          </div>
          <div :class="['heading-row', { 'review-mode': isReviewMode }]">
            <section class="heading-copy">
              <div class="title-row">
                <h1>{{ node.knowledge_node_name }}</h1>
                <span>{{ nodeStateLabel }}</span>
              </div>
              <p>{{ node.description || "完成概念理解、互动课堂、实践练习与学习评估。" }}</p>
              <div class="meta-tags">
                <span>{{ categoryLabels[node.category] || node.category || "知识点" }}</span>
                <span><ClockCircleOutlined />预计 {{ node.suggested_duration_minutes || 45 }} 分钟</span>
                <span><BookOutlined />个性化学习资源</span>
              </div>
            </section>

            <section class="personal-node-plan">
              <div class="task-card-heading">
                <span>个性化策略</span>
                <div class="task-tags">
                  <a-tag color="green">{{ taskTypeLabel }}</a-tag>
                  <i>{{ taskRequiredLabel }}</i>
                  <i>{{ strategyLabels[node.personalization_strategy] || "标准学习" }}</i>
                </div>
              </div>
              <h3>{{ taskProfile.task_title || node.knowledge_node_name }}</h3>
              <p>{{ node.personalization_reason || "系统将根据你的画像和掌握度安排本节学习。" }}</p>

              <div v-if="recommendedResourceLabels.length" class="task-resource-row">
                <b>推荐资源</b>
                <i v-for="item in taskResourcePreviewLabels" :key="item">{{ item }}</i>
                <i v-if="hiddenResourceCount">+{{ hiddenResourceCount }}</i>
              </div>
            </section>

            <section v-if="!isReviewMode" class="session-box">
              <ClockCircleOutlined />
              <div class="session-copy">
                <small>本次学习</small>
                <b>{{ formattedTime }}</b>
              </div>
              <a-button @click="sessionPaused = !sessionPaused">
                <PlayCircleFilled v-if="sessionPaused" /><PauseCircleOutlined v-else />
                {{ sessionPaused ? "继续计时" : "暂停计时" }}
              </a-button>
            </section>
          </div>
        </header>

        <nav class="stage-nav">
          <button
            v-for="(stage, index) in visibleStages"
            :key="stage.key"
            :class="{ active: activeStage === stage.key, done: completedStages.has(stage.key) }"
            @click="enterStage(stage.key)"
          >
            <i>{{ completedStages.has(stage.key) ? "✓" : index + 1 }}</i>
            <span>{{ stage.label }}</span>
          </button>
          <div class="overall-progress"><b>{{ progressPercent }}%</b><span>整体进度</span></div>
        </nav>

        <main class="study-grid">
          <section class="stage-panel">
            <div class="panel-heading">
              <div>
                <h2>{{ panelTitle }}</h2>
                <p>{{ panelDescription }}</p>
              </div>
              <a-tag v-if="isReviewMode" color="green">{{ nodeStateLabel }}</a-tag><a-tag v-else-if="isBranch" color="orange">个性化巩固</a-tag>
            </div>

            <template v-if="activeStage === 'concept'">
              <div class="resource-tabs">
                <button
                  v-for="tab in resourceTabs"
                  :key="tab.key"
                  :class="{ active: activeResource === tab.key }"
                  @click="activeResource = tab.key"
                >
                  <component :is="tab.icon" />{{ tab.label }}
                </button>
              </div>
              <div v-if="resourcePreferenceRows.length" class="resource-filter-strip">
                <span
                  v-for="row in resourcePreferenceRows"
                  :key="`${row.status}-strip-${row.type}`"
                  :class="row.status"
                  :title="row.reason"
                >
                  {{ row.label }} · {{ resourcePreferenceStatusLabels[row.status] }}
                  <b
                    v-if="getResourceQualityBadge(row.type)"
                    :class="['quality-chip', getResourceQualityBadge(row.type)?.tone]"
                  >
                    {{ getResourceQualityBadge(row.type)?.text }}
                  </b>
                </span>
              </div>
              <div class="concept-content">
                <div v-if="activeResource === 'reinforcement'" class="branch-material branch-material-tab">
                  <h3>个性化巩固材料</h3>
                  <div v-if="branchContent" v-html="renderMarkdown(branchContent)" />
                  <p v-else>个性化巩固材料正在准备中，请稍后刷新或继续查看其他资源。</p>
                </div>
                <a-spin v-else-if="resourcesLoading" tip="正在生成个性化学习资源..." class="resource-loading" />
                <div v-else-if="showVideoGenerationFeedback" :class="['resource-placeholder', 'video-feedback', videoGenerationFeedback.kind]">
                  <VideoCameraOutlined />
                  <h3>{{ videoGenerationFeedback.title }}</h3>
                  <p>{{ resourceErrorMessage || videoGenerationFeedback.description }}</p>
                  <a-button v-if="videoGenerationFeedback.canRetry" type="primary" :loading="resourceRetrying" @click="retryResourceGeneration()">
                    <SyncOutlined />重新生成视频
                  </a-button>
                </div>
                <template v-else-if="currentResource">
                  <div v-if="currentResourceQuality" class="resource-quality-panel">
                    <div class="quality-score">
                      <span>{{ currentResourceQuality.scoreText }}</span>
                      <strong>{{ currentResourceQuality.levelText }}</strong>
                      <em>{{ currentResourceQuality.riskText }}</em>
                    </div>
                    <p v-if="currentResourceQuality.summary">{{ currentResourceQuality.summary }}</p>
                    <div v-if="currentResourceQuality.dimensions.length" class="quality-dimensions">
                      <i v-for="dimension in currentResourceQuality.dimensions" :key="dimension.key">
                        {{ dimension.label }} {{ dimension.score }}分
                      </i>
                    </div>
                  </div>
                  <MindMapViewer v-if="activeResource === 'mindmap'" :content="currentResource.content || ''" />
                  <QuizViewer v-else-if="activeResource === 'quiz'" :content="currentResource.content || ''" />
                  <div v-else-if="activeResource === 'video' && getResourceVideoUrl(currentResource)" class="video-wrap">
                    <video :src="getResourceVideoUrl(currentResource)" controls preload="metadata"></video>
                  </div>
                  <div v-else-if="activeResource === 'video'" class="resource-placeholder video-pending">
                    <VideoCameraOutlined />
                    <h3>视频正在生成中</h3>
                    <p>系统正在使用 Remotion 重新生成可播放教学视频。</p>
                  </div>
                  <article v-else class="markdown-content" v-html="renderedResource(currentResource)" />
                </template>
                <div v-else-if="activeResource === 'video'" class="resource-placeholder video-pending">
                  <VideoCameraOutlined />
                  <h3>视频正在生成中</h3>
                  <p>系统正在使用 Remotion 生成可播放教学视频。</p>
                </div>
                <div v-else class="resource-placeholder">
                  <ReadOutlined />
                  <h3>{{ resourceTabs.find((tab) => tab.key === activeResource)?.label }}正在准备中</h3>
                  <p>资源生成完成后会自动显示，你也可以先浏览其他学习材料。</p>
                </div>
              </div>
            </template>

            <template v-else-if="activeStage === 'classroom'">
              <div class="classroom-shell">
                <div v-if="classroomLoading" class="classroom-empty">
                  <div class="classroom-progress-card">
                    <a-spin size="large" />
                    <div class="classroom-progress-copy">
                      <span>{{ classroomProgressStepLabel }}</span>
                      <h3>{{ classroomStatus }}</h3>
                      <p>{{ classroomProgressMessage || "智径课堂正在根据当前知识点生成互动演示。" }}</p>
                    </div>
                    <a-progress :percent="classroomProgressPercent" :show-info="false" />
                    <div class="classroom-progress-meta">
                      <b>{{ classroomProgressPercent }}%</b>
                      <span>{{ classroomSceneProgressText }}</span>
                    </div>
                  </div>
                </div>
                <div v-else-if="classroomError" class="classroom-empty">
                  <ApartmentOutlined />
                  <h3>智径互动课堂生成失败</h3>
                  <p>你可以重试，或先进入实践练习。</p>
                  <a-button type="primary" @click="ensureClassroom">重新生成</a-button>
                </div>
                <iframe v-else-if="classroomUrl" :src="classroomUrl" title="智径互动课堂" allow="microphone; camera" allowfullscreen @load="handleClassroomLoaded" />
              </div>
            </template>

            <template v-else-if="activeStage === 'practice'">
              <CodePracticeCard @submit="handleCodeSubmit" @skip="handleCodeSkip" />
            </template>

            <template v-else>
              <div v-if="!evaluation" class="assessment-panel">
                <div class="assessment-intro">
                  <SafetyCertificateOutlined />
                  <div><h3>知识点学习评估</h3><p>评估结果将用于计算掌握度，并自动调整后续学习路径。</p></div>
                </div>
                <div v-if="quizQuestions.length" class="quiz-list">
                  <div v-for="(question, index) in quizQuestions" :key="index" class="quiz-item">
                    <h4>{{ index + 1 }}. {{ question.question }}</h4>
                    <a-radio-group v-if="question.options?.length" v-model:value="quizAnswers[index]">
                      <a-radio v-for="option in question.options" :key="option" :value="option">{{ option }}</a-radio>
                    </a-radio-group>
                    <a-input v-else v-model:value="quizAnswers[index]" placeholder="请输入答案" />
                  </div>
                  <a-button type="primary" size="large" :loading="evaluating" :disabled="evaluating" @click="submitAssessment">提交学习评估</a-button>
                </div>
                <a-empty v-else description="评估题正在生成中，请稍后重试" />
              </div>
              <div v-else class="evaluation-result">
                <a-result
                  :status="evaluation.passed ? 'success' : 'warning'"
                  :title="evaluationResultTitle"
                  :sub-title="evaluationResultSubtitle"
                />
                <a-alert
                  v-if="goalAchieved"
                  type="success"
                  show-icon
                  message="已满足本次学习目标"
                  :description="optionalNodesNotice"
                />
                <div class="dimension-grid">
                  <div v-for="(score, key) in evaluation.dimension_scores" :key="key">
                    <span>{{ dimensionLabels[key] || key }}</span><a-progress :percent="score" :stroke-color="score >= 70 ? '#168653' : '#ef9b24'" />
                  </div>
                </div>
                <div v-if="evaluation.weak_points?.length" class="weak-points">
                  <b>薄弱环节</b><a-tag v-for="point in evaluation.weak_points" :key="point" color="orange">{{ point }}</a-tag>
                </div>
                <div v-if="assessmentReviewItems.length" class="answer-review">
                  <div class="answer-review-heading">
                    <h3>作答情况</h3>
                    <span>{{ assessmentCorrectCount }}/{{ assessmentReviewItems.length }} 答对</span>
                  </div>
                  <div
                    v-for="item in assessmentReviewItems"
                    :key="item.index"
                    class="answer-review-item"
                    :class="item.isCorrect ? 'correct' : 'wrong'"
                  >
                    <div class="answer-review-title">
                      <b>{{ item.index }}. {{ item.question }}</b>
                      <a-tag :color="item.isCorrect ? 'green' : 'orange'">{{ item.isCorrect ? "答对" : "待订正" }}</a-tag>
                    </div>
                    <div v-if="item.options.length" class="review-options">
                      <span v-for="option in item.options" :key="option">{{ option }}</span>
                    </div>
                    <div class="answer-lines">
                      <p><span>你的答案</span><strong>{{ item.studentAnswer }}</strong></p>
                      <p><span>正确答案</span><strong>{{ item.correctAnswer }}</strong></p>
                    </div>
                  </div>
                </div>
                <a-alert
                  v-if="evaluation.path_adjusted && !goalAchieved"
                  type="info"
                  show-icon
                  message="学习路径已根据本次表现自动调整"
                  :description="evaluation.path_adjustment?.summary"
                />
              </div>
            </template>
          </section>

          <aside class="study-aside">
            <section class="side-card progress-card">
              <h3>本节进度</h3>
              <div class="progress-content">
                <a-progress type="circle" :percent="progressPercent" :width="112" stroke-color="#168653" />
                <div class="stage-list">
                  <div v-for="stage in visibleStages" :key="stage.key" :class="{ done: completedStages.has(stage.key), active: activeStage === stage.key }">
                    <i>{{ completedStages.has(stage.key) ? "✓" : activeStage === stage.key ? "●" : "○" }}</i>
                    <span>{{ stage.label }}</span>
                    <b>{{ completedStages.has(stage.key) ? "已完成" : activeStage === stage.key ? "进行中" : "待完成" }}</b>
                  </div>
                </div>
              </div>
              <a-button v-if="!isReviewMode && activeStage !== 'practice' && activeStage !== 'assessment'" type="primary" size="large" block @click="advanceStage">
                {{ activeStage === "concept" ? "进入智径互动课堂" : "进入实践练习" }}
              </a-button>
            </section>

            <section class="side-card goals-card">
              <h3>学习目标</h3>
              <div v-for="(goal, index) in goals" :key="goal.label" :class="['goal-row', { done: goal.done, active: goal.active }]">
                <i>{{ goal.done ? "✓" : index + 1 }}</i><span>{{ goal.label }}</span><b>{{ goal.done ? "已完成" : goal.active ? "进行中" : "待完成" }}</b>
              </div>
            </section>
          </aside>
        </main>

        <footer v-if="!isReviewMode" class="study-footer">
          <span>{{ footerStatusText }}</span>
          <div>
            <a-button @click="goBack">返回课程路径</a-button>
            <a-button
              v-if="activeStage !== 'practice' && !(activeStage === 'assessment' && !evaluation?.passed)"
              type="primary"
              @click="advanceStage"
            >
              {{ activeStage === "assessment" ? completionButtonText : `下一步：${nextStageLabel}` }}
            </a-button>
          </div>
        </footer>
      </template>
      <a-empty v-else-if="!loading" description="未找到当前学习节点">
        <a-button type="primary" @click="goBack">返回课程路径</a-button>
      </a-empty>
    </a-spin>

  </div>
</template>

<style scoped>
.study-center { min-height: 100%; padding-bottom: 72px; background: #f5f7f6; color: #17211c; }
.study-header { padding: 20px 32px 18px; background: #fff; border-bottom: 1px solid #e2e9e5; }
.breadcrumb, .heading-row, .title-row, .meta-tags, .session-box, .stage-nav, .panel-heading, .progress-content, .study-footer, .study-footer > div { display: flex; align-items: center; }
.breadcrumb { gap: 10px; color: #748179; font-size: 12px; }.breadcrumb i { color: #b2bbb6; font-style: normal; }.breadcrumb b { color: #526058; }.breadcrumb button { margin-left: 24px; color: #526058; background: transparent; border: 0; cursor: pointer; }
.heading-row { display: grid; grid-template-columns: minmax(0, 1fr) 232px; align-items: start; gap: 18px; margin-top: 15px; }
.heading-main { min-width: 0; display: grid; grid-template-columns: minmax(320px, .9fr) minmax(360px, 1.1fr); align-items: start; gap: 18px; }
.title-row { gap: 12px; }.title-row h1 { margin: 0; font-size: 29px; line-height: 1.15; }.title-row span { flex: 0 0 auto; padding: 4px 11px; color: #168653; background: #eaf6ef; border: 1px solid #b9ddc8; border-radius: 20px; font-size: 12px; }
.heading-main > div:first-child > p { margin: 8px 0 12px; color: #5f6c65; line-height: 1.6; }.meta-tags { gap: 8px; flex-wrap: wrap; }.meta-tags span { padding: 4px 9px; color: #65726b; background: #f7f9f8; border: 1px solid #e1e7e3; border-radius: 5px; font-size: 12px; }
.personal-node-plan { min-height: 126px; margin: 0; padding: 12px 14px; background: #f5fbf7; border: 1px solid #dbeae2; border-left: 4px solid #168653; border-radius: 8px; box-shadow: 0 6px 18px rgba(31, 71, 49, .055); }
.personal-node-plan h3 { margin: 6px 0 5px; font-size: 16px; line-height: 1.35; }.personal-node-plan p { margin: 6px 0 8px; color: #405047; line-height: 1.55; font-size: 13px; }.personal-node-plan div { display: flex; align-items: center; flex-wrap: wrap; gap: 7px; margin-bottom: 6px; }.personal-node-plan ol { max-height: 46px; margin: 6px 0; padding-left: 18px; overflow: auto; color: #405047; line-height: 1.5; scrollbar-width: thin; }.personal-node-plan b { color: #5f6d65; font-size: 12px; }.personal-node-plan i { padding: 2px 8px; color: #17663f; background: #fff; border: 1px solid #cfe3d7; border-radius: 999px; font-style: normal; font-size: 12px; }.personal-node-plan small { display: block; color: #627167; line-height: 1.5; font-size: 12px; }
.personal-node-plan .resource-filter-list { align-items: stretch; margin-top: 8px; padding-top: 8px; border-top: 1px solid #dbeae2; }
.personal-node-plan .resource-filter-row { flex: 1 1 150px; min-width: 0; display: grid; grid-template-columns: 1fr auto; gap: 4px 8px; padding: 7px 9px; background: #fff; border: 1px solid #dfe9e4; border-radius: 7px; }
.personal-node-plan .resource-filter-row strong { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: #27372e; font-size: 12px; }
.personal-node-plan .resource-filter-row em { color: #168653; font-style: normal; font-size: 11px; }
.personal-node-plan .resource-filter-row small { grid-column: 1 / -1; margin: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: #6a776f; }
.personal-node-plan .resource-filter-row.weakened em { color: #c57416; }
.personal-node-plan .resource-filter-row.skipped { background: #f7f8f7; border-color: #e4e8e6; }
.personal-node-plan .resource-filter-row.skipped em { color: #87928c; }
.session-box { justify-self: end; width: 232px; gap: 12px; padding: 10px 12px; border: 1px solid #dfe6e2; border-radius: 10px; background: #fff; }.session-box > span { font-size: 21px; }.session-box small { display: block; color: #7a8780; }.session-box b { font-size: 18px; }.stage-nav { height: 64px; padding: 0 34px; background: #fff; border-bottom: 1px solid #e2e9e5; }
.stage-nav button { flex: 1; display: flex; align-items: center; gap: 10px; position: relative; color: #748179; background: transparent; border: 0; cursor: pointer; text-align: left; }
.stage-nav button:not(:nth-child(4))::after { content: "→"; position: absolute; right: 28px; color: #a9b3ad; }.stage-nav button i { width: 32px; height: 32px; display: grid; place-items: center; font-style: normal; font-weight: 700; background: #f6f8f7; border: 1px solid #cad4ce; border-radius: 50%; }
.stage-nav button.active { color: #168653; font-weight: 700; }.stage-nav button.active i { color: #fff; background: #168653; border-color: #168653; }.stage-nav button.done { color: #168653; }.stage-nav button.done i { color: #168653; background: #eaf6ef; border-color: #9bceb1; }
.overall-progress { width: 90px; text-align: right; }.overall-progress b, .overall-progress span { display: block; }.overall-progress b { color: #168653; font-size: 19px; }.overall-progress span { color: #7b8881; font-size: 11px; }
.study-grid { display: grid; grid-template-columns: minmax(0, 1fr) 350px; align-items: start; gap: 18px; padding: 16px 32px; }
.stage-panel, .side-card { background: #fff; border: 1px solid #e2e9e5; border-radius: 13px; box-shadow: 0 5px 17px rgba(31,71,49,.055); }
.stage-panel { display: flex; flex-direction: column; height: clamp(560px, calc(100vh - 252px), 720px); min-height: 0; padding: 20px; overflow: hidden; }.panel-heading { flex: 0 0 auto; justify-content: space-between; margin-bottom: 14px; }.panel-heading h2 { margin: 0; font-size: 20px; }.panel-heading p { margin: 4px 0 0; color: #7a8780; font-size: 12px; }
.resource-tabs { flex: 0 0 auto; height: 48px; display: flex; gap: 28px; border-bottom: 1px solid #e4e9e6; }.resource-tabs button { height: 48px; display: flex; align-items: center; gap: 7px; position: relative; color: #5d6b63; background: transparent; border: 0; cursor: pointer; text-align: left; }.resource-tabs button.active { color: #168653; font-weight: 700; }.resource-tabs button.active::after { content: ""; position: absolute; left: 0; right: 0; bottom: -1px; height: 3px; background: #168653; border-radius: 3px; }
.resource-filter-strip { flex: 0 0 auto; min-height: 36px; display: flex; align-items: center; gap: 8px; padding: 8px 0 0; overflow-x: auto; scrollbar-width: thin; }.resource-filter-strip span { flex: 0 0 auto; display: inline-flex; align-items: center; gap: 6px; padding: 4px 9px; color: #17663f; background: #f5fbf7; border: 1px solid #cfe3d7; border-radius: 999px; font-size: 12px; }.resource-filter-strip span.weakened { color: #a45f12; background: #fff8ea; border-color: #efd6ad; }.resource-filter-strip span.skipped { color: #78847e; background: #f7f8f7; border-color: #e2e7e4; }
.quality-chip { padding: 1px 6px; border-radius: 999px; color: #17663f; background: #e8f6ee; font-size: 11px; font-weight: 700; line-height: 1.35; }.quality-chip.excellent { color: #0d6b42; background: #dff5e9; }.quality-chip.good { color: #17663f; background: #e8f6ee; }.quality-chip.warning { color: #a45f12; background: #fff4dc; }.quality-chip.danger { color: #b42318; background: #ffe8e4; }.quality-chip.neutral { color: #526058; background: #eef3f0; }
.concept-content { flex: 1 1 auto; min-height: 0; padding: 18px 8px 24px 4px; overflow: auto; scrollbar-gutter: stable; scrollbar-width: thin; }.resource-loading { width: 100%; padding: 120px 0; }.markdown-content { min-height: 100%; max-height: none; overflow: visible; padding: 0 12px 20px; line-height: 1.85; }.markdown-content :deep(h1), .markdown-content :deep(h2), .markdown-content :deep(h3) { color: #1d2a23; }.markdown-content :deep(pre) { padding: 16px; color: #dce9e1; background: #17261e; border-radius: 9px; overflow: auto; }.markdown-content :deep(blockquote) { margin-left: 0; padding: 10px 14px; color: #17663f; background: #edf8f1; border-left: 3px solid #168653; }
.resource-quality-panel { margin: 0 12px 14px; padding: 12px 14px; border: 1px solid #d9ebe2; border-radius: 8px; background: #f8fcfa; }.quality-score { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }.quality-score span { color: #17211c; font-size: 14px; font-weight: 800; }.quality-score strong { padding: 2px 8px; color: #17663f; background: #e5f5ec; border-radius: 999px; font-size: 12px; }.quality-score em { color: #66736c; font-size: 12px; font-style: normal; }.resource-quality-panel p { margin: 8px 0 0; color: #526058; font-size: 12px; line-height: 1.6; }.quality-dimensions { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 9px; }.quality-dimensions i { padding: 3px 8px; color: #405047; background: #fff; border: 1px solid #dfe9e4; border-radius: 999px; font-style: normal; font-size: 12px; }
.branch-material { margin-bottom: 16px; padding: 16px; color: #7b531c; background: #fff8e9; border: 1px solid #f0d6a8; border-radius: 8px; }.branch-material h3 { margin: 0 0 10px; }.video-wrap video { width: 100%; height: 430px; border: 0; border-radius: 10px; background: #0f1c16; }.video-feedback.error > span, .video-feedback.stale > span { color: #d46b08; }.video-feedback .ant-btn { margin-top: 12px; background: #168653; border-color: #168653; }.resource-placeholder, .classroom-empty { min-height: 390px; display: flex; flex-direction: column; align-items: center; justify-content: center; color: #859189; text-align: center; }.resource-placeholder > span, .classroom-empty > span { color: #168653; font-size: 50px; }.resource-placeholder h3, .classroom-empty h3 { margin: 18px 0 6px; color: #324138; }
.classroom-progress-card { width: min(520px, 92%); display: grid; gap: 14px; padding: 24px 26px; color: #405047; background: #fff; border: 1px solid #dbe8e1; border-radius: 8px; box-shadow: 0 12px 30px rgba(31,71,49,.08); text-align: left; }.classroom-progress-card > .ant-spin { justify-self: center; }.classroom-progress-copy { display: grid; gap: 5px; text-align: center; }.classroom-progress-copy span { justify-self: center; padding: 3px 10px; color: #17663f; background: #eef8f2; border: 1px solid #cfe4d8; border-radius: 999px; font-size: 12px; }.classroom-progress-copy h3 { margin: 4px 0 0; color: #23332a; font-size: 16px; }.classroom-progress-copy p { margin: 0; color: #66736c; font-size: 12px; line-height: 1.6; }.classroom-progress-card :deep(.ant-progress-line) { margin: 0; }.classroom-progress-card :deep(.ant-progress-bg) { background: #168653; }.classroom-progress-meta { display: flex; align-items: center; justify-content: space-between; gap: 12px; color: #69776f; font-size: 12px; }.classroom-progress-meta b { color: #168653; font-size: 18px; }
.classroom-shell { height: calc(100% - 62px); overflow: hidden; background: #f8fbf9; border: 1px solid #dce5e0; border-radius: 10px; }.classroom-shell iframe { width: 100%; height: 100%; border: 0; }
.assessment-panel { height: calc(100% - 20px); overflow: auto; padding: 8px 6px; }.assessment-intro { display: flex; align-items: center; gap: 14px; padding: 16px; background: #edf8f1; border-radius: 9px; }.assessment-intro > span { color: #168653; font-size: 28px; }.assessment-intro h3, .assessment-intro p { margin: 0; }.assessment-intro p { color: #66736c; }
.quiz-list { margin-top: 16px; }.quiz-item { padding: 16px 4px; border-bottom: 1px solid #e7ece9; }.quiz-item h4 { margin: 0 0 12px; }.quiz-item :deep(.ant-radio-group) { display: flex; flex-direction: column; gap: 8px; }.quiz-list > .ant-btn { margin-top: 18px; }
.evaluation-result { max-width: 760px; max-height: calc(100% - 20px); margin: 0 auto; overflow: auto; }.evaluation-result :deep(.ant-alert) { margin-bottom: 16px; }.dimension-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px 22px; }.dimension-grid span { color: #59675f; }.weak-points { margin: 18px 0; }.weak-points b { margin-right: 10px; }
.answer-review { margin: 20px 0; padding-top: 4px; }.answer-review-heading { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 12px; }.answer-review-heading h3 { margin: 0; font-size: 16px; }.answer-review-heading span { color: #5f6c65; font-size: 12px; }.answer-review-item { margin-bottom: 10px; padding: 14px; background: #fff; border: 1px solid #e3e9e6; border-radius: 8px; }.answer-review-item.correct { background: #f7fcf9; border-color: #c8e4d4; }.answer-review-item.wrong { background: #fffaf1; border-color: #f1d6b0; }.answer-review-title { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }.answer-review-title b { line-height: 1.5; }.review-options { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }.review-options span { padding: 3px 8px; color: #5f6c65; background: #fafcfb; border: 1px solid #dfe6e2; border-radius: 999px; font-size: 12px; }.answer-lines { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: 12px; }.answer-lines p { margin: 0; padding: 10px 12px; background: #f7f9f8; border-radius: 8px; }.answer-lines span { display: block; margin-bottom: 5px; color: #7a8780; font-size: 12px; }.answer-lines strong { color: #1f2b24; font-weight: 600; line-height: 1.5; }
.study-aside { display: flex; flex-direction: column; align-self: start; gap: 15px; }.side-card { padding: 18px; }.side-card h3 { margin: 0 0 16px; font-size: 17px; }.progress-card { min-height: 306px; }.progress-content { gap: 18px; }.stage-list { flex: 1; }.stage-list div { display: grid; grid-template-columns: 20px 1fr auto; gap: 7px; padding: 7px 0; color: #7a8780; }.stage-list .done { color: #168653; }.stage-list .active { color: #ef9518; }.stage-list i { font-style: normal; }.stage-list b { font-size: 11px; font-weight: 500; }.progress-card > .ant-btn { margin-top: 16px; background: #168653; border-color: #168653; }
.goals-card { flex: 0 0 auto; }.goal-row { display: grid; grid-template-columns: 30px 1fr auto; align-items: center; gap: 9px; min-height: 56px; border-bottom: 1px solid #e7ece9; color: #65726b; }.goal-row i { width: 27px; height: 27px; display: grid; place-items: center; color: #168653; background: #eaf6ef; border-radius: 50%; font-style: normal; }.goal-row b { color: #87918c; font-size: 11px; font-weight: 500; }.goal-row.active b { color: #ef9518; }.goal-row.done { color: #168653; }
.study-footer { position: fixed; left: 200px; right: 0; bottom: 0; z-index: 20; height: 64px; justify-content: space-between; padding: 0 32px; background: #fff; border-top: 1px solid #dfe6e2; color: #748179; }.study-footer > span { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }.study-footer > div { gap: 12px; }.study-footer :deep(.ant-btn-primary) { min-width: 210px; background: #168653; border-color: #168653; }
.study-center { background: #f3f6f4; }
.study-header { padding: 12px 32px 14px; background: linear-gradient(180deg, #ffffff 0%, #f7faf8 100%); border-bottom-color: #dfe8e3; }
.breadcrumb { gap: 8px; min-width: 0; }
.breadcrumb b { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.breadcrumb button { margin-left: 18px; padding: 0; }
.heading-row { grid-template-columns: minmax(320px, .9fr) minmax(520px, 1.5fr) 178px; align-items: stretch; gap: 12px; margin-top: 10px; }
.heading-row.review-mode { grid-template-columns: minmax(320px, .9fr) minmax(520px, 1.5fr); }
.heading-copy,
.personal-node-plan,
.session-box { min-width: 0; border-radius: 8px; }
.heading-copy { display: flex; flex-direction: column; justify-content: center; min-height: 126px; padding: 16px 20px; background: #fff; border: 1px solid #dfe8e3; box-shadow: 0 8px 22px rgba(31, 71, 49, .04); }
.title-row { min-width: 0; align-items: flex-start; gap: 10px; }
.title-row h1 { min-width: 0; margin: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 28px; line-height: 1.12; letter-spacing: 0; }
.title-row span { margin-top: 1px; padding: 3px 10px; color: #147a4c; background: #edf8f2; border-color: #b9ddc8; }
.heading-copy > p { max-width: 760px; margin: 10px 0 14px; color: #526058; line-height: 1.55; display: -webkit-box; overflow: hidden; -webkit-line-clamp: 1; -webkit-box-orient: vertical; }
.meta-tags { gap: 7px; }
.meta-tags span { display: inline-flex; align-items: center; gap: 5px; min-height: 28px; padding: 4px 10px; background: #f8faf9; border-color: #dce5e0; border-radius: 6px; }
.personal-node-plan { display: flex; flex-direction: column; justify-content: center; min-height: 126px; overflow: hidden; padding: 14px 16px; background: #f6fbf8; border-color: #c9e1d5; border-left-width: 1px; box-shadow: inset 3px 0 0 #168653, 0 8px 22px rgba(31, 71, 49, .045); }
.personal-node-plan .task-card-heading { display: flex; align-items: center; justify-content: space-between; gap: 12px; min-width: 0; margin-bottom: 7px; }
.personal-node-plan .task-card-heading > span { flex: 0 0 auto; color: #178754; font-size: 12px; font-weight: 700; }
.personal-node-plan h3 { margin: 0 0 5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 16px; }
.personal-node-plan p { margin: 0 0 10px; color: #415149; line-height: 1.45; display: -webkit-box; overflow: hidden; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
.personal-node-plan .task-tags,
.personal-node-plan .task-resource-row { display: flex; align-items: center; flex-wrap: nowrap; gap: 7px; min-width: 0; margin-bottom: 6px; overflow: hidden; }
.personal-node-plan .task-tags { margin-bottom: 0; }
.personal-node-plan .task-resource-row { margin-bottom: 0; }
.personal-node-plan .task-resource-row b { flex: 0 0 auto; }
.personal-node-plan .task-resource-row i { flex: 0 0 auto; }
.session-box { width: auto; min-height: 126px; align-items: center; justify-content: center; flex-direction: column; gap: 10px; padding: 12px; border-color: #d7e2dc; text-align: center; box-shadow: 0 8px 22px rgba(31,71,49,.04); }
.session-box > span { width: 32px; height: 32px; display: grid; place-items: center; color: #0f6f45; background: #edf8f2; border-radius: 50%; font-size: 19px; }
.session-copy small { display: block; color: #77847d; }
.session-box b { display: block; margin-top: 2px; color: #17211c; font-size: 24px; line-height: 1.05; }
.session-box .ant-btn { width: 100%; height: 32px; margin-left: 0; padding: 0 10px; }
.stage-nav { height: 58px; padding: 0 32px; border-bottom-color: #dfe8e3; }
.stage-nav button { min-width: 0; height: 100%; }
.stage-nav button::before { content: ""; position: absolute; left: 42px; right: 20px; top: 28px; height: 2px; background: #dfe8e3; }
.stage-nav button:not(:nth-child(4))::after { content: ""; right: 28px; top: 24px; width: 8px; height: 8px; border-top: 1px solid #9cafb6; border-right: 1px solid #9cafb6; transform: rotate(45deg); color: transparent; }
.stage-nav button i { flex: 0 0 auto; position: relative; z-index: 1; background: #fff; }
.stage-nav button span { position: relative; z-index: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; padding-right: 8px; background: #fff; }
.overall-progress { width: 92px; }
.overall-progress b { font-size: 20px; line-height: 1.1; }
@media (max-width: 1360px) { .heading-row { grid-template-columns: minmax(280px, .9fr) minmax(360px, 1.1fr); }.session-box { grid-column: 1 / -1; min-height: 58px; flex-direction: row; align-items: center; justify-content: flex-start; text-align: left; }.session-box .ant-btn { width: auto; margin-left: auto; } }
@media (max-width: 1050px) { .heading-row, .heading-row.review-mode, .study-grid { grid-template-columns: 1fr; }.stage-panel { height: 640px; }.session-box { width: auto; justify-self: stretch; }.stage-nav button::after { display: none; }.study-footer { left: 0; } }
@media (max-width: 720px) { .answer-lines, .dimension-grid { grid-template-columns: 1fr; } }
</style>
