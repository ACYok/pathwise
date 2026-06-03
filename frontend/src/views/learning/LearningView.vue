<script setup lang="ts">
import { ref, computed, onMounted } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  LockOutlined,
  CheckCircleFilled,
  PlayCircleFilled,
  ReloadOutlined,
  TrophyFilled,
  RightOutlined,
  ArrowRightOutlined,
} from "@ant-design/icons-vue";
import { message } from "ant-design-vue";
import {
  planPath,
  getCurrentPath,
  getCourseProgress,
  type LearningPath,
  type PathNode,
  type CourseProgress,
} from "@/api/path";
import {
  assessCourse,
  getCourseAssessment,
  type CourseAssessmentResult,
} from "@/api/assessment";

const route = useRoute();
const router = useRouter();
const courseId = computed(() => Number(route.params.courseId) || 1);

const path = ref<LearningPath | null>(null);
const progress = ref<CourseProgress | null>(null);
const loading = ref(false);
const courseAssessment = ref<CourseAssessmentResult | null>(null);
const assessing = ref(false);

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
const progressPercent = computed(() => {
  if (totalCount.value === 0) return 0;
  return Math.round((completedCount.value / totalCount.value) * 100);
});
const isAllCompleted = computed(() =>
  path.value?.status === "completed" || (totalCount.value > 0 && completedCount.value === totalCount.value)
);

function goToStudy(node: PathNode) {
  router.push(`/learning/${courseId.value}/node/${node.id}`);
}
function goToBranch(node: PathNode) {
  router.push(`/learning/${courseId.value}/node/${node.id}?branch=1`);
}

function getNodeCardClass(node: PathNode) {
  return {
    "node-card": true,
    "node-passed": node.status === "passed" || node.status === "completed",
    "node-active": node.status === "active",
    "node-branching": node.status === "branching",
    "node-locked": node.status === "locked",
  };
}

async function fetchData() {
  loading.value = true;
  try {
    const [pathRes, progressRes] = await Promise.all([
      getCurrentPath(courseId.value).catch(() => null),
      getCourseProgress(courseId.value).catch(() => null),
    ]);
    if (pathRes?.data?.code === 0) path.value = pathRes.data.data;
    if (progressRes?.data?.code === 0) progress.value = progressRes.data.data;
  } catch { /* ignore */ } finally { loading.value = false; }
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
  } catch { message.error("请求失败"); } finally { loading.value = false; }
}

async function loadAssessment() {
  try {
    const { data } = await getCourseAssessment(courseId.value);
    if (data.code === 0 && data.data) courseAssessment.value = data.data;
  } catch { /* ignore */ }
}

async function handleAssessCourse() {
  assessing.value = true;
  try {
    const { data } = await assessCourse(courseId.value);
    if (data.code === 0 && data.data) {
      courseAssessment.value = data.data;
      message.success("课程评估完成！");
    }
  } catch { message.error("评估失败"); } finally { assessing.value = false; }
}

onMounted(() => { fetchData(); loadAssessment(); });
</script>

<template>
  <div class="learning-root">
    <a-spin :spinning="loading">
      <!-- ═══════ 顶部：标题 + 进度 ═══════ -->
      <div class="top-bar">
        <div class="top-title">
          <h2>机器学习</h2>
          <a-tag v-if="path" color="blue">{{ path.nodes.length }} 个节点</a-tag>
          <a-tag v-if="path?.status === 'completed'" color="success">已完成</a-tag>
        </div>
        <div class="top-actions">
          <a-button v-if="!path" type="primary" :loading="loading" @click="handlePlanPath">
            生成学习路径
          </a-button>
          <a-button v-else @click="fetchData" :loading="loading">
            <ReloadOutlined /> 刷新
          </a-button>
        </div>
      </div>

      <!-- 进度条 -->
      <div v-if="path" class="progress-bar">
        <a-progress
          :percent="progressPercent"
          :stroke-color="{ from: '#4f6ef6', to: '#22c55e' }"
          :format="() => `${completedCount}/${totalCount}`"
          :status="isAllCompleted ? 'success' : 'active'"
        />
      </div>

      <!-- 空状态 -->
      <div v-if="!path && !loading" class="empty-state">
        <PlayCircleFilled style="font-size: 56px; color: #d9d9d9; margin-bottom: 16px;" />
        <h3>尚未生成学习路径</h3>
        <p>需要先完成画像采集和知识图谱构建</p>
        <a-button type="primary" size="large" @click="handlePlanPath">
          生成学习路径
        </a-button>
      </div>

      <!-- ═══════ 课程地图：横向滚动 ═══════ -->
      <div v-if="path" class="map-container">
        <div class="map-scroll">
          <template v-for="(node, idx) in path.nodes" :key="node.id">
            <!-- 节点卡片 -->
            <div class="map-node">
              <div class="node-card" :class="getNodeCardClass(node)" @click="node.status === 'active' ? goToStudy(node) : node.status === 'branching' ? goToBranch(node) : undefined">
                <!-- 序号圆 -->
                <div class="node-index">
                  <CheckCircleFilled v-if="node.status === 'passed' || node.status === 'completed'" style="color: #22c55e; font-size: 20px;" />
                  <LockOutlined v-else-if="node.status === 'locked'" style="color: #d9d9d9; font-size: 14px;" />
                  <span v-else>{{ idx + 1 }}</span>
                </div>
                <!-- 节点信息 -->
                <div class="node-info">
                  <span class="node-name">{{ node.knowledge_node_name }}</span>
                  <div class="node-meta">
                    <span v-if="node.category" class="node-category" :style="{ color: categoryColors[node.category] }">
                      {{ categoryLabels[node.category] || node.category }}
                    </span>
                    <span class="node-duration">{{ node.suggested_duration_minutes }}分钟</span>
                  </div>
                </div>
                <!-- 状态标签 -->
                <div class="node-status-tag">
                  <a-tag v-if="node.status === 'active'" color="blue" size="small">学习中</a-tag>
                  <a-tag v-else-if="node.status === 'branching'" color="warning" size="small">补强</a-tag>
                  <a-tag v-else-if="node.status === 'passed'" color="success" size="small">已通过</a-tag>
                </div>
              </div>

              <!-- 补强分支子卡片 -->
              <div v-if="node.status === 'branching'" class="branch-subcard" @click="goToBranch(node)">
                <ReloadOutlined style="color: #f59e0b; font-size: 12px;" />
                <span>巩固练习</span>
                <RightOutlined style="font-size: 10px; color: #ccc;" />
              </div>
            </div>

            <!-- 连接箭头 -->
            <div v-if="idx < path.nodes.length - 1" class="node-arrow" :class="{ active: path.nodes[idx + 1].status !== 'locked' }">
              <ArrowRightOutlined />
            </div>
          </template>
        </div>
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
              <a-progress :percent="val" :size="'small'" :stroke-color="val >= 70 ? '#22c55e' : '#f59e0b'" style="flex:1;margin:0 12px;" />
              <span>{{ val }}分</span>
            </div>
          </div>
        </div>
        <div v-else class="assess-trigger">
          <TrophyFilled style="font-size: 48px; color: #f59e0b; margin-bottom: 16px;" />
          <h3>恭喜完成所有学习节点！</h3>
          <p>生成课程综合评估，AI 将分析你的学习效果</p>
          <a-button type="primary" size="large" :loading="assessing" @click="handleAssessCourse">
            完成课程评估
          </a-button>
        </div>
      </div>
    </a-spin>
  </div>
</template>

<style scoped>
.learning-root {
  max-width: var(--space-content-max-width);
  margin: 0 auto;
}

/* ── 顶部 ── */
.top-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.top-title {
  display: flex;
  align-items: center;
  gap: 12px;
}

.top-title h2 {
  margin: 0;
  font-size: var(--text-2xl);
}

.progress-bar {
  margin-bottom: 24px;
}

.empty-state {
  text-align: center;
  padding: 80px 24px;
}

.empty-state h3 { margin: 0 0 8px 0; }
.empty-state p { color: var(--color-text-muted); margin: 0 0 24px 0; }

/* ═══════ 课程地图 ═══════ */
.map-container {
  overflow-x: auto;
  padding: 16px 0 24px;
}

.map-container::-webkit-scrollbar-track {
  background: transparent;
}

.map-scroll {
  display: flex;
  align-items: flex-start;
  gap: 0;
  min-width: max-content;
  padding: 8px 0;
}

.map-node {
  display: flex;
  flex-direction: column;
  align-items: center;
}

/* 节点卡片 */
.node-card {
  display: flex;
  align-items: center;
  gap: 14px;
  width: 200px;
  padding: 16px;
  background: var(--color-bg-card);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-sm);
  border: 2px solid var(--color-border-light);
  transition: all var(--transition-fast);
  cursor: default;
}

.node-card.node-active {
  border-color: var(--color-primary-400);
  box-shadow: var(--shadow-md), 0 0 0 4px rgba(79, 110, 246, 0.08);
  cursor: pointer;
}

.node-card.node-active:hover {
  box-shadow: var(--shadow-lg), 0 0 0 6px rgba(79, 110, 246, 0.1);
  transform: translateY(-2px);
}

.node-card.node-branching {
  border-color: #f59e0b;
  box-shadow: 0 0 0 3px rgba(245, 158, 11, 0.1);
  cursor: pointer;
}

.node-card.node-branching:hover {
  box-shadow: var(--shadow-lg), 0 0 0 5px rgba(245, 158, 11, 0.12);
  transform: translateY(-2px);
}

.node-card.node-passed {
  border-color: var(--color-border-light);
  opacity: 0.75;
}

.node-card.node-locked {
  opacity: 0.5;
}

.node-index {
  width: 36px;
  height: 36px;
  border-radius: var(--radius-full);
  background: var(--color-bg-page);
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: var(--text-sm);
  color: var(--color-text-muted);
  flex-shrink: 0;
}

.node-card.node-active .node-index {
  background: var(--color-primary-500);
  color: #fff;
}

.node-info {
  flex: 1;
  min-width: 0;
}

.node-name {
  display: block;
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--color-text-primary);
  margin-bottom: 4px;
}

.node-meta {
  display: flex;
  gap: 8px;
  font-size: var(--text-xs);
}

.node-category {
  font-weight: 500;
}

.node-duration {
  color: var(--color-text-muted);
}

.node-status-tag {
  flex-shrink: 0;
}

/* 补强分支 */
.branch-subcard {
  margin-top: 6px;
  padding: 6px 12px;
  background: #fffbeb;
  border: 1px solid #fde68a;
  border-radius: var(--radius-sm);
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-xs);
  color: #92400e;
  cursor: pointer;
  transition: all var(--transition-fast);
}

.branch-subcard:hover {
  background: #fef3c7;
}

/* 连接箭头 */
.node-arrow {
  display: flex;
  align-items: center;
  padding: 0 8px;
  color: var(--color-border);
  font-size: 20px;
  flex-shrink: 0;
}

.node-arrow.active {
  color: var(--color-primary-300);
}

/* ═══════ 评估 ═══════ */
.assessment-section {
  margin-top: 8px;
}

.assessment-card {
  background: var(--color-bg-card);
  border-radius: var(--radius-lg);
  padding: var(--space-card-padding);
  box-shadow: var(--shadow-xs);
}

.dimension-scores h4 {
  margin-bottom: 12px;
}

.dim-row {
  display: flex;
  align-items: center;
  margin-bottom: 8px;
}

.dim-label {
  width: 100px;
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  flex-shrink: 0;
}

.assess-trigger {
  text-align: center;
  padding: 40px 24px;
  background: var(--color-bg-card);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-xs);
}

.assess-trigger h3 { margin: 0 0 8px 0; }
.assess-trigger p { color: var(--color-text-muted); margin: 0 0 20px 0; }
</style>
