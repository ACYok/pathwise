<script setup lang="ts">
/** 课程详情右侧：学习入口（开始学习 / 进入学习）。 */
import CoursePanel from "@/components/courses/CoursePanel.vue";

defineProps<{ enrolled: boolean; enrolling: boolean }>();
defineEmits<{ start: []; enter: [] }>();
</script>

<template>
  <CoursePanel title="学习">
    <a-button
      v-if="!enrolled"
      type="primary"
      size="large"
      block
      :loading="enrolling"
      @click="$emit('start')"
    >
      开始学习
    </a-button>
    <a-button v-else type="primary" size="large" block @click="$emit('enter')">
      进入学习
    </a-button>
    <p v-if="!enrolled" class="action-hint">选课后即可进入个性化学习路径。</p>
  </CoursePanel>
</template>

<style scoped>
.action-hint {
  margin: 12px 0 0;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  text-align: center;
}
</style>
