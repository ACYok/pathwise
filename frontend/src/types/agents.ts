export interface AgentSnapshot {
  agent_id: string
  name: string
  description: string
  status: 'idle' | 'running' | 'done' | 'error'
  icon: string
  group: string
  pipeline_order: number
  step?: string
  percent?: number
  message?: string
  last_event_time?: number
  event_type?: string
}

export interface AgentEvent {
  agent_id: string
  name: string
  description?: string
  event_type: 'status_change' | 'progress'
  status: string
  step?: string
  percent?: number
  message?: string
  timestamp: number
}

export interface PipelineStage {
  id: string
  name: string
  color: string
  agents: string[]
}

export interface PipelineEdge {
  from: string
  to: string
  label: string
}

export interface PipelineDefinition {
  stages: PipelineStage[]
  edges: PipelineEdge[]
}

export interface AgentStatusResponse {
  agents: AgentSnapshot[]
}

export interface SSECallbacks {
  onSnapshot?: (agents: AgentSnapshot[]) => void
  onAgentEvent?: (event: AgentEvent) => void
  onHeartbeat?: () => void
  onError?: (error: string) => void
}
