<script setup lang="ts">
/** 课程详情：我的学习进度面板。 */
import CoursePanel from "@/components/courses/CoursePanel.vue";

defineProps<{ percent: number }>();
defineEmits<{ enter: [] }>();
</script>

<template>
  <CoursePanel title="我的学习进度">
    <div class="progress-head">
      <span>已完成节点比例</span>
      <b>{{ percent }}%</b>
    </div>
    <div class="progress-bar">
      <div class="progress-fill" :style="{ width: percent + '%' }" />
    </div>
    <a-button type="primary" size="large" class="cd-enter-btn" @click="$emit('enter')">
      进入学习
    </a-button>
  </CoursePanel>
</template>

<style scoped>
.progress-head {
  display: flex;
  justify-content: space-between;
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  margin-bottom: 8px;
}

.progress-head b {
  color: var(--color-primary-600);
}

.progress-bar {
  height: 10px;
  border-radius: var(--radius-full);
  background: var(--color-primary-50);
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, var(--color-primary-600), var(--color-primary-400));
  transition: width 0.8s ease;
}

.cd-enter-btn {
  margin-top: 18px;
}
</style>
