<script setup lang="ts">
import { useRouter } from 'vue-router'
import { HomeOutlined } from '@ant-design/icons-vue'

const router = useRouter()
</script>

<template>
  <div class="not-found">
    <div class="nf-content">
      <div class="nf-code">404</div>
      <h2 class="nf-title">页面不存在</h2>
      <p class="nf-desc">你访问的页面可能已被移除或地址有误</p>
      <a-button type="primary" size="large" @click="router.push('/dashboard')">
        <template #icon><HomeOutlined /></template>
        返回首页
      </a-button>
    </div>
  </div>
</template>

<style scoped>
.not-found {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 60vh;
}

.nf-content {
  text-align: center;
}

.nf-code {
  font-size: 96px;
  font-weight: 700;
  color: var(--color-primary-200, #a0d4b9);
  line-height: 1;
  margin-bottom: 8px;
  font-family: 'Playfair Display', serif;
}

.nf-title {
  font-size: 22px;
  font-weight: 600;
  color: var(--color-text-primary, #1a1a1a);
  margin: 0 0 8px;
}

.nf-desc {
  font-size: 14px;
  color: var(--color-text-secondary, #666);
  margin: 0 0 24px;
}
</style>
