<script setup lang="ts">
import { BellOutlined, CheckCircleOutlined, InfoCircleOutlined, WarningOutlined } from "@ant-design/icons-vue";
</script>

<template>
  <div class="notif-root">
    <h2 class="page-title">通知中心</h2>

    <div class="notif-list">
      <div class="notif-empty">
        <BellOutlined style="font-size: 56px; color: #d9d9d9; margin-bottom: 16px;" />
        <h3>暂无通知</h3>
        <p>资源生成完成、评估结果、系统公告等将在此显示</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.notif-root { max-width: var(--space-content-max-width); margin: 0 auto; }
.page-title { font-size: var(--text-2xl); margin-bottom: 24px; }
.notif-empty { text-align: center; padding: 80px 24px; color: var(--color-text-muted); }
.notif-empty h3 { margin: 0 0 8px 0; }
.notif-empty p { margin: 0; }
</style>
