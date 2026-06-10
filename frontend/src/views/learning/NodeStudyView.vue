<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, computed } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  ArrowLeftOutlined, FileTextOutlined, ApartmentOutlined,
  FormOutlined, CodeOutlined, ClockCircleOutlined, BookOutlined,
  ExperimentOutlined, CheckCircleFilled, PlayCircleFilled,
} from "@ant-design/icons-vue";
import { message } from "ant-design-vue";
import { notifyError } from "@/utils/notify";
import client from "@/api/client";
import { getCurrentPath, generateBranchContent } from "@/api/path";
import {
  evaluateNodeWithQuiz, evaluateBranchWithQuiz,
  type QuizResult, type NodeEvaluationResult, type CodePracticeResult,
} from "@/api/assessment";
import { generateClassroom, pollClassroomJob, getClassroomUrl } from "@/api/openmaic";
import { generateResources, getNodeResources, getGenerationStatus, type ResourceItem } from "@/api/resource";
import type { PathNode } from "@/api/path";
import { renderMarkdown } from "@/utils/markdown";
import MindMapViewer from "@/components/resource/MindMapViewer.vue";
import QuizViewer from "@/components/resource/QuizViewer.vue";
import TutorChatWidget from "@/components/tutor/TutorChatWidget.vue";
import CodePracticeCard from "@/components/assessment/CodePracticeCard.vue";

const route = useRoute();
const router = useRouter();
const courseId = Number(route.params.courseId) || 1;
const nodeId = Number(route.params.nodeId);
const isBranch = route.query.branch === "1";

const node = ref<PathNode | null>(null);
const branchId = ref<number | null>(null);
const loading = ref(false);
const assessmentUnavailable = ref(false);
const branchContentLoading = ref(false);
const branchContentText = ref("");
const showCodePractice = ref(false);
const codePracticeResult = ref<CodePracticeResult | null>(null);
const showQuiz = ref(false);
const quizAnswers = ref<Record<number, string>>({});
const quizSubmitted = ref(false);
const evalResult = ref<NodeEvaluationResult | null>(null);
const submittingQuiz = ref(false);
const quizQuestions = ref<any[]>([]);
const resources = ref<ResourceItem[]>([]);
const resourcesLoading = ref(false);
const activeResourceTab = ref("doc");
const classroomLoading = ref(false);
const classroomUrl = ref<string | null>(null);
const classroomError = ref(false);
const classroomStatus = ref("");
let pollingTimer: ReturnType<typeof setInterval> | null = null;
let resourcePollTimer: ReturnType<typeof setInterval> | null = null;

// 学习计时器（持久化）
const studyTime = ref(0);
let timerInterval: ReturnType<typeof setInterval> | null = null;
let sessionId: number | null = null;
const formattedTime = computed(() => {
  const h = Math.floor(studyTime.value / 3600);
  const m = Math.floor((studyTime.value % 3600) / 60);
  const s = studyTime.value % 60;
  if (h > 0) return `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
});

async function startTimer() {
  if (timerInterval) return;
  try {
    const { data } = await client.post("/api/statistics/session/start", null, {
      params: { course_id: courseId, node_id: nodeId },
    });
    if (data.code === 0 && data.data) sessionId = data.data.session_id;
  } catch { /* ignore */ }
  timerInterval = setInterval(() => studyTime.value++, 1000);
}
async function stopTimer() {
  if (timerInterval) { clearInterval(timerInterval); timerInterval = null; }
  if (sessionId) {
    try {
      await client.post(`/api/statistics/session/${sessionId}/stop`, null, {
        params: { duration_seconds: studyTime.value },
      });
    } catch { /* ignore */ }
    sessionId = null;
  }
}

const resourceTypes = [
  { key: "doc", label: "讲解文档", icon: FileTextOutlined, color: "#4f6ef6" },
  { key: "mindmap", label: "思维导图", icon: ApartmentOutlined, color: "#8b5cf6" },
  { key: "quiz", label: "练习题", icon: FormOutlined, color: "#f59e0b" },
  { key: "code", label: "代码案例", icon: CodeOutlined, color: "#22c55e" },
];

const categoryColors: Record<string, string> = { concept: "blue", technique: "cyan", algorithm: "purple", theory: "orange", tool: "green" };
const categoryLabels: Record<string, string> = { concept: "概念", technique: "技术", algorithm: "算法", theory: "理论", tool: "工具" };
const dimLabels: Record<string, string> = {
  concept_understanding: "概念理解", detail_recall: "细节记忆", application: "应用能力",
  overall_mastery: "整体掌握", concept_completeness: "体系完整性", practical_ability: "实践能力",
};

// ── 资源 ──
function getResourceByType(type: string): ResourceItem | undefined { return resources.value.find((r) => r.resource_type === type); }
function renderedContent(res: ResourceItem): string {
  if (!res.content) return "<p>暂无内容</p>";
  if (res.resource_type === "quiz") {
    try {
      const quiz = JSON.parse(res.content);
      return (quiz.questions || []).map((q: any, i: number) =>
        `<div style="margin-bottom:16px;padding:12px;background:#f5f7fa;border-radius:8px;"><p><strong>${i + 1}. [${q.type}] ${q.question}</strong></p>${q.options ? `<p>${q.options.join("<br>")}</p>` : ""}<p style="color:#22c55e;">答案：${q.answer}</p><p style="color:#888;">解析：${q.explanation}</p></div>`
      ).join("");
    } catch { return `<pre>${res.content}</pre>`; }
  }
  return renderMarkdown(res.content);
}

async function fetchResources(knowledgeNodeId: string) {
  resourcesLoading.value = true;
  try {
    const { data } = await getNodeResources(knowledgeNodeId);
    if (data.code === 0 && data.data) {
      const resList = (data.data as any).resources;
      if (resList && resList.length > 0) {
        resources.value = resList; resourcesLoading.value = false; return;
      }
    }
    await generateResources(knowledgeNodeId, courseId);
    resourcePollTimer = setInterval(async () => {
      try {
        const { data: sd } = await getGenerationStatus(knowledgeNodeId);
        if (sd.code === 0 && sd.data) {
          if (sd.data.status === "completed" || sd.data.status === "error") {
            clearInterval(resourcePollTimer!); resourcePollTimer = null;
            const { data: rd } = await getNodeResources(knowledgeNodeId);
            if (rd.code === 0 && rd.data) resources.value = (rd.data as any).resources || [];
            resourcesLoading.value = false;
          }
        }
      } catch (e) { console.warn("[NodeStudyView] resource poll error", e); clearInterval(resourcePollTimer!); resourcePollTimer = null; resourcesLoading.value = false; }
    }, 5000);
  } catch (e) { console.warn("[NodeStudyView] fetchResources error", e); resourcesLoading.value = false; }
}

// ── 课堂 ──
function clearClassroomPolling() { if (pollingTimer) { clearInterval(pollingTimer); pollingTimer = null; } }
async function startClassroomGeneration(topic: string) {
  classroomLoading.value = true; classroomError.value = false; classroomStatus.value = "创建中...";
  try {
    const { jobId } = await generateClassroom({ requirement: topic });
    classroomStatus.value = "课堂生成中...";
    pollingTimer = setInterval(async () => {
      try {
        const job = await pollClassroomJob(jobId);
        classroomStatus.value = job.message || `生成中...`;
        if (job.done) {
          clearClassroomPolling();
          if (job.status === "succeeded" && job.result) { classroomUrl.value = getClassroomUrl(job.result.classroomId); classroomLoading.value = false; }
          else { classroomError.value = true; classroomLoading.value = false; }
        }
      } catch (e) { console.warn("[NodeStudyView] classroom poll error", e); clearClassroomPolling(); classroomError.value = true; classroomLoading.value = false; }
    }, 5000);
  } catch (e) { console.warn("[NodeStudyView] classroom start error", e); classroomError.value = true; classroomLoading.value = false; }
}

// ── 评估 ──
function extractQuizQuestions(): any[] {
  const quizRes = getResourceByType("quiz");
  if (!quizRes?.content) return [];
  try { return JSON.parse(quizRes.content).questions || []; } catch { return []; }
}
function startEvalFlow() {
  quizQuestions.value = extractQuizQuestions();
  if (quizQuestions.value.length === 0) { assessmentUnavailable.value = true; message.warning("评估题尚未生成完成"); return; }
  assessmentUnavailable.value = false;
  showCodePractice.value = true; codePracticeResult.value = null;
}
function handleCodeSubmit(result: CodePracticeResult) { codePracticeResult.value = result; showCodePractice.value = false; showQuiz.value = true; quizAnswers.value = {}; quizSubmitted.value = false; evalResult.value = null; }
function handleCodeSkip() { codePracticeResult.value = null; showCodePractice.value = false; showQuiz.value = true; quizAnswers.value = {}; quizSubmitted.value = false; evalResult.value = null; }
async function submitQuizEval() {
  if (submittingQuiz.value) return; submittingQuiz.value = true;
  const results: QuizResult[] = quizQuestions.value.map((q: any, i: number) => {
    const sa = (quizAnswers.value[i] || "").trim(); const ca = (q.answer || "").trim();
    return { question: q.question || "", student_answer: sa, correct_answer: ca,
      is_correct: q.type === "choice" && q.options?.length > 0 ? sa.startsWith(ca) || sa === ca : sa.toLowerCase() === ca.toLowerCase() };
  });
  try {
    const apiCall = isBranch && branchId.value ? evaluateBranchWithQuiz(branchId.value, results, codePracticeResult.value) : evaluateNodeWithQuiz(nodeId, results, codePracticeResult.value);
    const { data } = await apiCall;
    if (data.code === 0 && data.data) { evalResult.value = data.data; quizSubmitted.value = true; message[data.data.passed ? "success" : "warning"](`${data.data.passed ? "通过" : "需补强"}，${data.data.score}分`); }
    else message.error(data.message || "评估失败");
  } catch (err) { notifyError(err, "评估请求失败"); } finally { submittingQuiz.value = false; }
}
async function fetchBranchContent(bId: number) {
  branchContentLoading.value = true;
  try { const { data } = await generateBranchContent(bId); if (data.code === 0 && data.data) branchContentText.value = data.data.content; } catch (e) { console.warn("[NodeStudyView] branch content error", e); } finally { branchContentLoading.value = false; }
}
function continueStudy() {
  showCodePractice.value = false; codePracticeResult.value = null; showQuiz.value = false; quizSubmitted.value = false; evalResult.value = null;
  assessmentUnavailable.value = false; quizAnswers.value = {}; quizQuestions.value = [];
  if (branchId.value) fetchBranchContent(branchId.value);
}

function goBack() { router.push(`/learning/${courseId}`); }

onMounted(async () => {
  loading.value = true; startTimer();
  try {
    const { data } = await getCurrentPath(courseId);
    if (data.code === 0 && data.data) {
      const found = data.data.nodes.find((n: PathNode) => n.id === nodeId);
      if (found) {
        node.value = found; branchId.value = found.branch_id;
        if (isBranch) {
          if (found.branch_id) fetchBranchContent(found.branch_id);
          fetchResources(found.knowledge_node_id);
        } else { startClassroomGeneration(found.knowledge_node_name); fetchResources(found.knowledge_node_id); }
      }
    }
  } catch (e) { console.warn("[NodeStudyView] init error", e); } finally { loading.value = false; }
});

onBeforeUnmount(() => { clearClassroomPolling(); if (resourcePollTimer) clearInterval(resourcePollTimer); stopTimer(); });
</script>

<template>
  <div class="study-root">
    <a-spin :spinning="loading">
      <!-- ═══════ 顶部返回 ═══════ -->
      <div class="topbar">
        <a-breadcrumb>
          <a-breadcrumb-item>
            <a @click="goBack">机器学习</a>
          </a-breadcrumb-item>
          <a-breadcrumb-item v-if="node?.chapter_name">
            {{ node.chapter_name }}
          </a-breadcrumb-item>
          <a-breadcrumb-item>
            <strong>{{ node?.knowledge_node_name }}</strong>
          </a-breadcrumb-item>
        </a-breadcrumb>
        <a-tag v-if="isBranch" color="warning">巩固练习</a-tag>
      </div>

      <div v-if="node" class="study-layout">
        <!-- ═══════ 左侧：学习内容 (70%) ═══════ -->
        <div class="study-main">
          <!-- 节点信息 -->
          <div class="node-header">
            <BookOutlined style="font-size: 22px; color: var(--color-primary-500);" />
            <div>
              <h2>{{ node.knowledge_node_name }}</h2>
              <div class="node-meta-row">
                <a-tag v-if="node.category" :color="categoryColors[node.category] || 'default'" size="small">{{ categoryLabels[node.category] || node.category }}</a-tag>
                <span class="meta-text"><ClockCircleOutlined /> {{ node.suggested_duration_minutes }} 分钟</span>
              </div>
            </div>
          </div>
          <p v-if="node.description" class="node-desc">{{ node.description }}</p>

          <!-- 分支内容 -->
          <div v-if="isBranch && branchContentText" class="branch-content">
            <div class="branch-content-header">个性化巩固材料</div>
            <div class="branch-content-body" v-html="renderMarkdown(branchContentText)"></div>
          </div>

          <!-- 学习资源 Tabs -->
          <div class="resource-section">
            <a-tabs v-model:activeKey="activeResourceTab" size="small">
              <a-tab-pane v-for="rt in resourceTypes" :key="rt.key">
                <template #tab><component :is="rt.icon" /> {{ rt.label }}</template>
                <div v-if="getResourceByType(rt.key)" class="resource-body">
                  <MindMapViewer v-if="rt.key === 'mindmap'" :content="getResourceByType(rt.key)!.content || ''" />
                  <QuizViewer v-else-if="rt.key === 'quiz'" :content="getResourceByType(rt.key)!.content || ''" />
                  <div v-else class="markdown-body" v-html="renderedContent(getResourceByType(rt.key)!)"></div>
                </div>
                <div v-else class="resource-empty">
                  <a-spin v-if="resourcesLoading" tip="生成中..." />
                  <a-empty v-else description="资源生成中..." />
                </div>
              </a-tab-pane>
            </a-tabs>
          </div>

          <!-- AI 课堂 -->
          <div v-if="!isBranch" class="classroom-section">
            <h4><ExperimentOutlined style="color: #8b5cf6; margin-right: 6px;" />AI 互动课堂</h4>
            <div v-if="classroomLoading" class="classroom-status">
              <a-spin size="small" /> {{ classroomStatus }}
              <a-progress :percent="undefined" status="active" style="max-width: 200px; margin: 8px auto;" />
            </div>
            <div v-else-if="classroomError" class="classroom-error-state">
              <span>生成失败</span>
              <a-button type="link" @click="startClassroomGeneration(node!.knowledge_node_name)">重试</a-button>
            </div>
            <div v-else-if="classroomUrl" class="classroom-iframe-wrap">
              <iframe :src="classroomUrl" class="classroom-iframe" title="AI课堂" allow="microphone; camera" allowfullscreen />
            </div>
          </div>

          <!-- ═══════ 评估流程 ═══════ -->
          <!-- 入口 -->
          <div v-if="!showCodePractice && !showQuiz && !quizSubmitted" class="eval-entry">
            <a-alert v-if="assessmentUnavailable" type="warning" show-icon message="评估题尚未就绪" style="margin-bottom:12px;" />
            <a-button type="primary" size="large" block :disabled="resourcesLoading" @click="startEvalFlow">
              {{ resourcesLoading ? "资源生成中..." : "提交学习评估" }}
            </a-button>
          </div>

          <!-- 代码练习 -->
          <CodePracticeCard v-if="showCodePractice" @submit="handleCodeSubmit" @skip="handleCodeSkip" />

          <!-- 答题 -->
          <div v-if="showQuiz && !quizSubmitted" class="quiz-section">
            <h4>请作答</h4>
            <div v-for="(q, qi) in quizQuestions" :key="qi" class="quiz-item">
              <p class="quiz-q">{{ qi + 1 }}. {{ q.question }}</p>
              <a-radio-group v-if="q.options?.length" v-model:value="quizAnswers[qi]" style="display:flex;flex-direction:column;gap:6px;">
                <a-radio v-for="(opt, oi) in q.options" :key="oi" :value="opt">{{ opt }}</a-radio>
              </a-radio-group>
              <a-input v-else v-model:value="quizAnswers[qi]" placeholder="输入答案" style="max-width:400px;" />
            </div>
            <a-button type="primary" size="large" :loading="submittingQuiz" @click="submitQuizEval">提交答案</a-button>
          </div>

          <!-- 评估结果 -->
          <div v-if="quizSubmitted && evalResult" class="eval-result">
            <a-result :status="evalResult.passed ? 'success' : 'warning'"
              :title="`${evalResult.passed ? '通过' : '需补强'} — ${evalResult.score} 分`"
              :sub-title="evalResult.understanding_summary" />
            <div v-if="evalResult.dimension_scores" class="dim-scores">
              <h4>维度评分</h4>
              <div v-for="(val, key) in evalResult.dimension_scores" :key="key" class="dim-row">
                <span class="dim-label">{{ dimLabels[key] || key }}</span>
                <a-progress :percent="val" :size="'small'" :stroke-color="val >= 70 ? 'var(--color-success)' : 'var(--color-warning)'" style="flex:1;margin:0 12px;" />
                <span>{{ val }}分</span>
              </div>
            </div>
            <div v-if="evalResult.weak_points?.length" class="weak-pts">
              <h4>薄弱环节</h4>
              <a-tag v-for="(wp, i) in evalResult.weak_points" :key="i" color="warning" style="margin:4px;">{{ wp }}</a-tag>
            </div>

            <!-- 路径调整通知 -->
            <div v-if="evalResult.path_adjusted && evalResult.path_adjustment" class="path-adjust-notice">
              <a-alert type="info" show-icon :message="'学习路径已自动调整'" :description="evalResult.path_adjustment.summary || '后续节点已根据你的表现进行调整'" />
              <div v-if="evalResult.path_adjustment.adjustments?.length" class="adj-changes">
                <div v-for="(adj, i) in evalResult.path_adjustment.adjustments" :key="i" class="adj-change-item">
                  <a-tag :color="adj.action === 'skip' ? 'default' : adj.action === 'insert' ? 'green' : adj.action === 'deepen' ? 'orange' : 'blue'" size="small">
                    {{ adj.action === 'skip' ? '跳过' : adj.action === 'insert' ? '新增' : adj.action === 'reorder' ? '排序' : adj.action === 'deepen' ? '深入' : adj.action === 'compress' ? '快速' : adj.action }}
                  </a-tag>
                  <span style="font-size:var(--text-sm);color:var(--color-text-secondary);">{{ adj.reason }}</span>
                </div>
              </div>
            </div>

            <div class="eval-actions">
              <a-button v-if="evalResult.passed" type="primary" size="large" @click="goBack">查看更新后的课程地图</a-button>
              <a-button v-else-if="isBranch" type="primary" size="large" @click="continueStudy">继续巩固学习</a-button>
              <a-button v-else type="primary" size="large" @click="goBack">返回查看补强分支</a-button>
            </div>
          </div>
        </div>

        <!-- ═══════ 右侧：学习面板 (30%) ═══════ -->
        <div class="study-sidebar">
          <div class="sidebar-card">
            <h4>学习进度</h4>
            <div class="progress-ring">
              <a-progress type="circle" :percent="resources.length === 0 ? 0 : resources.length >= 4 ? 100 : resources.length * 25" :width="100" />
            </div>
            <div class="progress-detail">
              <div class="pd-item"><CheckCircleFilled :style="{ color: resources.length >= 1 ? 'var(--color-success)' : 'var(--color-text-muted)' }" /> 文档</div>
              <div class="pd-item"><CheckCircleFilled :style="{ color: resources.length >= 2 ? 'var(--color-success)' : 'var(--color-text-muted)' }" /> 导图</div>
              <div class="pd-item"><CheckCircleFilled :style="{ color: resources.length >= 3 ? 'var(--color-success)' : 'var(--color-text-muted)' }" /> 练习</div>
              <div class="pd-item"><CheckCircleFilled :style="{ color: resources.length >= 4 ? 'var(--color-success)' : 'var(--color-text-muted)' }" /> 代码</div>
            </div>
          </div>

          <div class="sidebar-card">
            <h4><ClockCircleOutlined /> 学习计时</h4>
            <div class="timer-display">{{ formattedTime }}</div>
          </div>

          <div class="sidebar-card">
            <h4>学习提示</h4>
            <p class="tip-text">建议先阅读讲解文档，再看思维导图建立知识框架，最后通过练习题检验掌握程度。</p>
          </div>
        </div>
      </div>

      <a-empty v-if="!node && !loading" description="节点不存在" />
    </a-spin>

    <TutorChatWidget :node-id="nodeId" :node-name="node?.knowledge_node_name || ''" :course-id="courseId" />
  </div>
</template>

<style scoped>
.study-root {
  max-width: var(--space-content-max-width);
  margin: 0 auto;
}

.topbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.study-layout {
  display: grid;
  grid-template-columns: 1fr 280px;
  gap: 24px;
  align-items: start;
}

/* ── 左侧主内容 ── */
.study-main {
  min-width: 0;
}

.node-header {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-bottom: 8px;
}

.node-header h2 {
  font-size: var(--text-xl);
  margin: 0 0 4px 0;
}

.node-meta-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.meta-text {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

.node-desc {
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  line-height: 1.6;
  margin: 8px 0 16px;
}

/* 分支内容 */
.branch-content {
  background: var(--color-warning-light);
  border-radius: var(--radius-md);
  border-left: 3px solid var(--color-warning);
  padding: 16px;
  margin-bottom: 16px;
}

.branch-content-header {
  font-weight: 600;
  color: var(--color-warning-dark);
  margin-bottom: 8px;
}

.branch-content-body {
  font-size: var(--text-sm);
  line-height: 1.8;
  max-height: 300px;
  overflow-y: auto;
}

/* 资源 */
.resource-section {
  margin-bottom: 16px;
}

.resource-body {
  min-height: 200px;
}

.resource-empty {
  min-height: 150px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.markdown-body {
  font-size: var(--text-sm);
  line-height: 1.8;
  max-height: 500px;
  overflow-y: auto;
}

/* 课堂 */
.classroom-section {
  margin-bottom: 20px;
}

.classroom-section h4 { margin-bottom: 8px; }

.classroom-status {
  text-align: center;
  padding: 32px;
  background: var(--color-bg-card);
  border-radius: var(--radius-sm);
}

.classroom-error-state {
  text-align: center;
  padding: 24px;
  color: var(--color-text-muted);
}

.classroom-iframe-wrap {
  border-radius: var(--radius-md);
  overflow: hidden;
  box-shadow: var(--shadow-sm);
}

.classroom-iframe {
  width: 100%;
  height: 600px;
  border: none;
}

/* 评估 */
.eval-entry { margin-top: 24px; text-align: center; }
.quiz-section { background: var(--color-bg-card); border-radius: var(--radius-md); padding: 20px; box-shadow: var(--shadow-xs); }
.quiz-section h4 { margin-bottom: 16px; }
.quiz-item { margin-bottom: 16px; padding-bottom: 12px; border-bottom: 1px solid var(--color-border-light); }
.quiz-q { font-weight: 500; margin-bottom: 6px; }
.eval-result { text-align: center; }
.dim-scores { margin-top: 12px; }
.dim-scores h4 { margin-bottom: 10px; }
.dim-row { display: flex; align-items: center; margin-bottom: 6px; }
.dim-label { width: 80px; font-size: var(--text-sm); color: var(--color-text-secondary); flex-shrink: 0; }
.weak-pts { margin-top: 12px; }
.weak-pts h4 { margin-bottom: 8px; }
.eval-actions { margin-top: 20px; }

/* ── 路径调整通知 ── */
.path-adjust-notice {
  margin-top: 16px;
  padding: 12px;
  background: var(--color-primary-50);
  border-radius: var(--radius-md);
  border: 1px solid var(--color-primary-200);
}

.adj-changes {
  margin-top: 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.adj-change-item {
  display: flex;
  align-items: center;
  gap: 8px;
}

/* ── 右侧面板 ── */
.study-sidebar {
  display: flex;
  flex-direction: column;
  gap: 16px;
  position: sticky;
  top: 20px;
}

.sidebar-card {
  background: var(--color-bg-card);
  border-radius: var(--radius-md);
  padding: 16px;
  box-shadow: var(--shadow-xs);
}

.sidebar-card h4 {
  font-size: var(--text-sm);
  margin: 0 0 12px 0;
}

.progress-ring {
  display: flex;
  justify-content: center;
  margin-bottom: 12px;
}

.progress-detail {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px;
}

.pd-item {
  font-size: var(--text-xs);
  color: var(--color-text-secondary);
  display: flex;
  align-items: center;
  gap: 4px;
}

.timer-display {
  font-size: var(--text-2xl);
  font-weight: 700;
  font-family: var(--font-mono);
  color: var(--color-primary-500);
  text-align: center;
  padding: 8px 0;
}

.tip-text {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  line-height: 1.7;
  margin: 0;
}

@media (max-width: 800px) {
  .study-layout {
    grid-template-columns: 1fr;
  }
  .study-sidebar {
    position: static;
  }
}
</style>
