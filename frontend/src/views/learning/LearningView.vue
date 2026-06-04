<script setup lang="ts">
import { ref, computed, onMounted } from "vue";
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
} from "@ant-design/icons-vue";
import { message, Modal } from "ant-design-vue";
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

const route = useRoute();
const router = useRouter();
const courseId = computed(() => Number(route.params.courseId) || 1);

const path = ref<LearningPath | null>(null);
const progress = ref<CourseProgress | null>(null);
const loading = ref(false);
const courseAssessment = ref<CourseAssessmentResult | null>(null);
const assessing = ref(false);
const adjustmentDrawerVisible = ref(false);
const adjustmentHistory = ref<PathAdjustmentLog[]>([]);
const adjusting = ref(false);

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
  } catch { message.error("调整失败"); } finally { adjusting.value = false; }
}

async function loadAdjustmentHistory() {
  if (!path.value) return;
  try {
    const { data } = await getAdjustmentHistory(path.value.id);
    if (data.code === 0 && data.data) {
      adjustmentHistory.value = data.data;
    }
  } catch { /* ignore */ }
  adjustmentDrawerVisible.value = true;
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
      <!-- ═══════ 顶部标题栏 ═══════ -->
      <div class="page-header">
        <div class="header-left">
          <h2>机器学习</h2>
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
          :stroke-color="{ from: '#4f6ef6', to: '#22c55e' }"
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

      <!-- ═══════ 纵向时间轴 ═══════ -->
      <div v-if="path" class="timeline">
        <!-- 已确定节点 -->
        <template v-for="(node, idx) in path.nodes" :key="node.id">
          <div class="tl-row">
            <!-- 时间轴左侧：连接线 + 圆点 -->
            <div class="tl-left">
              <div :class="getTimelineDotClass(node)">
                <CheckCircleFilled v-if="node.status === 'passed' || node.status === 'completed'" style="font-size:18px;color:#22c55e;" />
                <LockOutlined v-else-if="node.status === 'locked'" style="font-size:12px;color:#c0c0c0;" />
                <span v-else style="font-size:12px;font-weight:700;color:#fff;">{{ idx + 1 }}</span>
              </div>
              <!-- 连接线 -->
              <div v-if="idx < path.nodes.length - 1" class="tl-line" :class="{
                'line-done': node.status === 'passed' || node.status === 'completed',
                'line-pending': node.status !== 'passed' && node.status !== 'completed'
              }"></div>
            </div>

            <!-- 时间轴右侧：节点卡片 -->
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
                  <!-- 节点信息 -->
                  <div class="card-main">
                    <div class="card-title-row">
                      <span class="card-num">{{ idx + 1 }}.</span>
                      <span class="card-name">{{ node.knowledge_node_name }}</span>
                      <!-- 调整来源标记 -->
                      <span v-if="node.node_source === 'adjusted'" class="card-source" title="动态调整插入">
                        <ReloadOutlined style="font-size:10px;" /> 动态插入
                      </span>
                      <!-- 深度标记 -->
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

                  <!-- 右侧：状态 + 操作 -->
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

                <!-- 补强分支提示 -->
                <div v-if="node.status === 'branching'" class="branch-strip" @click.stop="goToBranch(node)">
                  <ReloadOutlined style="font-size:12px;color:#f59e0b;" />
                  <span>进入巩固练习</span>
                  <ArrowRightOutlined style="font-size:10px;color:#ccc;margin-left:auto;" />
                </div>
              </div>
            </div>
          </div>
        </template>

      </div>

      <!-- ═══════ 候选节点：虚化卡片独立区域 ═══════ -->
      <div v-if="path && candidateCount > 0 && !isAllCompleted" class="candidate-area">
        <div class="candidate-area-header">
          <span class="candidate-area-icon">📋</span>
          <span class="candidate-area-title">后续待定节点</span>
          <a-tag color="processing">动态规划中</a-tag>
        </div>
        <p class="candidate-area-tip">
          以下节点尚未确定，完成当前节点评估后，系统将根据你的表现<strong>自动调整</strong>（可能增删、调序、调整深度）
        </p>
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

    <!-- ═══════ 调整历史抽屉 ═══════ -->
    <a-drawer v-model:visible="adjustmentDrawerVisible" title="路径调整历史" :width="420" placement="right">
      <div v-if="adjustmentHistory.length === 0" style="text-align:center;padding:40px;color:#9ca3af;">
        暂无调整记录
      </div>
      <a-timeline v-else>
        <a-timeline-item
          v-for="log in adjustmentHistory"
          :key="log.id"
          :color="log.trigger_event === 'node_passed' ? '#22c55e' : '#f59e0b'"
        >
          <template #dot>
            <CheckCircleFilled v-if="log.trigger_event === 'node_passed'" style="font-size:16px;color:#22c55e;" />
            <ReloadOutlined v-else style="font-size:16px;color:#f59e0b;" />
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
.learning-root {
  max-width: 820px;
  margin: 0 auto;
}

/* ═══════════════════════════════════════════
   顶部标题栏
   ═══════════════════════════════════════════ */
.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.header-left h2 {
  margin: 0;
  font-size: 22px;
  font-weight: 700;
  color: #1a1a2e;
}

.header-subtitle {
  font-size: 14px;
  color: #9ca3af;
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
  margin-bottom: 16px;
}

.progress-stats {
  display: flex;
  justify-content: space-between;
  margin-bottom: 6px;
}

.progress-label {
  font-size: 13px;
  color: #6b7280;
  font-weight: 500;
}

.progress-text {
  font-size: 13px;
  color: #4f6ef6;
  font-weight: 600;
}

/* ═══════════════════════════════════════════
   动态路径提示
   ═══════════════════════════════════════════ */
.dynamic-tip {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  margin-bottom: 24px;
  background: linear-gradient(135deg, #eff3ff, #f5f7ff);
  border: 1px solid #dce5ff;
  border-radius: 10px;
  font-size: 13px;
  color: #6b7280;
}

.dynamic-tip-icon {
  font-size: 18px;
  flex-shrink: 0;
}

.dynamic-tip-text strong {
  color: #4f6ef6;
  font-weight: 600;
}

/* ═══════════════════════════════════════════
   空状态
   ═══════════════════════════════════════════ */
.empty-state {
  text-align: center;
  padding: 80px 24px;
}

.empty-icon {
  font-size: 56px;
  color: #e5e7eb;
  margin-bottom: 16px;
}

.empty-state h3 { margin: 0 0 8px; font-size: 18px; color: #374151; }
.empty-state p { color: #9ca3af; margin: 0 0 24px; font-size: 14px; }

/* ═══════════════════════════════════════════
   时间轴
   ═══════════════════════════════════════════ */
.timeline {
  padding: 0;
}

.tl-row {
  display: flex;
  gap: 0;
}

/* 左侧：时间轴圆点 + 连接线 */
.tl-left {
  width: 40px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
}

.tl-dot {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  z-index: 1;
  transition: all 0.3s;
}

.tl-dot.tl-done {
  background: #f0fdf4;
  border: 2px solid #22c55e;
}

.tl-dot.tl-active {
  background: #4f6ef6;
  border: 2px solid #4f6ef6;
  box-shadow: 0 0 0 4px rgba(79, 110, 246, 0.15);
}

.tl-dot.tl-locked {
  background: #f9fafb;
  border: 2px solid #e5e7eb;
}

/* 连接线 */
.tl-line {
  width: 2px;
  flex: 1;
  min-height: 24px;
  margin: 4px 0;
}

.tl-line.line-done {
  background: #22c55e;
}

.tl-line.line-pending {
  background: #e5e7eb;
}

/* 右侧：节点卡片 */
.tl-right {
  flex: 1;
  min-width: 0;
  padding-bottom: 4px;
}

.tl-card {
  background: #fff;
  border-radius: 12px;
  box-shadow: 0 1px 3px rgba(0,0,0,0.05);
  border: 1.5px solid #e5e7eb;
  margin-left: 16px;
  transition: all 0.2s;
  overflow: hidden;
}

/* 卡片状态样式 */
.tl-card.card-done {
  border-color: #e5e7eb;
  opacity: 0.9;
}

.tl-card.card-done:hover {
  border-color: #4f6ef6;
  box-shadow: 0 2px 8px rgba(79,110,246,0.1);
  opacity: 1;
  cursor: pointer;
}

.tl-card.card-active {
  border-color: #4f6ef6;
  box-shadow: 0 2px 12px rgba(79,110,246,0.12);
  cursor: pointer;
}

.tl-card.card-active:hover {
  box-shadow: 0 4px 16px rgba(79,110,246,0.18);
  transform: translateY(-1px);
}

.tl-card.card-branching {
  border-color: #f59e0b;
  box-shadow: 0 2px 8px rgba(245,158,11,0.1);
  cursor: pointer;
}

.tl-card.card-branching:hover {
  box-shadow: 0 4px 16px rgba(245,158,11,0.15);
  transform: translateY(-1px);
}

.tl-card.card-locked {
  opacity: 0.55;
  cursor: default;
}

/* 卡片主体 */
.card-body {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 20px;
  gap: 16px;
}

.card-main {
  flex: 1;
  min-width: 0;
}

.card-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
  flex-wrap: wrap;
}

.card-num {
  font-size: 13px;
  font-weight: 600;
  color: #9ca3af;
  flex-shrink: 0;
}

.card-name {
  font-size: 15px;
  font-weight: 600;
  color: #1a1a2e;
}

.card-source {
  font-size: 10px;
  color: #8b5cf6;
  background: #f5f3ff;
  padding: 2px 6px;
  border-radius: 4px;
  white-space: nowrap;
}

.card-depth {
  font-size: 10px;
  padding: 2px 6px;
  border-radius: 4px;
  font-weight: 600;
  white-space: nowrap;
}

.card-depth.deep {
  color: #d97706;
  background: #fffbeb;
}

.card-depth.basic {
  color: #16a34a;
  background: #f0fdf4;
}

.card-meta {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.meta-category {
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 4px;
  white-space: nowrap;
}

.meta-duration {
  font-size: 12px;
  color: #9ca3af;
}

.meta-desc {
  font-size: 12px;
  color: #9ca3af;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 200px;
}

/* 卡片右侧 */
.card-actions {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 8px;
  flex-shrink: 0;
}

.card-btn {
  white-space: nowrap;
}

.locked-hint {
  font-size: 12px;
  color: #c0c0c0;
  display: flex;
  align-items: center;
  gap: 4px;
}

/* 补强分支条 */
.branch-strip {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 20px;
  background: #fffbeb;
  border-top: 1px solid #fde68a;
  font-size: 12px;
  color: #92400e;
  cursor: pointer;
  transition: background 0.2s;
}

.branch-strip:hover {
  background: #fef3c7;
}

/* ═══════════════════════════════════════════
   候选节点独立区域（虚化卡片）
   ═══════════════════════════════════════════ */
.candidate-area {
  margin-top: 24px;
  padding: 20px;
  background: #fafafa;
  border: 1px dashed #d9d9d9;
  border-radius: 12px;
}

.candidate-area-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.candidate-area-icon {
  font-size: 16px;
}

.candidate-area-title {
  font-size: 14px;
  font-weight: 600;
  color: #6b7280;
}

.candidate-area-tip {
  font-size: 12px;
  color: #9ca3af;
  margin: 0 0 16px 0;
  line-height: 1.6;
}

.candidate-area-tip strong {
  color: #4f6ef6;
}

.candidate-cards {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.candidate-ghost-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  background: #fff;
  border: 1px dashed #e5e7eb;
  border-radius: 8px;
  opacity: 0.7;
  min-width: 180px;
  transition: opacity 0.2s;
}

.candidate-ghost-card:hover {
  opacity: 0.9;
  border-color: #b9cbff;
}

.cand-num {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: #f5f5f5;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 10px;
  font-weight: 600;
  color: #b0b0b0;
  flex-shrink: 0;
}

.cand-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.cand-name {
  font-size: 13px;
  font-weight: 500;
  color: #9ca3af;
}

.cand-meta {
  display: flex;
  gap: 8px;
  font-size: 11px;
}

.cand-cat {
  font-weight: 600;
}

.cand-dur {
  color: #b0b0b0;
}

.cand-badge {
  font-size: 10px;
  color: #b0b0b0;
  background: #f5f5f5;
  padding: 2px 6px;
  border-radius: 4px;
  flex-shrink: 0;
}

/* ═══════════════════════════════════════════
   评估区域
   ═══════════════════════════════════════════ */
.assessment-section {
  margin-top: 8px;
}

.assessment-card {
  background: #fff;
  border-radius: 12px;
  padding: 20px;
  box-shadow: 0 1px 3px rgba(0,0,0,0.05);
}

.dimension-scores h4 {
  margin-bottom: 12px;
  font-size: 15px;
}

.dim-row {
  display: flex;
  align-items: center;
  margin-bottom: 8px;
}

.dim-label {
  width: 100px;
  font-size: 13px;
  color: #6b7280;
  flex-shrink: 0;
}

.assess-trigger {
  text-align: center;
  padding: 40px 24px;
  background: #fff;
  border-radius: 12px;
  box-shadow: 0 1px 3px rgba(0,0,0,0.05);
}

.assess-trigger h3 { margin: 0 0 8px; font-size: 18px; }
.assess-trigger p { color: #9ca3af; margin: 0 0 20px; font-size: 14px; }

/* ═══════════════════════════════════════════
   调整历史
   ═══════════════════════════════════════════ */
.log-item { font-size: 13px; }
.log-header { display: flex; align-items: center; gap: 8px; margin-bottom: 4px; }
.log-version { color: #4f6ef6; font-weight: 600; font-size: 12px; }
.log-time { color: #9ca3af; font-size: 12px; }
.log-summary { margin: 4px 0 8px; color: #6b7280; line-height: 1.6; }
.log-adjustments { margin-top: 4px; }
.adj-row { display: flex; align-items: center; gap: 8px; margin-bottom: 4px; font-size: 13px; }
</style>
