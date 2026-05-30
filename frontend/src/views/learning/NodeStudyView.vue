<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  ArrowLeftOutlined,
  FileTextOutlined,
  ApartmentOutlined,
  FormOutlined,
  CodeOutlined,
  ClockCircleOutlined,
  BookOutlined,
  ExperimentOutlined,
} from "@ant-design/icons-vue";
import { message } from "ant-design-vue";
import { getCurrentPath, generateBranchContent } from "@/api/path";
import {
  evaluateNodeWithQuiz,
  evaluateBranchWithQuiz,
  type QuizResult,
  type NodeEvaluationResult,
  type CodePracticeResult,
} from "@/api/assessment";
import {
  generateClassroom,
  pollClassroomJob,
  getClassroomUrl,
} from "@/api/openmaic";
import {
  generateResources,
  getNodeResources,
  getGenerationStatus,
  type ResourceItem,
} from "@/api/resource";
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

// 副本节点补强内容
const branchContentLoading = ref(false);
const branchContentText = ref("");

// 代码练习
const showCodePractice = ref(false);
const codePracticeResult = ref<CodePracticeResult | null>(null);

// 答题评估模式
const showQuiz = ref(false);
const quizAnswers = ref<Record<number, string>>({});
const quizSubmitted = ref(false);
const evalResult = ref<NodeEvaluationResult | null>(null);
const submittingQuiz = ref(false);
const quizQuestions = ref<any[]>([]);

// 学习资源
const resources = ref<ResourceItem[]>([]);
const resourcesLoading = ref(false);
const activeResourceTab = ref("doc");

// AI 互动课堂 — 自动生成
const classroomLoading = ref(false);
const classroomUrl = ref<string | null>(null);
const classroomError = ref(false);
const classroomStatus = ref("");
let pollingTimer: ReturnType<typeof setInterval> | null = null;

/** 清除轮询定时器 */
function clearClassroomPolling() {
  if (pollingTimer) {
    clearInterval(pollingTimer);
    pollingTimer = null;
  }
}

/** 触发课堂生成 + 轮询 */
async function startClassroomGeneration(topic: string) {
  classroomLoading.value = true;
  classroomError.value = false;
  classroomStatus.value = "正在创建课堂生成任务...";
  try {
    const { jobId } = await generateClassroom({ requirement: topic });
    classroomStatus.value = "课堂生成中，预计 1-3 分钟...";
    pollingTimer = setInterval(async () => {
      try {
        const job = await pollClassroomJob(jobId);
        classroomStatus.value = job.message || `生成中... ${job.progress || 0}%`;
        if (job.done) {
          clearClassroomPolling();
          if (job.status === "succeeded" && job.result) {
            classroomUrl.value = getClassroomUrl(job.result.classroomId);
            classroomLoading.value = false;
          } else {
            classroomError.value = true;
            classroomLoading.value = false;
          }
        }
      } catch {
        clearClassroomPolling();
        classroomError.value = true;
        classroomLoading.value = false;
      }
    }, 5000);
  } catch {
    classroomError.value = true;
    classroomLoading.value = false;
  }
}

/** 重试课堂生成 */
function retryClassroom() {
  if (node.value) {
    classroomUrl.value = null;
    startClassroomGeneration(node.value.knowledge_node_name);
  }
}

const categoryColors: Record<string, string> = {
  concept: "blue", technique: "cyan", algorithm: "purple", theory: "orange", tool: "green",
};
const categoryLabels: Record<string, string> = {
  concept: "概念", technique: "技术", algorithm: "算法", theory: "理论", tool: "工具",
};

const resourceTypes = [
  { key: "doc", label: "讲解文档", icon: FileTextOutlined, color: "#1890ff" },
  { key: "mindmap", label: "思维导图", icon: ApartmentOutlined, color: "#722ed1" },
  { key: "quiz", label: "练习题", icon: FormOutlined, color: "#fa8c16" },
  { key: "code", label: "代码案例", icon: CodeOutlined, color: "#52c41a" },
];

onMounted(async () => {
  loading.value = true;
  try {
    const { data } = await getCurrentPath(courseId);
    if (data.code === 0 && data.data) {
      const found = data.data.nodes.find((n: PathNode) => n.id === nodeId);
      if (found) {
        node.value = found;
        branchId.value = found.branch_id;
        if (isBranch) {
          // 副本模式：只生成个性化补强内容，不加载资源和AI课堂
          if (found.branch_id) {
            fetchBranchContent(found.branch_id);
          }
        } else {
          // 主干模式：加载 AI 互动课堂 + 学习资源
          startClassroomGeneration(found.knowledge_node_name);
          fetchResources(found.knowledge_node_id);
        }
      }
    }
  } catch { /* ignore */ } finally { loading.value = false; }
});

onBeforeUnmount(() => {
  clearClassroomPolling();
  if (resourcePollTimer) {
    clearInterval(resourcePollTimer);
    resourcePollTimer = null;
  }
});

let resourcePollTimer: ReturnType<typeof setInterval> | null = null;

async function fetchResources(knowledgeNodeId: string) {
  resourcesLoading.value = true;
  try {
    // 先尝试获取已有资源
    const { data } = await getNodeResources(knowledgeNodeId);
    if (data.code === 0 && data.data && data.data.resources.length > 0) {
      resources.value = data.data.resources;
      resourcesLoading.value = false;
      return;
    }
    // 没有资源则触发生成 + 轮询
    await generateResources(knowledgeNodeId, courseId);
    resourcePollTimer = setInterval(async () => {
      try {
        const { data: statusData } = await getGenerationStatus(knowledgeNodeId);
        if (statusData.code === 0 && statusData.data) {
          if (statusData.data.status === "completed") {
            clearInterval(resourcePollTimer!);
            resourcePollTimer = null;
            const { data: resData } = await getNodeResources(knowledgeNodeId);
            if (resData.code === 0 && resData.data) {
              resources.value = resData.data.resources;
            }
            resourcesLoading.value = false;
          } else if (statusData.data.status === "error") {
            clearInterval(resourcePollTimer!);
            resourcePollTimer = null;
            resourcesLoading.value = false;
          }
        }
      } catch {
        clearInterval(resourcePollTimer!);
        resourcePollTimer = null;
        resourcesLoading.value = false;
      }
    }, 5000);
  } catch { resourcesLoading.value = false; }
}

function getResourceByType(type: string): ResourceItem | undefined {
  return resources.value.find((r) => r.resource_type === type);
}

function renderedContent(res: ResourceItem): string {
  if (!res.content) return "<p>暂无内容</p>";
  if (res.resource_type === "quiz") {
    try {
      const quiz = JSON.parse(res.content);
      const questions = quiz.questions || [];
      return questions
        .map(
          (q: any, i: number) =>
            `<div style="margin-bottom:16px;padding:12px;background:#fafafa;border-radius:8px;">
              <p><strong>${i + 1}. [${q.type}] ${q.question}</strong></p>
              ${q.options ? `<p>${q.options.join("<br>")}</p>` : ""}
              <p style="color:#52c41a;">答案：${q.answer}</p>
              <p style="color:#888;">解析：${q.explanation}</p>
            </div>`,
        )
        .join("");
    } catch {
      return `<pre>${res.content}</pre>`;
    }
  }
  return renderMarkdown(res.content);
}

function goBack() {
  router.push(`/learning/${courseId}`);
}

/** 从 quiz 资源中提取题目 */
function extractQuizQuestions(): any[] {
  const quizRes = getResourceByType("quiz");
  if (!quizRes?.content) return [];
  try {
    const quiz = JSON.parse(quizRes.content);
    return quiz.questions || [];
  } catch {
    return [];
  }
}

/** 点击"提交学习评估"→ 先显示代码练习 */
function startEvalFlow() {
  // 预加载测验题目
  quizQuestions.value = extractQuizQuestions();
  if (quizQuestions.value.length === 0) {
    assessmentUnavailable.value = true;
    message.warning("评估题尚未生成完成，请稍后再提交学习评估");
    return;
  }
  assessmentUnavailable.value = false;
  // 先展示代码练习
  showCodePractice.value = true;
  codePracticeResult.value = null;
}

/** 代码练习提交后 → 进入测验 */
function handleCodeSubmit(result: CodePracticeResult) {
  codePracticeResult.value = result;
  showCodePractice.value = false;
  showQuiz.value = true;
  quizAnswers.value = {};
  quizSubmitted.value = false;
  evalResult.value = null;
}

/** 跳过代码练习 → 直接进入测验 */
function handleCodeSkip() {
  codePracticeResult.value = null;
  showCodePractice.value = false;
  showQuiz.value = true;
  quizAnswers.value = {};
  quizSubmitted.value = false;
  evalResult.value = null;
}

/** 提交答题评估 */
async function submitQuizEval() {
  if (submittingQuiz.value) return;
  submittingQuiz.value = true;

  const results: QuizResult[] = quizQuestions.value.map((q: any, i: number) => {
    const studentAnswer = (quizAnswers.value[i] || "").trim();
    const correctAnswer = (q.answer || "").trim();
    // 选择题：radio 绑定的是完整选项文本（如 "A. xxx"），而答案存储的是选项字母
    // 用 startsWith 比对；填空/简答题忽略大小写
    const isCorrect = q.type === "choice" && q.options?.length > 0
      ? studentAnswer.startsWith(correctAnswer) || studentAnswer === correctAnswer
      : studentAnswer.toLowerCase() === correctAnswer.toLowerCase();
    return {
      question: q.question || "",
      student_answer: studentAnswer,
      correct_answer: correctAnswer,
      is_correct: isCorrect,
    };
  });

  try {
    const apiCall = isBranch && branchId.value
      ? evaluateBranchWithQuiz(branchId.value, results, codePracticeResult.value)
      : evaluateNodeWithQuiz(nodeId, results, codePracticeResult.value);

    const { data } = await apiCall;
    if (data.code === 0 && data.data) {
      evalResult.value = data.data;
      quizSubmitted.value = true;

      if (data.data.passed) {
        message.success(`评估通过！得分 ${data.data.score} 分`);
      } else {
        message.warning(`需要补强，得分 ${data.data.score} 分`);
      }
    } else {
      message.error(data.message || "评估失败");
    }
  } catch {
    message.error("评估请求失败");
  } finally {
    submittingQuiz.value = false;
  }
}

/** 获取副本节点的个性化补强内容 */
async function fetchBranchContent(bId: number) {
  branchContentLoading.value = true;
  try {
    const { data } = await generateBranchContent(bId);
    if (data.code === 0 && data.data) {
      branchContentText.value = data.data.content;
      // 刷新资源列表以包含新生成的补强材料
      if (node.value) {
        await refreshResources(node.value.knowledge_node_id);
      }
    }
  } catch { /* ignore */ } finally {
    branchContentLoading.value = false;
  }
}

/** 重新加载资源（不触发新的生成） */
async function refreshResources(knowledgeNodeId: string) {
  try {
    const { data } = await getNodeResources(knowledgeNodeId);
    if (data.code === 0 && data.data && data.data.resources.length > 0) {
      resources.value = data.data.resources;
    }
  } catch { /* ignore */ }
}

/** 分支评估不通过时，继续学习（重置评估状态，留在副本节点） */
function continueStudy() {
  showCodePractice.value = false;
  codePracticeResult.value = null;
  showQuiz.value = false;
  quizSubmitted.value = false;
  evalResult.value = null;
  assessmentUnavailable.value = false;
  quizAnswers.value = {};
  quizQuestions.value = [];
  // 重新获取最新的个性化补强内容
  if (branchId.value) {
    fetchBranchContent(branchId.value);
  }
}
</script>

<template>
  <div class="study-root">
    <a-spin :spinning="loading">
      <!-- 顶部导航 -->
      <div class="study-topbar">
        <a-button type="text" @click="goBack">
          <ArrowLeftOutlined /> 返回学习路径
        </a-button>
      </div>

      <!-- 节点信息 -->
      <a-card v-if="node" class="info-card" size="small">
        <div class="info-header">
          <BookOutlined style="font-size: 24px; color: #1890ff;" />
          <div class="info-title">
            <h2>{{ node.knowledge_node_name }}</h2>
            <a-space>
              <a-tag v-if="node.category" :color="categoryColors[node.category] || 'default'">
                {{ categoryLabels[node.category] || node.category }}
              </a-tag>
              <a-tag v-if="isBranch" color="warning">巩固练习</a-tag>
            </a-space>
          </div>
        </div>
        <p v-if="node.description" class="info-desc">{{ node.description }}</p>
        <div class="info-meta">
          <ClockCircleOutlined />
          <span>建议学习时长：{{ node.suggested_duration_minutes }} 分钟</span>
        </div>
      </a-card>

      <!-- 副本节点：个性化补强内容 -->
      <a-card v-if="node && isBranch && (branchContentText || branchContentLoading)" class="branch-content-card" size="small">
        <div class="branch-content-header">
          <span style="font-weight:600;color:#d46b08;">个性化巩固材料</span>
          <a-tag v-if="branchContentText" color="orange">已生成</a-tag>
          <a-spin v-else size="small" />
        </div>
        <div v-if="branchContentText" class="branch-content-body" v-html="renderMarkdown(branchContentText)"></div>
      </a-card>

      <a-divider v-if="node && isBranch && branchContentText" style="margin: 24px 0; border-color: #e8e8e8;" />

      <!-- 学习资源（主干节点） -->
      <div v-if="node && !isBranch" class="resource-section">
        <h3 class="section-title">学习资源</h3>
        <a-card class="resource-panel" size="small">
          <a-tabs v-model:activeKey="activeResourceTab" size="small">
            <a-tab-pane v-for="res in resourceTypes" :key="res.key" :tab="res.label">
              <div v-if="getResourceByType(res.key)" class="resource-body">
                <MindMapViewer v-if="res.key === 'mindmap'" :content="getResourceByType(res.key)!.content || ''" />
                <QuizViewer v-else-if="res.key === 'quiz'" :content="getResourceByType(res.key)!.content || ''" />
                <div v-else class="resource-content" v-html="renderedContent(getResourceByType(res.key)!)"></div>
              </div>
              <div v-else class="resource-empty">
                <a-spin v-if="resourcesLoading" tip="资源生成中..." />
                <a-empty v-else description="资源生成中，请稍候..." />
              </div>
            </a-tab-pane>
          </a-tabs>
        </a-card>
      </div>

      <a-divider v-if="node && !isBranch" style="margin: 24px 0; border-color: #e8e8e8;" />

      <!-- AI 互动课堂 (OpenMAIC) — 主干节点 -->
      <div v-if="node && !isBranch" class="classroom-section">
        <h3 class="section-title">
          <ExperimentOutlined style="margin-right: 6px; color: #722ed1;" />
          AI 互动课堂
        </h3>

        <!-- 生成中 -->
        <a-card v-if="classroomLoading" class="classroom-status-card">
          <a-spin tip="AI 课堂生成中...">
            <div class="classroom-generating">
              <ExperimentOutlined style="font-size: 36px; color: #722ed1; margin-bottom: 16px;" />
              <p class="generating-topic">主题：<strong>{{ node.knowledge_node_name }}</strong></p>
              <p class="generating-status">{{ classroomStatus }}</p>
              <a-progress :percent="undefined" status="active" style="max-width: 300px; margin: 12px auto;" />
              <p class="generating-note">系统正在自动调用 AI 多智能体生成沉浸式互动课堂，请耐心等待...</p>
            </div>
          </a-spin>
        </a-card>

        <!-- 生成失败 -->
        <a-card v-else-if="classroomError" class="classroom-status-card">
          <div class="classroom-error">
            <ExperimentOutlined style="font-size: 36px; color: #ff4d4f; margin-bottom: 12px;" />
            <p>课堂生成失败，请重试</p>
            <a-button type="primary" @click="retryClassroom" style="margin-top: 12px;">
              重新生成
            </a-button>
          </div>
        </a-card>

        <!-- 课堂已就绪 -->
        <div v-else-if="classroomUrl" class="classroom-iframe-wrap">
          <div class="classroom-ready-bar">
            <span style="color: #52c41a;">●</span> AI 互动课堂已就绪 — {{ node.knowledge_node_name }}
          </div>
          <iframe
            :src="classroomUrl"
            class="classroom-iframe"
            title="AI 互动课堂"
            allow="microphone; camera; autoplay"
            allowfullscreen
          />
        </div>
      </div>

      <!-- 评价区（主干节点 + 副本节点） -->
      <a-card v-if="node && !showCodePractice && !showQuiz && !quizSubmitted" class="eval-card">
        <a-alert
          v-if="assessmentUnavailable"
          type="warning"
          show-icon
          message="评估题尚未就绪"
          description="系统需要基于题目和学习表现进行评估，请等待练习题资源生成完成后再提交。"
          style="margin-bottom: 16px; text-align: left;"
        />
        <a-button type="primary" size="large" block :disabled="resourcesLoading" @click="startEvalFlow">
          {{ resourcesLoading ? "评估资源生成中..." : "提交学习评估" }}
        </a-button>
      </a-card>

      <!-- 代码练习区 -->
      <CodePracticeCard
        v-if="node && showCodePractice"
        @submit="handleCodeSubmit"
        @skip="handleCodeSkip"
      />

      <!-- 答题区（主干节点 + 副本节点） -->
      <a-card v-if="node && showQuiz && !quizSubmitted" class="eval-card" title="学习评估 - 请作答">
        <div class="quiz-eval-area">
          <div v-for="(q, qi) in quizQuestions" :key="qi" class="quiz-question-item">
            <p class="quiz-q-title">{{ qi + 1 }}. {{ q.question }}</p>
            <div v-if="q.options && q.options.length > 0" class="quiz-options">
              <a-radio-group v-model:value="quizAnswers[qi]" style="display:flex;flex-direction:column;gap:8px;">
                <a-radio v-for="(opt, oi) in q.options" :key="oi" :value="opt">
                  {{ opt }}
                </a-radio>
              </a-radio-group>
            </div>
            <a-input
              v-else
              v-model:value="quizAnswers[qi]"
              placeholder="请输入你的答案"
              style="max-width: 400px;"
            />
          </div>
          <a-space style="margin-top: 16px;">
            <a-button
              type="primary"
              size="large"
              :loading="submittingQuiz"
              @click="submitQuizEval"
            >
              提交答案
            </a-button>
          </a-space>
        </div>
      </a-card>

      <!-- 评估结果区 -->
      <a-card v-if="quizSubmitted && evalResult" class="eval-card">
        <div class="eval-result-area">
          <a-result
            :status="evalResult.passed ? 'success' : 'warning'"
            :title="evalResult.passed ? `评估通过 — 得分 ${evalResult.score} 分` : `需要补强 — 得分 ${evalResult.score} 分`"
            :sub-title="evalResult.understanding_summary"
          />

          <!-- 维度分数 -->
          <div class="dimension-scores" v-if="evalResult.dimension_scores">
            <h4>各维度评分</h4>
            <div class="dim-row" v-for="(val, key) in evalResult.dimension_scores" :key="key">
              <span class="dim-label">{{ { concept_understanding: '概念理解', detail_recall: '细节记忆', application: '应用能力', overall_mastery: '整体掌握', concept_completeness: '体系完整性', practical_ability: '实践能力' }[key] || key }}</span>
              <a-progress :percent="val" :size="'small'" :stroke-color="val >= 70 ? '#52c41a' : val >= 50 ? '#faad14' : '#ff4d4f'" style="flex:1;margin:0 12px;" />
              <span class="dim-val">{{ val }}分</span>
            </div>
          </div>

          <!-- 薄弱点 -->
          <div v-if="evalResult.weak_points && evalResult.weak_points.length > 0" style="margin-top: 16px;">
            <h4>薄弱环节</h4>
            <a-tag v-for="(wp, wpi) in evalResult.weak_points" :key="wpi" color="orange" style="margin: 4px;">
              {{ wp }}
            </a-tag>
          </div>

          <!-- 建议 -->
          <div v-if="evalResult.recommendation" style="margin-top: 12px;">
            <h4>学习建议</h4>
            <p style="color: #666; font-size: 14px;">{{ evalResult.recommendation }}</p>
          </div>

          <!-- 补强内容 -->
          <div v-if="evalResult.reinforcement_content" class="reinforcement-content" style="margin-top: 16px;">
            <h4>补强学习材料</h4>
            <div v-html="renderMarkdown(evalResult.reinforcement_content)" style="padding:12px;background:#fafafa;border-radius:8px;"></div>
          </div>

          <!-- 操作按钮 -->
          <div style="margin-top: 24px; text-align: center;">
            <a-button
              v-if="evalResult.passed"
              type="primary"
              size="large"
              @click="goBack"
            >
              返回学习路径，继续下一节点
            </a-button>
            <a-button
              v-else-if="isBranch"
              type="primary"
              size="large"
              @click="continueStudy"
            >
              继续学习巩固内容
            </a-button>
            <a-button
              v-else
              type="primary"
              size="large"
              @click="goBack"
            >
              返回路径页，查看补强分支
            </a-button>
          </div>
        </div>
      </a-card>

    </a-spin>

    <!-- AI 学习助手 -->
    <TutorChatWidget
      :node-id="nodeId"
      :node-name="node?.knowledge_node_name || ''"
      :course-id="courseId"
    />
  </div>
</template>

<style scoped>
.study-root {
  max-width: 900px;
  margin: 0 auto;
}

.study-topbar {
  margin-bottom: 16px;
}

.info-card {
  margin-bottom: 16px;
  border-radius: 10px;
  border-left: 4px solid #1890ff;
}

.info-header {
  display: flex;
  align-items: flex-start;
  gap: 16px;
  margin-bottom: 8px;
}

.info-title h2 {
  margin: 0 0 4px 0;
  font-size: 20px;
}

.info-desc {
  color: #555;
  font-size: 14px;
  line-height: 1.6;
  margin: 8px 0;
}

.info-meta {
  color: #999;
  font-size: 13px;
  display: flex;
  align-items: center;
  gap: 6px;
}

.section-title {
  font-size: 16px;
  font-weight: 600;
  margin-bottom: 12px;
}

.branch-content-card {
  margin-bottom: 16px;
  border-radius: 10px;
  border-left: 4px solid #fa8c16;
  background: #fffbe6;
}

.branch-content-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
  font-size: 15px;
}

.branch-content-body {
  font-size: 14px;
  line-height: 1.8;
  max-height: 400px;
  overflow-y: auto;
  padding: 12px;
  background: #fff;
  border-radius: 8px;
}

.branch-content-body :deep(h1) { font-size: 18px; margin: 12px 0 6px; }
.branch-content-body :deep(h2) { font-size: 16px; margin: 10px 0 4px; }
.branch-content-body :deep(h3) { font-size: 14px; margin: 8px 0 4px; }
.branch-content-body :deep(p) { margin: 4px 0; }
.branch-content-body :deep(ul), .branch-content-body :deep(ol) { padding-left: 20px; margin: 4px 0; }
.branch-content-body :deep(li) { margin: 2px 0; }
.branch-content-body :deep(code) {
  background: #f5f5f5; padding: 2px 6px; border-radius: 4px;
  font-family: 'Consolas', 'Monaco', monospace; font-size: 13px;
}
.branch-content-body :deep(pre) {
  background: #1e1e1e; color: #d4d4d4; padding: 10px 14px; border-radius: 8px;
  overflow-x: auto; font-size: 13px; line-height: 1.5; margin: 6px 0;
}
.branch-content-body :deep(blockquote) {
  border-left: 4px solid #fa8c16; padding-left: 12px; margin: 6px 0;
  color: #666; background: #fff7e6; padding: 6px 10px; border-radius: 0 6px 6px 0;
}

.resource-section {
  margin-bottom: 0;
}

.resource-panel {
  border-radius: 10px;
}

.resource-body {
  min-height: 200px;
  max-height: 500px;
  overflow-y: auto;
}

.resource-empty {
  min-height: 150px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.resource-content {
  font-size: 14px;
  line-height: 1.8;
}

.resource-content :deep(h1) { font-size: 20px; margin: 16px 0 8px; border-bottom: 1px solid #eee; padding-bottom: 4px; }
.resource-content :deep(h2) { font-size: 17px; margin: 14px 0 6px; }
.resource-content :deep(h3) { font-size: 15px; margin: 12px 0 4px; }
.resource-content :deep(p) { margin: 6px 0; }
.resource-content :deep(ul), .resource-content :deep(ol) { padding-left: 20px; margin: 6px 0; }
.resource-content :deep(li) { margin: 2px 0; }
.resource-content :deep(code) {
  background: #f5f5f5; padding: 2px 6px; border-radius: 4px;
  font-family: 'Consolas', 'Monaco', monospace; font-size: 13px;
}
.resource-content :deep(pre) {
  background: #1e1e1e; color: #d4d4d4; padding: 12px 16px; border-radius: 8px;
  overflow-x: auto; font-size: 13px; line-height: 1.6; margin: 8px 0;
}
.resource-content :deep(blockquote) {
  border-left: 4px solid #1890ff; padding-left: 12px; margin: 8px 0;
  color: #666; background: #f0f7ff; padding: 8px 12px; border-radius: 0 6px 6px 0;
}
.resource-content :deep(table) { border-collapse: collapse; width: 100%; margin: 8px 0; }
.resource-content :deep(th), .resource-content :deep(td) { border: 1px solid #ddd; padding: 6px 10px; text-align: left; }
.resource-content :deep(th) { background: #fafafa; font-weight: 600; }
.resource-content :deep(strong) { font-weight: 600; color: #333; }

/* AI 互动课堂 */
.classroom-section {
  margin-bottom: 24px;
}
.classroom-status-card {
  border-radius: 10px;
  text-align: center;
  border: 1px solid #e8e8e8;
}
.classroom-generating {
  padding: 32px 16px;
  display: flex;
  flex-direction: column;
  align-items: center;
}
.generating-topic {
  font-size: 15px;
  color: #333;
  margin: 0 0 8px 0;
}
.generating-status {
  font-size: 13px;
  color: #999;
  margin: 0;
}
.generating-note {
  font-size: 12px;
  color: #bbb;
  margin: 12px 0 0 0;
}
.classroom-error {
  padding: 32px 16px;
  display: flex;
  flex-direction: column;
  align-items: center;
}
.classroom-error p {
  font-size: 14px;
  color: #666;
  margin: 0;
}
.classroom-iframe-wrap {
  border: 1px solid #e8e8e8;
  border-radius: 10px;
  overflow: hidden;
  background: #fafafa;
}
.classroom-ready-bar {
  padding: 8px 16px;
  font-size: 13px;
  background: #f6ffed;
  border-bottom: 1px solid #b7eb8f;
}
.classroom-iframe {
  width: 100%;
  height: 700px;
  border: none;
  display: block;
}

.eval-card {
  text-align: center;
  border-radius: 10px;
}

.eval-area {
  padding: 8px 0;
}

.eval-question {
  font-size: 15px;
  color: #333;
  margin-bottom: 16px;
}

.branch-area {
  padding: 0;
}

.quiz-eval-area {
  padding: 8px 0;
}

.quiz-question-item {
  margin-bottom: 20px;
  padding-bottom: 16px;
  border-bottom: 1px solid #f0f0f0;
}

.quiz-q-title {
  font-size: 14px;
  font-weight: 500;
  margin-bottom: 8px;
}

.quiz-options {
  padding-left: 8px;
}

.eval-result-area {
  padding: 0;
}

.dimension-scores {
  margin-top: 16px;
}

.dimension-scores h4 {
  font-size: 14px;
  margin-bottom: 12px;
}

.dim-row {
  display: flex;
  align-items: center;
  margin-bottom: 8px;
}

.dim-label {
  width: 90px;
  font-size: 13px;
  color: #555;
  flex-shrink: 0;
}

.dim-val {
  width: 40px;
  font-size: 13px;
  color: #333;
  font-weight: 500;
  text-align: right;
  flex-shrink: 0;
}

.reinforcement-content :deep(h1),
.reinforcement-content :deep(h2),
.reinforcement-content :deep(h3) {
  font-size: 15px;
  margin: 8px 0 4px;
}

.reinforcement-content :deep(p) {
  margin: 4px 0;
  font-size: 14px;
  line-height: 1.7;
}
</style>
