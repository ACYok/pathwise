<script setup lang="ts">
/** 课程页统一面板容器：白色卡片 + 标题 + 内容插槽。 */
defineProps<{ title: string }>();
</script>

<template>
  <section class="course-panel">
    <h2 class="panel-title">{{ title }}</h2>
    <slot />
  </section>
</template>

<style scoped>
.course-panel {
  padding: 22px 24px;
  background: var(--color-bg-card);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-xl);
  box-shadow: var(--shadow-sm);
}

.panel-title {
  margin: 0 0 12px;
  font-size: var(--text-lg);
  font-weight: 700;
  color: var(--color-text-primary);
}
</style>
