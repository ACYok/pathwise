<script setup lang="ts">
import { ref, computed, onMounted } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  ReadOutlined,
  LockOutlined,
  CheckCircleOutlined,
  PlayCircleOutlined,
  ReloadOutlined,
  TrophyOutlined,
  CaretRightOutlined,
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

// 课程评估
const courseAssessment = ref<CourseAssessmentResult | null>(null);
const assessing = ref(false);

const categoryColors: Record<string, string> = {
  concept: "blue", technique: "cyan", algorithm: "purple", theory: "orange", tool: "green",
};
const categoryLabels: Record<string, string> = {
  concept: "概念", technique: "技术", algorithm: "算法", theory: "理论", tool: "工具",
};
const statusLabels: Record<string, string> = {
  locked: "未解锁", active: "学习中", evaluating: "评估中", branching: "补强中", passed: "已通过", completed: "已完成",
};
const statusColors: Record<string, string> = {
  locked: "default", active: "processing", evaluating: "warning", branching: "warning", passed: "success", completed: "success",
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
const isAllCompleted = computed(() => {
  return path.value?.status === "completed" || (totalCount.value > 0 && completedCount.value === totalCount.value);
});

function goToStudy(node: PathNode) {
  router.push(`/learning/${courseId.value}/node/${node.id}`);
}

function goToBranchStudy(node: PathNode) {
  router.push(`/learning/${courseId.value}/node/${node.id}?branch=1`);
}

function getNodeIcon(node: PathNode) {
  if (node.status === "passed") return CheckCircleOutlined;
  if (node.status === "completed") return TrophyOutlined;
  if (node.status === "locked") return LockOutlined;
  if (node.status === "active") return PlayCircleOutlined;
  if (node.status === "branching") return ReloadOutlined;
  return ReadOutlined;
}

function getNodeColor(node: PathNode) {
  if (node.status === "passed" || node.status === "completed") return "#52c41a";
  if (node.status === "active") return "#1890ff";
  if (node.status === "branching") return "#fa8c16";
  return "#d9d9d9";
}

function getNodeCardClass(node: PathNode) {
  return {
    "node-card": true,
    "node-active": node.status === "active",
    "node-branching": node.status === "branching",
    "node-passed": node.status === "passed" || node.status === "completed",
  };
}

async function fetchCurrentPath() {
  loading.value = true;
  try {
    const { data: pathData } = await getCurrentPath(courseId.value);
    if (pathData.code === 0) path.value = pathData.data;
    const { data: progressData } = await getCourseProgress(courseId.value);
    if (progressData.code === 0) progress.value = progressData.data;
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
      message.error(data.message || "路径规划失败，请确认已完成画像采集和知识图谱构建");
    }
  } catch { message.error("请求失败，请稍后重试"); } finally { loading.value = false; }
}

async function loadCourseAssessment() {
  try {
    const { data } = await getCourseAssessment(courseId.value);
    if (data.code === 0 && data.data) {
      courseAssessment.value = data.data;
    }
  } catch { /* ignore */ }
}

async function handleAssessCourse() {
  assessing.value = true;
  try {
    const { data } = await assessCourse(courseId.value);
    if (data.code === 0 && data.data) {
      courseAssessment.value = data.data;
      message.success("课程评估完成，画像已更新！");
    } else {
      message.error(data.message || "评估失败");
    }
  } catch { message.error("评估请求失败"); } finally { assessing.value = false; }
}

onMounted(() => {
  fetchCurrentPath();
  loadCourseAssessment();
});
</script>

<template>
  <div class="learning-root">
    <!-- 工具栏 -->
    <a-card class="toolbar-card" size="small">
      <div class="toolbar">
        <div class="toolbar-left">
          <span class="course-title">课程学习 — 机器学习</span>
          <a-tag v-if="path" color="blue">{{ path.nodes.length }} 个节点</a-tag>
          <a-tag v-if="path && path.status === 'completed'" color="success">全部完成</a-tag>
        </div>
        <div class="toolbar-right">
          <a-button v-if="!path" type="primary" :loading="loading" @click="handlePlanPath">
            生成学习路径
          </a-button>
          <a-button v-else @click="fetchCurrentPath" :loading="loading">
            <ReloadOutlined /> 刷新
          </a-button>
        </div>
      </div>
    </a-card>

    <!-- 进度条 -->
    <a-card v-if="path" class="progress-card" size="small">
      <a-progress
        :percent="progressPercent"
        :format="() => `${completedCount} / ${totalCount}`"
        :status="isAllCompleted ? 'success' : 'active'"
      />
    </a-card>

    <a-spin :spinning="loading" tip="加载中...">
      <!-- 空状态 -->
      <a-card v-if="!path && !loading" class="empty-card">
        <a-empty description="尚未生成学习路径">
          <a-button type="primary" @click="handlePlanPath">生成学习路径</a-button>
        </a-empty>
        <div class="empty-hint">
          <p>生成学习路径需要：</p>
          <ul>
            <li>已完成 <strong>学习画像采集</strong></li>
            <li>已上传教材并 <strong>构建知识图谱</strong></li>
          </ul>
        </div>
      </a-card>

      <!-- 路径摘要 -->
      <a-alert v-if="path && path.summary" type="info" :message="path.summary" show-icon class="summary-alert" />

      <!-- 节点时间轴 -->
      <div v-if="path" class="timeline-container">
        <template v-for="(node, idx) in path.nodes" :key="node.id">
          <div class="timeline-item">
            <div class="timeline-line">
              <div class="line-dot" :style="{ backgroundColor: getNodeColor(node) }">
                <component :is="getNodeIcon(node)" />
              </div>
              <div
                v-if="idx < path.nodes.length - 1"
                class="line-bar"
                :style="{ backgroundColor: path.nodes[idx + 1].status !== 'locked' ? '#1890ff' : '#d9d9d9' }"
              />
            </div>

            <div class="node-content">
              <a-card class="node-card" :class="getNodeCardClass(node)" size="small">
                <div class="node-header">
                  <span class="node-order">#{{ node.order_index + 1 }}</span>
                  <span class="node-name">{{ node.knowledge_node_name }}</span>
                  <a-tag v-if="node.category" :color="categoryColors[node.category] || 'default'" size="small">
                    {{ categoryLabels[node.category] || node.category }}
                  </a-tag>
                  <a-tag :color="statusColors[node.status] || 'default'" size="small">
                    {{ statusLabels[node.status] || node.status }}
                  </a-tag>
                </div>
                <div class="node-body">
                  <p v-if="node.description" class="node-desc">{{ node.description }}</p>
                  <div class="node-meta">
                    <span>建议：{{ node.suggested_duration_minutes }} 分钟</span>
                  </div>
                </div>

                <div v-if="node.status === 'active'" class="node-actions">
                  <a-button type="primary" size="small" @click="goToStudy(node)">
                    <CaretRightOutlined /> 开始学习
                  </a-button>
                </div>

                <div v-if="node.status === 'passed' || node.status === 'completed'" class="node-passed-info">
                  完成于 {{ node.completed_at ? new Date(node.completed_at).toLocaleString() : '—' }}
                </div>
              </a-card>

              <div v-if="node.status === 'branching'" class="branch-card">
                <div class="branch-header">
                  <ReloadOutlined style="color: #fa8c16;" />
                  <span>巩固练习 — {{ node.knowledge_node_name }}</span>
                </div>
                <div class="branch-body">
                  <p>本知识点需要巩固加强，点击下方进入巩固学习。</p>
                </div>
                <div class="branch-actions">
                  <a-button type="primary" size="small" @click="goToBranchStudy(node)">
                    <CaretRightOutlined /> 开始巩固
                  </a-button>
                </div>
              </div>
            </div>
          </div>
        </template>
      </div>

      <!-- 课程评估区 -->
      <div v-if="path && isAllCompleted" class="assessment-section">
        <a-divider />

        <!-- 已有评估 -->
        <a-card v-if="courseAssessment" class="assessment-card" title="课程综合评估">
          <a-result
            :status="courseAssessment.overall_score >= 80 ? 'success' : courseAssessment.overall_score >= 60 ? 'info' : 'warning'"
            :title="`综合得分：${courseAssessment.overall_score} 分`"
          />

          <div class="assessment-dimensions" v-if="courseAssessment.dimension_scores">
            <h4>各维度评分</h4>
            <div class="assess-dim-row" v-for="(val, key) in courseAssessment.dimension_scores" :key="key">
              <span class="assess-dim-label">{{ { overall_mastery: '整体掌握', concept_completeness: '体系完整性', practical_ability: '实践能力' }[key] || key }}</span>
              <a-progress :percent="val" :size="'small'" :stroke-color="val >= 70 ? '#52c41a' : val >= 50 ? '#faad14' : '#ff4d4f'" style="flex:1;margin:0 12px;" />
              <span style="font-weight:500;font-size:13px;">{{ val }}分</span>
            </div>
          </div>

          <div v-if="courseAssessment.strength_areas && courseAssessment.strength_areas.length > 0" style="margin-top:12px;">
            <h4>强项</h4>
            <a-tag v-for="(sa, sai) in courseAssessment.strength_areas" :key="sai" color="green" style="margin: 4px;">{{ sa }}</a-tag>
          </div>

          <div v-if="courseAssessment.weakness_areas && courseAssessment.weakness_areas.length > 0" style="margin-top:12px;">
            <h4>需加强领域</h4>
            <a-tag v-for="(wa, wai) in courseAssessment.weakness_areas" :key="wai" color="orange" style="margin: 4px;">{{ wa }}</a-tag>
          </div>

          <div v-if="courseAssessment.recommendation" style="margin-top:12px;">
            <h4>后续建议</h4>
            <p style="color:#666;font-size:14px;">{{ courseAssessment.recommendation }}</p>
          </div>

          <a-alert
            type="success"
            message="学习画像已根据评估结果自动更新"
            show-icon
            style="margin-top: 12px;"
          />
        </a-card>

        <!-- 未评估 -->
        <a-card v-else class="assessment-card">
          <div style="text-align: center; padding: 24px;">
            <TrophyOutlined style="font-size: 48px; color: #faad14; margin-bottom: 16px;" />
            <h3>恭喜完成所有学习节点！</h3>
            <p style="color: #666;">点击下方按钮生成课程综合评估，AI 将分析你的学习效果并更新学习画像。</p>
            <a-button type="primary" size="large" :loading="assessing" @click="handleAssessCourse">
              完成课程评估
            </a-button>
          </div>
        </a-card>
      </div>
    </a-spin>
  </div>
</template>

<style scoped>
.learning-root { max-width: 850px; margin: 0 auto; }
.toolbar-card { margin-bottom: 12px; border-radius: 8px; }
.toolbar { display: flex; justify-content: space-between; align-items: center; }
.toolbar-left { display: flex; align-items: center; gap: 12px; }
.course-title { font-size: 16px; font-weight: 600; }
.progress-card { margin-bottom: 12px; border-radius: 8px; }
.empty-card { border-radius: 8px; text-align: center; }
.empty-hint { margin-top: 16px; text-align: left; color: #888; font-size: 13px; }
.empty-hint ul { padding-left: 20px; }
.empty-hint li { margin: 4px 0; }
.summary-alert { margin-bottom: 16px; border-radius: 8px; }

.timeline-container { display: flex; flex-direction: column; }
.timeline-item { display: flex; gap: 16px; }
.timeline-line { display: flex; flex-direction: column; align-items: center; width: 40px; flex-shrink: 0; }
.line-dot {
  width: 32px; height: 32px; border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  color: #fff; font-size: 14px; z-index: 1; flex-shrink: 0;
}
.line-bar { width: 2px; flex: 1; min-height: 24px; }

.node-content { flex: 1; margin-bottom: 8px; }
.node-card {
  border-radius: 8px;
  transition: border-color 0.3s, box-shadow 0.3s;
  cursor: default;
}
.node-card.node-active {
  border-color: #1890ff;
  box-shadow: 0 0 0 2px rgba(24, 144, 255, 0.2);
}
.node-card.node-branching {
  border-color: #fa8c16;
  box-shadow: 0 0 0 2px rgba(250, 140, 22, 0.15);
}
.node-card.node-passed {
  border-color: #e8e8e8;
  opacity: 0.85;
}

.node-header { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 4px; }
.node-order { font-weight: 600; color: #888; font-size: 13px; }
.node-name { font-weight: 600; font-size: 15px; }
.node-body { margin-bottom: 4px; }
.node-desc { color: #555; font-size: 13px; margin: 0 0 4px 0; }
.node-meta { color: #999; font-size: 12px; }
.node-actions { margin-top: 8px; }
.node-passed-info { color: #52c41a; font-size: 12px; }

/* 分支子卡片 */
.branch-card {
  margin-top: 8px; margin-left: 20px; padding: 12px 16px;
  background: #fff7e6; border: 1px solid #ffd591; border-radius: 8px;
}
.branch-header { display: flex; align-items: center; gap: 8px; font-weight: 600; font-size: 14px; color: #d46b08; margin-bottom: 6px; }
.branch-body p { font-size: 13px; color: #666; margin: 0; }
.branch-actions { margin-top: 8px; }

/* 课程评估 */
.assessment-section {
  margin-top: 8px;
}

.assessment-card {
  border-radius: 10px;
  border: 1px solid #e8e8e8;
}

.assessment-dimensions {
  margin-top: 12px;
}

.assessment-dimensions h4,
.assessment-card h4 {
  font-size: 14px;
  margin-bottom: 10px;
}

.assess-dim-row {
  display: flex;
  align-items: center;
  margin-bottom: 8px;
}

.assess-dim-label {
  width: 80px;
  font-size: 13px;
  color: #555;
  flex-shrink: 0;
}
</style>
