import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'

import { getPipeline, startAgentOrchestration } from './agents'

describe('agents api', () => {
  const originalFetch = globalThis.fetch
  const storage = new Map<string, string>()

  beforeEach(() => {
    storage.clear()
    vi.stubGlobal('localStorage', {
      getItem: (key: string) => storage.get(key) ?? null,
      setItem: (key: string, value: string) => storage.set(key, value),
      removeItem: (key: string) => storage.delete(key),
      clear: () => storage.clear(),
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
    globalThis.fetch = originalFetch
  })

  it('fetches pipeline with agent tools, memory, and message protocol', async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      json: async () => ({
        code: 0,
        data: {
          stages: [],
          edges: [],
          agents: [
            {
              agent_id: 'doc_generator',
              name: '文档生成Agent',
              tools: ['llm_markdown_writer'],
              memory: ['resource_generation_history'],
            },
          ],
          message_protocol: {
            shared_state: 'SupervisorState',
            messages: ['AgentCommand'],
          },
        },
      }),
    } as Response)

    const pipeline = await getPipeline()

    expect(pipeline.agents[0].tools).toContain('llm_markdown_writer')
    expect(pipeline.message_protocol.messages).toContain('AgentCommand')
  })

  it('starts a LangGraph orchestration workflow', async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      json: async () => ({
        code: 0,
        data: {
          run_id: 'agent-run-1',
          status: 'completed',
          trace: [{ stage: 'knowledge_graph', status: 'completed' }],
          agent_results: {},
          message_protocol: { shared_state: 'SupervisorState', messages: ['AgentCommand'] },
        },
      }),
    } as Response)

    const result = await startAgentOrchestration({
      run_id: 'agent-run-client',
      course_id: 4,
      task_type: 'build_knowledge_graph',
      resource_limit: 2,
    })

    expect(globalThis.fetch).toHaveBeenCalledWith(
      '/api/agents/orchestrations',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({
          run_id: 'agent-run-client',
          course_id: 4,
          task_type: 'build_knowledge_graph',
          resource_limit: 2,
        }),
      })
    )
    expect(result.run_id).toBe('agent-run-1')
    expect(result.trace[0].stage).toBe('knowledge_graph')
  })
})
