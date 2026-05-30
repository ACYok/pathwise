<script setup lang="ts">
import { computed, onMounted, onUnmounted } from 'vue'
import {
  SwapOutlined,
  ReloadOutlined,
  CloseOutlined,
  WifiOutlined,
} from '@ant-design/icons-vue'
import { useAgentStore } from '@/stores/agents'
import type { AgentSnapshot } from '@/types/agents'
import AgentCard from './AgentCard.vue'
import PipelineCanvas from './PipelineCanvas.vue'

const store = useAgentStore()

const sortedAgents = computed(() => {
  return Array.from(store.agents.values()).sort(
    (a, b) => a.pipeline_order - b.pipeline_order
  )
})

const recentEvents = computed(() => {
  return store.events.slice(0, 30)
})

const connectionBadge = computed(() => {
  switch (store.connectionStatus) {
    case 'connected': return { color: '#52c41a', text: '已连接' }
    case 'connecting': return { color: '#faad14', text: '连接中' }
    default: return { color: '#ff4d4f', text: '已断开' }
  }
})

function formatTime(ts: number): string {
  const d = new Date(ts * 1000)
  return d.toLocaleTimeString('zh-CN', { hour12: false })
}

onMounted(() => {
  store.init()
})

onUnmounted(() => {
  store.destroy()
})
</script>

<template>
  <div class="agent-panel">
    <!-- Header -->
    <div class="panel-header">
      <div class="header-title">
        <span class="title-text">多智能体状态</span>
        <a-badge
          :color="connectionBadge.color"
          :status="store.connectionStatus === 'connected' ? 'success' : store.connectionStatus === 'connecting' ? 'processing' : 'error'"
        />
        <span class="connection-text">{{ connectionBadge.text }}</span>
      </div>
      <div class="header-actions">
        <a-segmented
          v-model:value="store.mode"
          :options="[
            { value: 'realtime', label: '实时' },
            { value: 'overview', label: '架构' },
          ]"
          size="small"
          style="background: rgba(255,255,255,0.08);"
        />
        <a-button type="text" size="small" @click="store.fetchStatus" class="action-btn">
          <ReloadOutlined />
        </a-button>
      </div>
    </div>

    <!-- 活跃提示 -->
    <div v-if="store.hasActiveAgents" class="active-banner">
      <WifiOutlined class="pulse-icon" />
      <span>{{ store.activeCount }} 个 Agent 正在运行</span>
    </div>

    <!-- 流水线拓扑 -->
    <div class="section">
      <div class="section-title">流水线拓扑</div>
      <PipelineCanvas
        :stages="store.stages"
        :edges="store.pipeline?.edges || []"
        :agents="store.agents"
        :is-live="store.mode === 'realtime'"
      />
    </div>

    <!-- Agent 列表 -->
    <div class="section">
      <div class="section-title">
        Agent 列表
        <span class="subtitle">({{ store.activeCount }} 活跃 / {{ sortedAgents.length }} 总计)</span>
      </div>
      <div class="agent-list">
        <AgentCard
          v-for="agent in sortedAgents"
          :key="agent.agent_id"
          :agent="agent"
        />
      </div>
    </div>

    <!-- 事件日志 -->
    <div class="section event-section">
      <div class="section-title">事件日志</div>
      <div class="event-log" ref="eventLogRef">
        <div v-if="recentEvents.length === 0" class="empty-log">
          等待 Agent 事件...
        </div>
        <div
          v-for="(evt, i) in recentEvents"
          :key="`${evt.timestamp}-${i}`"
          class="event-item"
        >
          <span class="event-time">{{ formatTime(evt.timestamp) }}</span>
          <span
            class="event-status"
            :class="`event-${evt.status}`"
          >{{ evt.status === 'running' ? '▶' : evt.status === 'done' ? '✓' : evt.status === 'error' ? '✗' : '○' }}</span>
          <span class="event-agent">{{ evt.name }}</span>
          <span class="event-msg">{{ evt.message || evt.step || evt.event_type }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.agent-panel {
  height: 100%;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  color: rgba(255, 255, 255, 0.85);
}

/* Header */
.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 14px 16px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  flex-shrink: 0;
}
.header-title {
  display: flex;
  align-items: center;
  gap: 8px;
}
.title-text {
  font-size: 15px;
  font-weight: 600;
}
.connection-text {
  font-size: 11px;
  color: rgba(255, 255, 255, 0.45);
}
.header-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
.action-btn {
  color: rgba(255, 255, 255, 0.45);
}
.action-btn:hover {
  color: rgba(255, 255, 255, 0.85);
}

/* 活跃横幅 */
.active-banner {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 16px;
  background: rgba(24, 144, 255, 0.12);
  border-bottom: 1px solid rgba(24, 144, 255, 0.2);
  font-size: 13px;
  color: #1890ff;
  flex-shrink: 0;
}
.pulse-icon {
  animation: pulse 1.5s ease-in-out infinite;
}
@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.4; }
}

/* 区块 */
.section {
  flex-shrink: 0;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}
.section-title {
  padding: 10px 16px 6px;
  font-size: 12px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.45);
  text-transform: uppercase;
  letter-spacing: 0.5px;
}
.subtitle {
  font-weight: 400;
  color: rgba(255, 255, 255, 0.3);
}

/* Agent 列表 */
.agent-list {
  padding: 0 12px 8px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-height: 420px;
  overflow-y: auto;
}
.agent-list::-webkit-scrollbar {
  width: 4px;
}
.agent-list::-webkit-scrollbar-thumb {
  background: rgba(255, 255, 255, 0.1);
  border-radius: 2px;
}

/* 事件日志 */
.event-section {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.event-log {
  flex: 1;
  overflow-y: auto;
  padding: 0 16px 8px;
  font-size: 11px;
  font-family: 'SF Mono', 'Menlo', 'Consolas', monospace;
}
.event-log::-webkit-scrollbar {
  width: 4px;
}
.event-log::-webkit-scrollbar-thumb {
  background: rgba(255, 255, 255, 0.1);
  border-radius: 2px;
}
.empty-log {
  color: rgba(255, 255, 255, 0.25);
  text-align: center;
  padding: 20px 0;
}
.event-item {
  display: flex;
  gap: 8px;
  padding: 3px 0;
  color: rgba(255, 255, 255, 0.5);
  border-bottom: 1px solid rgba(255, 255, 255, 0.03);
  align-items: baseline;
}
.event-time {
  color: rgba(255, 255, 255, 0.25);
  flex-shrink: 0;
  min-width: 56px;
}
.event-status {
  flex-shrink: 0;
  width: 14px;
  text-align: center;
}
.event-status.event-running { color: #1890ff; }
.event-status.event-done { color: #52c41a; }
.event-status.event-error { color: #ff4d4f; }
.event-agent {
  color: rgba(255, 255, 255, 0.7);
  font-weight: 500;
  flex-shrink: 0;
  max-width: 100px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.event-msg {
  color: rgba(255, 255, 255, 0.45);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
