<script setup lang="ts">
/** 编辑课程信息弹窗：表单状态在内部维护，提交交给父组件调用接口。 */
import { reactive, watch } from "vue";

const props = defineProps<{
  open: boolean;
  name: string;
  description: string;
  saving: boolean;
}>();

const emit = defineEmits<{
  "update:open": [value: boolean];
  submit: [payload: { name: string; description: string }];
}>();

const form = reactive({ name: "", description: "" });

watch(
  () => props.open,
  (open) => {
    if (!open) return;
    form.name = props.name;
    form.description = props.description;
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
    title="编辑课程信息"
    :confirm-loading="saving"
    ok-text="保存"
    cancel-text="取消"
    @update:open="emit('update:open', $event)"
    @ok="handleSubmit"
  >
    <a-form layout="vertical" class="edit-form">
      <a-form-item label="课程名称" required>
        <a-input v-model:value="form.name" :maxlength="50" placeholder="课程名称" />
      </a-form-item>
      <a-form-item label="课程简介">
        <a-textarea
          v-model:value="form.description"
          :maxlength="500"
          :rows="4"
          placeholder="介绍一下这门课程的内容与适合人群"
        />
      </a-form-item>
    </a-form>
  </a-modal>
</template>

<style scoped>
.edit-form {
  margin-top: 8px;
}
</style>
