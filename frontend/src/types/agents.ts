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
  tools?: string[]
  memory?: string[]
  run_id?: string
}

export interface AgentEvent {
  run_id?: string
  agent_id: string
  name?: string
  description?: string
  event_type: 'status_change' | 'progress' | 'supervisor_stage'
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
  agents: AgentSnapshot[]
  message_protocol: MessageProtocol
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

export interface MessageProtocol {
  shared_state: string
  transport?: string
  messages: string[]
  handoff_fields?: string[]
  event_fields?: string[]
}

export interface AgentOrchestrationRequest {
  run_id?: string
  course_id: number
  task_type: string
  goal_id?: number | null
  path_id?: number | null
  node_id?: number | null
  branch_id?: number | null
  question?: string | null
  resource_limit?: number
  assessment_mode?: string | null
}

export interface OrchestrationTraceItem {
  stage: string
  agent_id: string
  status: string
  summary?: string
}

export interface AgentOrchestrationResult {
  run_id: string
  status: string
  error_info?: string | null
  trace: OrchestrationTraceItem[]
  agent_results: Record<string, Record<string, unknown>>
  message_protocol: MessageProtocol
}
