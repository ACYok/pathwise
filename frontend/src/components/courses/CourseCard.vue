<script setup lang="ts">
/**
 * 课程卡片：课程中心「我的课程」「发现课程」「归档课程」三个场景共用
 * - mine：展示学习进度与继续学习入口
 * - discover：展示学员数与选课入口
 * - archived：展示恢复入口
 * 点击卡片跳转课程详情；按钮操作通过事件上抛，由页面处理
 */
import { computed } from "vue";
import {
  BookOutlined,
  RightOutlined,
  TeamOutlined,
  UndoOutlined,
  UserOutlined,
} from "@ant-design/icons-vue";
import type { CourseItem } from "@/api/courses";
import { formatCourseStatus, formatLearnerCount } from "@/lib/coursePresentation";

const props = withDefaults(
  defineProps<{
    course: CourseItem;
    /** 卡片场景：我的课程 / 发现课程 / 归档课程 */
    mode?: "mine" | "discover" | "archived";
    /** 操作进行中（如选课请求），禁用卡片按钮 */
    busy?: boolean;
  }>(),
  { mode: "mine", busy: false },
);

const emit = defineEmits<{
  (e: "open", courseId: number): void;
  (e: "enroll", courseId: number): void;
  (e: "continue-learning", courseId: number): void;
  (e: "restore", courseId: number): void;
}>();

const statusLabel = computed(() => formatCourseStatus(props.course.status));
const progressPercent = computed(() =>
  Math.max(0, Math.min(100, props.course.progress_percent ?? 0)),
);
const creatorLabel = computed(() => {
  if (props.course.is_owner) return "我创建的";
  if (props.course.owner_name) return `由 ${props.course.owner_name} 创建`;
  return "";
});
const learnerLabel = computed(() =>
  formatLearnerCount(props.course.learner_count ?? 0),
);
const excerpt = computed(() => props.course.description?.trim() || "暂无简介");
</script>

<template>
  <article
    class="course-card"
    :class="`mode-${mode}`"
    @click="emit('open', course.id)"
  >
    <div class="card-head">
      <div class="card-icon"><BookOutlined /></div>
      <div class="card-title">
        <h3 class="card-name">{{ course.name }}</h3>
        <span class="card-badge" :class="`badge-${course.status}`">{{ statusLabel }}</span>
      </div>
      <RightOutlined class="card-arrow" />
    </div>

    <p class="card-desc">{{ excerpt }}</p>

    <div v-if="mode === 'mine' && course.is_enrolled" class="card-progress">
      <div class="progress-head">
        <span>学习进度</span>
        <b>{{ progressPercent }}%</b>
      </div>
      <div class="progress-bar">
        <div class="progress-fill" :style="{ width: progressPercent + '%' }" />
      </div>
    </div>

    <div class="card-meta">
      <span v-if="creatorLabel" class="meta-item"><UserOutlined /> {{ creatorLabel }}</span>
      <span class="meta-item"><TeamOutlined /> {{ learnerLabel }}</span>
    </div>

    <div class="card-actions">
      <template v-if="mode === 'mine'">
        <a-button
          v-if="course.is_enrolled"
          type="primary"
          block
          @click.stop="emit('continue-learning', course.id)"
        >
          继续学习 <RightOutlined />
        </a-button>
        <a-button v-else block @click.stop="emit('open', course.id)">查看详情</a-button>
      </template>
      <template v-else-if="mode === 'archived'">
        <a-button
          type="primary"
          block
          :loading="busy"
          @click.stop="emit('restore', course.id)"
        >
          <template #icon><UndoOutlined /></template>
          恢复课程
        </a-button>
      </template>
      <template v-else>
        <a-button
          v-if="course.is_enrolled"
          block
          @click.stop="emit('continue-learning', course.id)"
        >
          进入学习
        </a-button>
        <a-button
          v-else
          type="primary"
          block
          :loading="busy"
          @click.stop="emit('enroll', course.id)"
        >
          选课
        </a-button>
      </template>
    </div>
  </article>
</template>

<style scoped>
.course-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 20px;
  background: var(--color-bg-card);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-xl);
  box-shadow: var(--shadow-sm);
  cursor: pointer;
  transition: box-shadow var(--transition-normal), transform var(--transition-normal), border-color var(--transition-normal);
}

.course-card:hover {
  border-color: var(--color-primary-200);
  box-shadow: var(--shadow-lg);
  transform: translateY(-2px);
}

.card-head {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}

.card-icon {
  width: 40px;
  height: 40px;
  flex-shrink: 0;
  border-radius: var(--radius-md);
  display: grid;
  place-items: center;
  background: var(--color-primary-50);
  color: var(--color-primary-600);
  font-size: 18px;
}

.card-title {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.card-name {
  margin: 0;
  font-size: var(--text-lg);
  font-weight: 700;
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.card-badge {
  align-self: flex-start;
  padding: 1px 8px;
  border-radius: var(--radius-full);
  font-size: var(--text-xs);
  font-weight: 500;
}

.badge-published {
  color: var(--color-primary-700);
  background: var(--color-primary-50);
}

.badge-draft {
  color: var(--color-text-secondary);
  background: var(--color-bg-hover);
}

.badge-archived {
  color: var(--color-warning-dark);
  background: var(--color-warning-light);
}

.card-arrow {
  color: var(--color-text-muted);
  font-size: 12px;
  margin-top: 4px;
}

.card-desc {
  margin: 0;
  min-height: 40px;
  font-size: var(--text-sm);
  line-height: 1.6;
  color: var(--color-text-secondary);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.card-progress {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.progress-head {
  display: flex;
  justify-content: space-between;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

.progress-head b {
  color: var(--color-primary-600);
}

.progress-bar {
  height: 8px;
  border-radius: var(--radius-full);
  background: var(--color-primary-50);
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, var(--color-primary-600), var(--color-primary-400));
  transition: width 0.6s ease;
}

.card-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

.meta-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.card-actions {
  margin-top: auto;
  padding-top: 4px;
}
</style>
