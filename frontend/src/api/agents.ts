import type {
  AgentEvent,
  AgentOrchestrationRequest,
  AgentOrchestrationResult,
  AgentSnapshot,
  AgentStatusResponse,
  PipelineDefinition,
  SSECallbacks,
} from '@/types/agents'
import { authFetch } from './client'

/** 解析 SSE 文本事件为结构化对象 */
function parseSSEEvent(eventType: string, dataRaw: string): { event: string; data: unknown } | null {
  try {
    const data = JSON.parse(dataRaw)
    return { event: eventType, data }
  } catch {
    return { event: eventType, data: dataRaw }
  }
}

/**
 * SSE 流式连接：订阅 Agent 实时状态事件
 * 复用与 chat.ts 相同的 fetch + ReadableStream 模式
 */
export function streamAgentEvents(callbacks: SSECallbacks): AbortController {
  const controller = new AbortController()

  authFetch('/api/agents/stream', {
    method: 'GET',
    headers: {
      Accept: 'text/event-stream',
    },
    signal: controller.signal,
  })
    .then(async (response) => {
      if (!response.ok) {
        callbacks.onError?.(`HTTP ${response.status}`)
        return
      }

      const reader = response.body?.getReader()
      if (!reader) {
        callbacks.onError?.('无法读取响应流')
        return
      }

      const decoder = new TextDecoder()
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })

        // SSE 消息以 \n\n 分隔
        const parts = buffer.split('\n\n')
        buffer = parts.pop() || ''

        for (const part of parts) {
          if (!part.trim()) continue

          let eventType = ''
          let dataRaw = ''

          const lines = part.split('\n')
          for (const line of lines) {
            if (line.startsWith('event: ')) {
              eventType = line.slice(7).trim()
            } else if (line.startsWith('data: ')) {
              dataRaw = line.slice(6).trim()
            }
          }

          if (!dataRaw) continue

          const parsed = parseSSEEvent(eventType, dataRaw)
          if (!parsed) continue

          switch (parsed.event) {
            case 'snapshot':
              callbacks.onSnapshot?.(parsed.data as AgentSnapshot[])
              break
            case 'agent_event':
              callbacks.onAgentEvent?.(parsed.data as AgentEvent)
              break
            case 'heartbeat':
              callbacks.onHeartbeat?.()
              break
            case 'error':
              callbacks.onError?.(
                typeof parsed.data === 'object' && parsed.data && 'detail' in parsed.data
                  ? (parsed.data as { detail: string }).detail
                  : String(parsed.data)
              )
              break
          }
        }
      }
    })
    .catch((err) => {
      if (err.name !== 'AbortError') {
        callbacks.onError?.(err.message || '连接失败')
      }
    })

  return controller
}

/** REST 兜底：一次性获取所有 Agent 状态 */
export async function getAgentStatus(): Promise<AgentStatusResponse> {
  const res = await authFetch('/api/agents/status')
  const json = await res.json()
  if (json.code !== 0) {
    throw new Error(json.message || '获取 Agent 状态失败')
  }
  return json.data as AgentStatusResponse
}

/** 获取流水线拓扑定义 */
export async function getPipeline(): Promise<PipelineDefinition> {
  const res = await authFetch('/api/agents/pipeline')
  const json = await res.json()
  if (json.code !== 0) {
    throw new Error(json.message || '获取流水线定义失败')
  }
  return json.data as PipelineDefinition
}

/** 启动一次真实 LangGraph 多智能体编排 */
export async function startAgentOrchestration(
  payload: AgentOrchestrationRequest
): Promise<AgentOrchestrationResult> {
  const res = await authFetch('/api/agents/orchestrations', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(payload),
  })
  const json = await res.json()
  if (json.code !== 0) {
    throw new Error(json.message || '启动多智能体编排失败')
  }
  return json.data as AgentOrchestrationResult
}
