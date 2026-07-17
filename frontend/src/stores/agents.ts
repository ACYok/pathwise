import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { AgentSnapshot, AgentEvent, PipelineDefinition, PipelineStage } from '@/types/agents'
import { streamAgentEvents, getAgentStatus, getPipeline } from '@/api/agents'

const MAX_EVENTS = 200

export const useAgentStore = defineStore('agents', () => {
  // ===== State =====
  const agents = ref<Map<string, AgentSnapshot>>(new Map())
  const events = ref<AgentEvent[]>([])
  const connectionStatus = ref<'connected' | 'disconnected' | 'connecting'>('disconnected')
  const mode = ref<'realtime' | 'overview'>('realtime')
  const panelExpanded = ref(false)
  const pipeline = ref<PipelineDefinition | null>(null)

  let abortCtrl: AbortController | null = null
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null
  let reconnectAttempt = 0

  // ===== Computed =====
  const activeCount = computed(() =>
    Array.from(agents.value.values()).filter((a) => a.status === 'running').length
  )

  const hasActiveAgents = computed(() => activeCount.value > 0)

  const agentsByGroup = computed(() => {
    const groups: Record<string, AgentSnapshot[]> = {}
    for (const agent of agents.value.values()) {
      const g = agent.group || 'other'
      if (!groups[g]) groups[g] = []
      groups[g].push(agent)
    }
    return groups
  })

  const stages = computed((): PipelineStage[] => {
    return pipeline.value?.stages || []
  })

  // ===== Actions =====
  function applySnapshot(snapshots: AgentSnapshot[]) {
    for (const snap of snapshots) {
      agents.value.set(snap.agent_id, snap)
    }
  }

  function handleAgentEvent(event: AgentEvent) {
    const existing = agents.value.get(event.agent_id)
    agents.value.set(event.agent_id, {
      agent_id: event.agent_id,
      name: event.name || existing?.name || event.agent_id,
      description: existing?.description || event.description || '',
      status: event.status as AgentSnapshot['status'],
      icon: existing?.icon || 'robot',
      group: existing?.group || 'other',
      pipeline_order: existing?.pipeline_order || 99,
      step: event.step,
      percent: event.percent,
      message: event.message,
      last_event_time: event.timestamp,
      event_type: event.event_type,
      tools: existing?.tools,
      memory: existing?.memory,
      run_id: event.run_id,
    })

    events.value.unshift(event)
    if (events.value.length > MAX_EVENTS) {
      events.value = events.value.slice(0, MAX_EVENTS)
    }
  }

  function connectSSE() {
    if (abortCtrl) {
      abortCtrl.abort()
      abortCtrl = null
    }
    if (reconnectTimer) {
      clearTimeout(reconnectTimer)
      reconnectTimer = null
    }

    connectionStatus.value = 'connecting'

    abortCtrl = streamAgentEvents({
      onSnapshot(snapshots) {
        applySnapshot(snapshots)
        connectionStatus.value = 'connected'
        reconnectAttempt = 0
      },
      onAgentEvent(event) {
        handleAgentEvent(event)
        connectionStatus.value = 'connected'
        reconnectAttempt = 0
      },
      onHeartbeat() {
        connectionStatus.value = 'connected'
      },
      onError(_err) {
        connectionStatus.value = 'disconnected'
        abortCtrl = null
        scheduleReconnect()
      },
    })
  }

  function scheduleReconnect() {
    if (reconnectTimer) return
    const delay = Math.min(1000 * Math.pow(2, reconnectAttempt), 30000)
    reconnectAttempt++
    reconnectTimer = setTimeout(() => {
      reconnectTimer = null
      connectSSE()
    }, delay)
  }

  function disconnectSSE() {
    if (abortCtrl) {
      abortCtrl.abort()
      abortCtrl = null
    }
    if (reconnectTimer) {
      clearTimeout(reconnectTimer)
      reconnectTimer = null
    }
    connectionStatus.value = 'disconnected'
  }

  async function fetchStatus() {
    try {
      const data = await getAgentStatus()
      applySnapshot(data.agents)
    } catch {
      // 静默失败，SSE 连接会自动恢复
    }
  }

  async function fetchPipeline() {
    try {
      pipeline.value = await getPipeline()
    } catch {
      // 静默失败
    }
  }

  function toggleMode() {
    mode.value = mode.value === 'realtime' ? 'overview' : 'realtime'
  }

  function togglePanel() {
    panelExpanded.value = !panelExpanded.value
  }

  // ===== 初始化 =====
  async function init() {
    await fetchPipeline()
    await fetchStatus()
    connectSSE()
  }

  function destroy() {
    disconnectSSE()
  }

  return {
    agents,
    events,
    connectionStatus,
    mode,
    panelExpanded,
    pipeline,
    activeCount,
    hasActiveAgents,
    agentsByGroup,
    stages,
    connectSSE,
    disconnectSSE,
    fetchStatus,
    fetchPipeline,
    toggleMode,
    togglePanel,
    init,
    destroy,
    handleAgentEvent,
  }
})
