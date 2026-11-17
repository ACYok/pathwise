<script setup lang="ts">
/** 课程中心 - 归档课程：加载态、空态与恢复操作。 */
import { BookOutlined, ReloadOutlined } from "@ant-design/icons-vue";
import type { CourseItem } from "@/api/courses";
import CourseCard from "@/components/courses/CourseCard.vue";
import CourseStatePanel from "@/components/courses/CourseStatePanel.vue";

defineProps<{
  items: CourseItem[];
  loading: boolean;
  error: string;
  busyId: number | null;
}>();

defineEmits<{
  retry: [];
  open: [courseId: number];
  restore: [courseId: number];
}>();
</script>

<template>
  <a-spin :spinning="loading" class="cc-spin">
    <CourseStatePanel v-if="error" title="归档课程加载失败" :level="3" variant="error">
      <template #icon><ReloadOutlined /></template>
      <p>{{ error }}</p>
      <a-button type="primary" @click="$emit('retry')">重新加载</a-button>
    </CourseStatePanel>

    <CourseStatePanel v-else-if="!loading && !items.length" title="暂无归档课程" :level="3">
      <template #icon><BookOutlined /></template>
      <p>归档后的课程会出现在这里，可随时恢复继续使用。</p>
    </CourseStatePanel>

    <div v-else-if="items.length" class="cc-grid">
      <CourseCard
        v-for="course in items"
        :key="course.id"
        :course="course"
        mode="archived"
        :busy="busyId === course.id"
        @open="$emit('open', course.id)"
        @restore="$emit('restore', course.id)"
      />
    </div>
  </a-spin>
</template>

<style scoped>
.cc-spin :deep(.ant-spin-container) {
  min-height: 320px;
}

.cc-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 16px;
}
</style>
