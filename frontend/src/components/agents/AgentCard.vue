<script setup lang="ts">
import { computed } from 'vue'
import {
  RobotOutlined,
  FileTextOutlined,
  FormOutlined,
  ApartmentOutlined,
  CodeOutlined,
  VideoCameraOutlined,
  AuditOutlined,
  ToolOutlined,
  BarChartOutlined,
  CustomerServiceOutlined,
} from '@ant-design/icons-vue'
import type { AgentSnapshot } from '@/types/agents'

const props = defineProps<{
  agent: AgentSnapshot
}>()

const iconMap: Record<string, unknown> = {
  'deployment-unit': RobotOutlined,
  'file-text': FileTextOutlined,
  form: FormOutlined,
  apartment: ApartmentOutlined,
  code: CodeOutlined,
  'video-camera': VideoCameraOutlined,
  audit: AuditOutlined,
  tool: ToolOutlined,
  'bar-chart': BarChartOutlined,
  'customer-service': CustomerServiceOutlined,
}

const iconComponent = computed(() => iconMap[props.agent.icon] || RobotOutlined)

const statusColor = computed(() => {
  switch (props.agent.status) {
    case 'running': return '#1890ff'
    case 'done': return '#52c41a'
    case 'error': return '#ff4d4f'
    default: return '#8c8c8c'
  }
})

const statusLabel = computed(() => {
  switch (props.agent.status) {
    case 'running': return '运行中'
    case 'done': return '已完成'
    case 'error': return '错误'
    default: return '空闲'
  }
})

const statusClass = computed(() => `status-${props.agent.status}`)
</script>

<template>
  <div class="agent-card" :class="statusClass">
    <div class="card-left">
      <div class="icon-wrap" :style="{ color: statusColor, borderColor: statusColor }">
        <component :is="iconComponent" />
      </div>
      <div class="card-info">
        <div class="card-name">{{ agent.name }}</div>
        <div v-if="agent.message" class="card-msg">{{ agent.message }}</div>
      </div>
    </div>
    <div class="card-right">
      <a-tag :color="statusColor" class="status-tag">{{ statusLabel }}</a-tag>
    </div>
    <div v-if="agent.status === 'running' && agent.percent != null" class="progress-bar">
      <div class="progress-fill" :style="{ width: `${agent.percent}%` }" />
    </div>
  </div>
</template>

<style scoped>
.agent-card {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  padding: 8px 12px;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.04);
  transition: background 0.3s;
  position: relative;
  overflow: hidden;
}
.agent-card:hover {
  background: rgba(255, 255, 255, 0.08);
}
.agent-card.status-running {
  background: rgba(24, 144, 255, 0.08);
}
.card-left {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: 1;
  min-width: 0;
}
.icon-wrap {
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  font-size: 16px;
  flex-shrink: 0;
}
.status-running .icon-wrap {
  animation: pulse 1.5s ease-in-out infinite;
}
@keyframes pulse {
  0%, 100% { box-shadow: 0 0 0 0 rgba(24, 144, 255, 0.4); }
  50% { box-shadow: 0 0 0 6px rgba(24, 144, 255, 0); }
}
.card-info {
  min-width: 0;
}
.card-name {
  font-size: 13px;
  color: rgba(255, 255, 255, 0.85);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.card-msg {
  font-size: 11px;
  color: rgba(255, 255, 255, 0.45);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  margin-top: 2px;
}
.card-right {
  flex-shrink: 0;
}
.status-tag {
  font-size: 11px;
  line-height: 20px;
  border: none;
  margin: 0;
}
.progress-bar {
  width: 100%;
  height: 2px;
  background: rgba(255, 255, 255, 0.08);
  margin-top: 6px;
  border-radius: 1px;
  overflow: hidden;
}
.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, #1890ff, #52c41a);
  border-radius: 1px;
  transition: width 0.5s ease;
}
</style>
