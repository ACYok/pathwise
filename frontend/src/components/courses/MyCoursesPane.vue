<script setup lang="ts">
/** 课程中心 - 我的课程：加载态、空态与课程卡片网格。 */
import { BookOutlined, CompassOutlined, PlusOutlined, ReloadOutlined } from "@ant-design/icons-vue";
import type { CourseItem } from "@/api/courses";
import CourseCard from "@/components/courses/CourseCard.vue";
import CourseStatePanel from "@/components/courses/CourseStatePanel.vue";

defineProps<{
  courses: CourseItem[];
  loading: boolean;
  error: string;
  discoverError: string;
  discoverTotal: number;
}>();

defineEmits<{
  retry: [];
  reloadDiscover: [];
  "go-discover": [];
  create: [];
  open: [courseId: number];
  "continue-learning": [courseId: number];
}>();
</script>

<template>
  <a-spin :spinning="loading" class="cc-spin">
    <CourseStatePanel v-if="error" title="我的课程加载失败" :level="3" variant="error">
      <template #icon><ReloadOutlined /></template>
      <p>{{ error }}</p>
      <a-button type="primary" @click="$emit('retry')">重新加载</a-button>
    </CourseStatePanel>

    <CourseStatePanel
      v-else-if="!loading && !courses.length"
      title="还没有加入课程"
      :level="3"
    >
      <template #icon><BookOutlined /></template>
      <p v-if="discoverError">发现页暂时加载失败，请稍后重试。</p>
      <p v-else-if="discoverTotal > 0">去发现页挑选一门感兴趣的课程开始学习。</p>
      <p v-else>创建第一门课程，导入教材即可构建专属知识体系。</p>
      <a-button v-if="discoverError" type="primary" @click="$emit('reloadDiscover')">
        <template #icon><ReloadOutlined /></template>
        重新加载发现页
      </a-button>
      <a-button v-else-if="discoverTotal > 0" type="primary" @click="$emit('go-discover')">
        <template #icon><CompassOutlined /></template>
        去发现
      </a-button>
      <a-button v-else type="primary" @click="$emit('create')">
        <template #icon><PlusOutlined /></template>
        创建第一门课程
      </a-button>
    </CourseStatePanel>

    <div v-else-if="courses.length" class="cc-grid">
      <CourseCard
        v-for="course in courses"
        :key="course.id"
        :course="course"
        mode="mine"
        @open="$emit('open', course.id)"
        @continue-learning="$emit('continue-learning', course.id)"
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
