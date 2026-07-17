import { describe, expect, it } from 'vitest'

import type { AgentSnapshot } from '@/types/agents'
import {
  agentNodeKind,
  agentsForRun,
  memoryMeta,
  nodeDisplayName,
  toolMeta,
} from './agentWorkflow'

describe('agentWorkflow', () => {
  it('resets stale agent states from previous runs', () => {
    const agents = new Map<string, AgentSnapshot>([
      ['doc_generator', {
        agent_id: 'doc_generator',
        name: '文档生成Agent',
        description: '',
        status: 'done',
        icon: 'file-text',
        group: 'resource',
        pipeline_order: 2,
        run_id: 'old-run',
        message: 'old completed',
      }],
      ['quiz_generator', {
        agent_id: 'quiz_generator',
        name: '题库生成Agent',
        description: '',
        status: 'running',
        icon: 'form',
        group: 'resource',
        pipeline_order: 3,
        run_id: 'current-run',
        message: 'current running',
      }],
    ])

    const filtered = agentsForRun(agents, 'current-run')

    expect(filtered.get('doc_generator')?.status).toBe('idle')
    expect(filtered.get('doc_generator')?.message).toBeUndefined()
    expect(filtered.get('quiz_generator')?.status).toBe('running')
    expect(filtered.get('quiz_generator')?.message).toBe('current running')
  })

  it('separates executable agents from orchestration service stages', () => {
    expect(agentNodeKind('doc_generator')).toBe('executable')
    expect(agentNodeKind('path_planner')).toBe('executable')
    expect(agentNodeKind('resource_quality_evaluator')).toBe('executable')
    expect(agentNodeKind('knowledge_graph')).toBe('orchestration')
    expect(agentNodeKind('profile_builder')).toBe('orchestration')
  })

  it('explains internal node, tool, and memory identifiers in Chinese', () => {
    expect(nodeDisplayName('knowledge_graph', '知识图谱Agent')).toBe('知识图谱服务阶段')
    expect(toolMeta('course_graph_loader').label).toBe('课程图谱读取器')
    expect(toolMeta('course_graph_loader').description).toContain('知识点')
    expect(memoryMeta('resource_generation_history').label).toBe('资源生成历史')
    expect(memoryMeta('resource_generation_history').description).toContain('生成')
    expect(toolMeta('external_llm_evaluator').label).toBe('外部质检模型')
    expect(toolMeta('quality_rubric').description).toContain('评分')
    expect(toolMeta('hallucination_risk_checker').label).toBe('幻觉风险审查器')
    expect(memoryMeta('quality_evaluation_reports').label).toBe('质量评估报告')
  })
})
