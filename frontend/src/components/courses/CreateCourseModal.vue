<script setup lang="ts">
/** 创建课程弹窗：表单状态在内部维护，提交交给父组件调用接口。 */
import { reactive, watch } from "vue";

const props = defineProps<{ open: boolean; creating: boolean }>();

const emit = defineEmits<{
  "update:open": [value: boolean];
  submit: [payload: { name: string; description: string }];
}>();

const form = reactive({ name: "", description: "" });

watch(
  () => props.open,
  (open) => {
    if (!open) return;
    form.name = "";
    form.description = "";
  },
  { immediate: true },
);

function handleSubmit() {
  emit("submit", { name: form.name.trim(), description: form.description.trim() });
}
</script>

<template>
  <a-modal
    :open="open"
    title="创建课程"
    :confirm-loading="creating"
    ok-text="创建"
    cancel-text="取消"
    @update:open="emit('update:open', $event)"
    @ok="handleSubmit"
  >
    <a-form layout="vertical" class="create-form">
      <a-form-item label="课程名称" required>
        <a-input
          v-model:value="form.name"
          :maxlength="50"
          placeholder="例如：机器学习导论"
          @press-enter="handleSubmit"
        />
      </a-form-item>
      <a-form-item label="课程简介">
        <a-textarea
          v-model:value="form.description"
          :maxlength="500"
          :rows="4"
          placeholder="介绍一下这门课程的内容与适合人群（可选）"
        />
      </a-form-item>
    </a-form>
  </a-modal>
</template>

<style scoped>
.create-form {
  margin-top: 8px;
}
</style>
