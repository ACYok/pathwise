<script setup lang="ts">
/** 课程详情右侧：课程管理操作（编辑 / 发布 / 撤回 / 归档 / 恢复）。 */
import {
  EditOutlined,
  EyeInvisibleOutlined,
  RollbackOutlined,
  RocketOutlined,
  UndoOutlined,
} from "@ant-design/icons-vue";
import CoursePanel from "@/components/courses/CoursePanel.vue";

defineProps<{
  isPublished: boolean;
  isArchived: boolean;
  mutating: boolean;
  publishChecking: boolean;
}>();

defineEmits<{
  edit: [];
  publish: [];
  unpublish: [];
  archive: [];
  restore: [];
}>();
</script>

<template>
  <CoursePanel title="课程管理">
    <div class="manage-actions">
      <a-button block :disabled="mutating" @click="$emit('edit')">
        <template #icon><EditOutlined /></template>
        编辑课程信息
      </a-button>
      <a-button
        v-if="!isPublished && !isArchived"
        type="primary"
        block
        :loading="publishChecking || mutating"
        @click="$emit('publish')"
      >
        <template #icon><RocketOutlined /></template>
        发布课程
      </a-button>
      <a-button v-if="isPublished" block :disabled="mutating" @click="$emit('unpublish')">
        <template #icon><EyeInvisibleOutlined /></template>
        撤回发布
      </a-button>
      <a-button v-if="!isArchived" block danger :disabled="mutating" @click="$emit('archive')">
        <template #icon><RollbackOutlined /></template>
        归档课程
      </a-button>
      <a-button v-if="isArchived" block type="primary" :disabled="mutating" @click="$emit('restore')">
        <template #icon><UndoOutlined /></template>
        恢复课程
      </a-button>
    </div>
  </CoursePanel>
</template>

<style scoped>
.manage-actions {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
</style>
