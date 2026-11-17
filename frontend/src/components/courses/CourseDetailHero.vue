<script setup lang="ts">
/** 课程详情顶部：名称、状态、可见性、创建者、学员数与更新时间。 */
import { computed } from "vue";
import { BookOutlined, TeamOutlined, UserOutlined } from "@ant-design/icons-vue";
import type { CourseItem } from "@/api/courses";
import { formatCourseStatus, formatLearnerCount } from "@/lib/coursePresentation";

const props = defineProps<{ course: CourseItem }>();

const statusLabel = computed(() => formatCourseStatus(props.course.status));
const visibilityLabel = computed(() => (props.course.visibility === "public" ? "公开" : "私有"));
const isArchived = computed(() => props.course.status === "archived");
const creatorLabel = computed(() => {
  if (props.course.is_owner) return "我创建的";
  return props.course.owner_name || "未知";
});
const learnerLabel = computed(() => formatLearnerCount(props.course.learner_count ?? 0));
const updatedLabel = computed(() => `更新于 ${formatDate(props.course.updated_at)}`);

function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleDateString("zh-CN", {
    year: "numeric",
    month: "long",
    day: "numeric",
  });
}
</script>

<template>
  <header class="cd-hero">
    <div class="hero-icon"><BookOutlined /></div>
    <div class="hero-main">
      <div class="hero-title-row">
        <h1 class="hero-title">{{ course.name }}</h1>
        <span class="hero-badge" :class="`badge-${course.status}`">{{ statusLabel }}</span>
        <span
          v-if="!isArchived"
          class="hero-visibility"
          :class="{ public: course.visibility === 'public' }"
        >
          {{ visibilityLabel }}
        </span>
      </div>
      <div class="hero-meta">
        <span><UserOutlined /> {{ creatorLabel }}</span>
        <span><TeamOutlined /> {{ learnerLabel }}</span>
        <span>{{ updatedLabel }}</span>
      </div>
    </div>
  </header>
</template>

<style scoped>
.cd-hero {
  display: flex;
  gap: 18px;
  padding: 24px;
  background: var(--color-bg-card);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-xl);
  box-shadow: var(--shadow-sm);
  margin-bottom: 18px;
}

.hero-icon {
  width: 64px;
  height: 64px;
  flex-shrink: 0;
  border-radius: var(--radius-lg);
  display: grid;
  place-items: center;
  background: linear-gradient(135deg, var(--color-primary-600), var(--color-primary-400));
  color: #fff;
  font-size: 30px;
}

.hero-main {
  flex: 1;
  min-width: 0;
}

.hero-title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.hero-title {
  margin: 0;
  font-size: var(--text-3xl);
  font-weight: 800;
  letter-spacing: -0.02em;
  color: var(--color-text-primary);
}

.hero-badge {
  padding: 2px 10px;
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

.hero-visibility {
  padding: 2px 10px;
  border-radius: var(--radius-full);
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  background: var(--color-bg-hover);
}

.hero-visibility.public {
  color: var(--color-info);
  background: var(--color-info-light);
}

.hero-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 18px;
  margin-top: 10px;
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}

.hero-meta span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

@media (max-width: 768px) {
  .cd-hero {
    flex-direction: column;
  }
}
</style>
