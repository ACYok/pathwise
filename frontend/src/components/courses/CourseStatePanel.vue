<script setup lang="ts">
/** 课程页统一状态块：空状态 / 错误状态，图标与操作按钮通过插槽传入。 */
withDefaults(
  defineProps<{
    title: string;
    level?: 2 | 3;
    variant?: "default" | "error";
  }>(),
  { level: 2, variant: "default" },
);
</script>

<template>
  <section
    class="course-state"
    :class="variant"
    :role="variant === 'error' ? 'alert' : 'status'"
  >
    <div class="state-icon"><slot name="icon" /></div>
    <component :is="`h${level}`" class="state-title">{{ title }}</component>
    <div class="state-body"><slot /></div>
  </section>
</template>

<style scoped>
.course-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 64px 24px;
  text-align: center;
  background: var(--color-bg-card);
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-xl);
}

.state-title {
  margin: 6px 0 0;
  font-size: var(--text-2xl);
  color: var(--color-text-primary);
}

.state-body {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}

.state-body :slotted(p) {
  margin: 0;
  max-width: 420px;
  font-size: var(--text-base);
  color: var(--color-text-secondary);
}

.state-icon {
  width: 60px;
  height: 60px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: var(--color-primary-50);
  color: var(--color-primary-500);
  font-size: 28px;
}

.course-state.error {
  border-color: #f1d1c4;
}

.course-state.error .state-icon {
  background: var(--color-error-light);
  color: var(--color-error);
}
</style>
