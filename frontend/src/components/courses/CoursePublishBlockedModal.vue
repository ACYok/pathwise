<script setup lang="ts">
/** 发布就绪校验未通过弹窗：列出缺失项与当前内容统计。 */
import type { CourseReadiness } from "@/api/courses";

defineProps<{
  open: boolean;
  missing: string[];
  readiness: CourseReadiness | null;
}>();

defineEmits<{
  "update:open": [value: boolean];
  complete: [];
}>();
</script>

<template>
  <a-modal
    :open="open"
    title="课程内容尚未就绪"
    ok-text="去完善课程内容"
    cancel-text="稍后再说"
    @update:open="$emit('update:open', $event)"
    @ok="$emit('complete')"
  >
    <p class="blocked-intro">发布前还需要完成以下内容：</p>
    <ul class="blocked-list">
      <li v-for="label in missing" :key="label">{{ label }}</li>
    </ul>
    <p v-if="readiness" class="blocked-meta">
      已解析教材 {{ readiness.processed_material_count }} 份 ·
      知识图谱节点 {{ readiness.graph_node_count }} 个
    </p>
  </a-modal>
</template>

<style scoped>
.blocked-intro {
  margin: 4px 0 8px;
  color: var(--color-text-primary);
}

.blocked-list {
  margin: 0 0 12px;
  padding-left: 18px;
  color: var(--color-text-secondary);
  line-height: 2;
}

.blocked-meta {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}
</style>
