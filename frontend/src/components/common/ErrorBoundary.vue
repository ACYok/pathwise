<script setup lang="ts">
import { ref, onErrorCaptured } from 'vue'
import { ReloadOutlined, BugOutlined } from '@ant-design/icons-vue'

const hasError = ref(false)
const errorMsg = ref('')

onErrorCaptured((err: Error) => {
  hasError.value = true
  errorMsg.value = err.message || '组件渲染出错'
  console.error('[ErrorBoundary]', err)
  return false // 阻止错误继续向上传播
})

function handleRetry() {
  hasError.value = false
  errorMsg.value = ''
}
</script>

<template>
  <div v-if="hasError" class="error-boundary">
    <div class="error-card">
      <BugOutlined class="error-icon" />
      <h3 class="error-title">页面遇到问题</h3>
      <p class="error-msg">{{ errorMsg }}</p>
      <a-button type="primary" @click="handleRetry">
        <template #icon><ReloadOutlined /></template>
        重试
      </a-button>
    </div>
  </div>
  <slot v-else />
</template>

<style scoped>
.error-boundary {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 300px;
  padding: 40px;
}

.error-card {
  text-align: center;
  padding: 40px;
  background: var(--color-bg-card, #fff);
  border-radius: var(--radius-lg, 12px);
  border: 1px solid var(--color-border, #e8e8e8);
  max-width: 400px;
}

.error-icon {
  font-size: 48px;
  color: var(--color-error, #e74c3c);
  margin-bottom: 16px;
}

.error-title {
  font-size: 18px;
  font-weight: 600;
  color: var(--color-text-primary, #1a1a1a);
  margin: 0 0 8px;
}

.error-msg {
  font-size: 14px;
  color: var(--color-text-secondary, #666);
  margin: 0 0 20px;
  line-height: 1.6;
}
</style>
