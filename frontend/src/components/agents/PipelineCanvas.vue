<script setup lang="ts">
import { computed } from 'vue'
import type { AgentSnapshot, PipelineStage, PipelineEdge } from '@/types/agents'
import { agentNodeKind, nodeDisplayName } from '@/lib/agentWorkflow'

const props = defineProps<{
  stages: PipelineStage[]
  edges: PipelineEdge[]
  agents: Map<string, AgentSnapshot>
  isLive: boolean
}>()

const stageAgentMap = computed(() => {
  const map: Record<string, AgentSnapshot[]> = {}
  for (const stage of props.stages) {
    map[stage.id] = stage.agents
      .map((id) => props.agents.get(id))
      .filter(Boolean) as AgentSnapshot[]
  }
  return map
})

function getStatusColor(stageId: string): string {
  const agents = stageAgentMap.value[stageId]
  if (!agents || agents.length === 0) return '#8c8c8c'
  if (agents.some((a) => a.status === 'running')) return '#1890ff'
  if (agents.every((a) => a.status === 'done')) return '#52c41a'
  if (agents.some((a) => a.status === 'error')) return '#ff4d4f'
  return '#8c8c8c'
}

function getAgentStatusColor(agent: AgentSnapshot | undefined): string {
  if (!agent) return '#8c8c8c'
  switch (agent.status) {
    case 'running': return '#1890ff'
    case 'done': return '#52c41a'
    case 'error': return '#ff4d4f'
    default: return '#8c8c8c'
  }
}

function getAgentStatusClass(agent: AgentSnapshot | undefined): string {
  if (!agent) return ''
  return `agent-${agent.status}`
}

function getActiveEdges(): PipelineEdge[] {
  if (!props.isLive) return []
  return props.edges.filter((e) => {
    const fromAgent = props.agents.get(e.from)
    const toAgent = props.agents.get(e.to)
    return fromAgent?.status === 'done' || toAgent?.status === 'running'
  })
}

const activeEdgeSet = computed(() => new Set(getActiveEdges().map((e) => `${e.from}->${e.to}`)))

function getNodeName(agent: AgentSnapshot | undefined, fallbackId: string): string {
  return nodeDisplayName(fallbackId, agent?.name || fallbackId)
}

function getNodeKindText(agentId: string): string {
  return agentNodeKind(agentId) === 'executable' ? 'Agent' : '阶段'
}
</script>

<template>
  <div class="pipeline-canvas">
    <div class="pipeline-scroll">
      <template v-for="(stage, si) in stages" :key="stage.id">
        <!-- 阶段间箭头 -->
        <div v-if="si > 0" class="stage-arrow">
          <div class="arrow-line" :style="{ borderColor: getStatusColor(stage.id) }" />
          <div class="arrow-head" :style="{ borderLeftColor: getStatusColor(stage.id) }" />
        </div>

        <!-- 阶段卡片 -->
        <div class="stage-card" :style="{ borderColor: stage.color + '44' }">
          <div class="stage-header" :style="{ background: stage.color + '22', color: stage.color }">
            {{ stage.name }}
          </div>
          <div class="stage-agents">
            <div
              v-for="aid in stage.agents"
              :key="aid"
              class="agent-node"
              :class="getAgentStatusClass(agents.get(aid))"
            >
              <div class="node-dot" :style="{ background: getAgentStatusColor(agents.get(aid)) }" />
              <span class="node-name">{{ getNodeName(agents.get(aid), aid) }}</span>
              <span class="node-kind">{{ getNodeKindText(aid) }}</span>
            </div>
          </div>
        </div>
      </template>
    </div>

    <!-- 图例 -->
    <div class="legend">
      <span class="legend-item"><span class="dot idle" /> 空闲</span>
      <span class="legend-item"><span class="dot running" /> 运行中</span>
      <span class="legend-item"><span class="dot done" /> 已完成</span>
      <span class="legend-item"><span class="dot error" /> 错误</span>
    </div>
  </div>
</template>

<style scoped>
.pipeline-canvas {
  padding: 14px 12px 12px;
}
.pipeline-scroll {
  display: flex;
  align-items: flex-start;
  gap: 0;
  overflow-x: auto;
  min-height: 190px;
  padding: 0 0 12px;
}
.pipeline-scroll::-webkit-scrollbar {
  height: 4px;
}
.pipeline-scroll::-webkit-scrollbar-thumb {
  background: rgba(255, 255, 255, 0.15);
  border-radius: 2px;
}

/* 阶段间箭头 */
.stage-arrow {
  display: flex;
  align-items: center;
  flex-shrink: 0;
  padding-top: 34px;
}
.arrow-line {
  width: 26px;
  height: 0;
  border-top: 2px dashed rgba(255, 255, 255, 0.25);
}
.arrow-head {
  width: 0;
  height: 0;
  border-top: 5px solid transparent;
  border-bottom: 5px solid transparent;
  border-left: 7px solid rgba(255, 255, 255, 0.25);
}

/* 阶段卡片 */
.stage-card {
  flex-shrink: 0;
  min-width: 156px;
  border: 1px solid;
  border-radius: 8px;
  overflow: hidden;
  background: rgba(255, 255, 255, 0.035);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.05);
}
.stage-header {
  font-size: 12px;
  font-weight: 600;
  text-align: center;
  padding: 7px 10px;
}
.stage-agents {
  padding: 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

/* Agent 节点 */
.agent-node {
  display: flex;
  align-items: center;
  gap: 6px;
  min-height: 26px;
  padding: 4px 6px;
  border-radius: 6px;
  font-size: 11px;
  color: rgba(255, 255, 255, 0.65);
  background: rgba(255, 255, 255, 0.03);
  transition: all 0.3s;
}
.agent-node.agent-running {
  color: rgba(255, 255, 255, 0.85);
  background: rgba(24, 144, 255, 0.12);
}
.agent-node.agent-done {
  color: rgba(255, 255, 255, 0.75);
}
.node-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}
.agent-running .node-dot {
  animation: pulse-dot 1s ease-in-out infinite;
}
@keyframes pulse-dot {
  0%, 100% { box-shadow: 0 0 0 0 currentColor; }
  50% { box-shadow: 0 0 0 4px transparent; }
}
.node-name {
  min-width: 0;
  flex: 1;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.node-kind {
  flex-shrink: 0;
  padding: 1px 4px;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.08);
  color: rgba(255, 255, 255, 0.55);
  font-size: 10px;
}

/* 图例 */
.legend {
  display: flex;
  gap: 16px;
  padding: 10px 12px 2px;
  font-size: 11px;
  color: rgba(255, 255, 255, 0.45);
  border-top: 1px solid rgba(255, 255, 255, 0.06);
  margin-top: 8px;
  flex-wrap: wrap;
}
.legend-item {
  display: flex;
  align-items: center;
  gap: 4px;
}
.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}
.dot.idle { background: #8c8c8c; }
.dot.running { background: #1890ff; }
.dot.done { background: #52c41a; }
.dot.error { background: #ff4d4f; }
</style>
