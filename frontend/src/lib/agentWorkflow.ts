import type { AgentSnapshot } from '@/types/agents'

export type AgentNodeKind = 'executable' | 'orchestration'

export const EXECUTABLE_AGENT_IDS = new Set([
  'path_planner',
  'doc_generator',
  'quiz_generator',
  'mindmap_generator',
  'code_generator',
  'video_generator',
  'resource_quality_evaluator',
  'node_evaluator',
  'reinforcer',
  'path_adjuster',
  'course_assessor',
  'tutor',
])

const NODE_DISPLAY_NAMES: Record<string, string> = {
  knowledge_graph: '知识图谱服务阶段',
  profile_builder: '画像构建服务阶段',
}

export interface WorkflowItemMeta {
  label: string
  description: string
}

const TOOL_META: Record<string, WorkflowItemMeta> = {
  course_graph_loader: {
    label: '课程图谱读取器',
    description: '读取课程知识点、章节结构和知识点之间的连接关系。',
  },
  knowledge_node_indexer: {
    label: '知识点索引器',
    description: '把知识节点整理成可检索索引，方便后续规划快速定位。',
  },
  prerequisite_relation_reader: {
    label: '先修关系读取器',
    description: '读取“先学什么、后学什么”的依赖关系。',
  },
  profile_dialog_extractor: {
    label: '画像对话抽取器',
    description: '从画像采集对话中提取基础、目标、偏好等学习特征。',
  },
  profile_schema_writer: {
    label: '画像结构写入器',
    description: '把抽取到的信息写入统一的学生画像结构。',
  },
  feedback_profile_updater: {
    label: '反馈画像更新器',
    description: '根据学习反馈和评估结果更新学生画像。',
  },
  knowledge_graph_reader: {
    label: '知识图谱读取器',
    description: '读取当前课程图谱，供路径规划判断知识顺序。',
  },
  path_planning_policy: {
    label: '路径规划策略',
    description: '根据掌握度、目标和先修关系选择下一批学习节点。',
  },
  personalization_blueprint: {
    label: '个性化蓝图生成器',
    description: '把画像转成资源偏好、难度节奏和学习目标约束。',
  },
  llm_markdown_writer: {
    label: '讲解文档生成器',
    description: '调用大模型生成 Markdown 讲解内容。',
  },
  knowledge_retriever: {
    label: '知识检索器',
    description: '从课程资料中检索生成资源所需的知识片段。',
  },
  markdown_renderer_contract: {
    label: 'Markdown 渲染约束',
    description: '保证生成内容符合前端 Markdown 展示格式。',
  },
  llm_quiz_builder: {
    label: '题目生成器',
    description: '调用大模型生成选择题、填空题或简答题。',
  },
  quiz_schema_parser: {
    label: '题目结构解析器',
    description: '把大模型输出解析成前端可展示和可判分的题目结构。',
  },
  difficulty_adapter: {
    label: '难度适配器',
    description: '根据学生画像和掌握度调整题目难度。',
  },
  llm_mindmap_builder: {
    label: '思维导图生成器',
    description: '调用大模型生成知识结构大纲。',
  },
  markmap_outline_contract: {
    label: '导图结构约束',
    description: '保证导图输出能被 Markmap 正确渲染。',
  },
  llm_code_case_builder: {
    label: '代码案例生成器',
    description: '调用大模型生成可练习的 Python 代码示例。',
  },
  python_code_runner: {
    label: 'Python 运行检查器',
    description: '检查代码示例能否运行并辅助发现错误。',
  },
  safety_scanner: {
    label: '安全检查器',
    description: '过滤危险代码或不适合直接执行的内容。',
  },
  llm_storyboard_builder: {
    label: '视频脚本生成器',
    description: '生成教学视频的分镜、讲解词和结构。',
  },
  remotion_renderer: {
    label: '视频渲染器',
    description: '把脚本交给 Remotion 模板生成教学视频。',
  },
  video_metadata_normalizer: {
    label: '视频元数据整理器',
    description: '整理视频地址、时长和资源关联信息。',
  },
  external_llm_evaluator: {
    label: '外部质检模型',
    description: '调用独立评估模型，对生成资源进行二次审查。',
  },
  quality_rubric: {
    label: '质量评分量表',
    description: '按事实依据、知识匹配、个性化、格式规范和学习价值进行评分。',
  },
  hallucination_risk_checker: {
    label: '幻觉风险审查器',
    description: '检查资源内容是否存在缺少教材依据、概念偏差或不可靠表述。',
  },
  llm_learning_evaluator: {
    label: '学习效果评估器',
    description: '综合作答、练习和学习行为评估节点掌握情况。',
  },
  quiz_result_analyzer: {
    label: '题目结果分析器',
    description: '分析题目正确率、错因和薄弱知识点。',
  },
  code_practice_analyzer: {
    label: '代码练习分析器',
    description: '分析代码练习提交情况和常见错误。',
  },
  weakness_analyzer: {
    label: '薄弱点分析器',
    description: '根据评估结果定位需要补强的知识点。',
  },
  branch_content_generator: {
    label: '补强分支生成器',
    description: '为薄弱点生成新的补强学习内容。',
  },
  remediation_resource_selector: {
    label: '补强资源选择器',
    description: '为补强分支选择文档、题目、导图等资源类型。',
  },
  path_adjuster_llm: {
    label: '路径调整模型',
    description: '根据评估结果推理后续路径调整方案。',
  },
  rl_adjustment_policy: {
    label: '强化调整策略',
    description: '用学习反馈策略决定是否加练、跳转或重排节点。',
  },
  path_version_writer: {
    label: '路径版本写入器',
    description: '保存调整后的学习路径版本。',
  },
  course_assessment_llm: {
    label: '课程综合评估模型',
    description: '生成课程阶段性学习总结和建议。',
  },
  timeline_aggregator: {
    label: '学习时间线聚合器',
    description: '汇总课程学习、评估和反馈记录。',
  },
  competency_rubric: {
    label: '能力评价量表',
    description: '按能力维度组织课程评估结论。',
  },
  rag_retriever: {
    label: 'RAG 检索器',
    description: '检索课程资料和当前学习上下文。',
  },
  llm_tutor: {
    label: '辅导问答模型',
    description: '生成面向学生问题的流式辅导回答。',
  },
  conversation_context_builder: {
    label: '对话上下文构建器',
    description: '把历史对话、当前节点和画像组合成提问上下文。',
  },
}

const MEMORY_META: Record<string, WorkflowItemMeta> = {
  course_knowledge_graph: {
    label: '课程知识图谱',
    description: '课程知识点和关系数据。',
  },
  material_chunks: {
    label: '课程资料片段',
    description: '从课程材料切分出的可检索内容。',
  },
  knowledge_node_cache: {
    label: '知识节点缓存',
    description: '已整理的知识点索引和结构缓存。',
  },
  student_profile: {
    label: '学生画像',
    description: '学习基础、目标、偏好和薄弱点等个性化信息。',
  },
  profile_versions: {
    label: '画像版本',
    description: '学生画像的历史变更记录。',
  },
  feedback_events: {
    label: '反馈事件',
    description: '学习过程中的反馈、评价和互动记录。',
  },
  learning_path: {
    label: '学习路径',
    description: '当前课程的个性化学习节点顺序。',
  },
  candidate_nodes: {
    label: '候选学习节点',
    description: '可被推荐或替换进路径的知识节点。',
  },
  mastery_map: {
    label: '掌握度地图',
    description: '各知识点的掌握程度和学习状态。',
  },
  resource_generation_history: {
    label: '资源生成历史',
    description: '已生成学习资源、生成参数和结果记录。',
  },
  node_resource_plan: {
    label: '节点资源计划',
    description: '每个学习节点需要生成哪些资源类型。',
  },
  assessment_attempts: {
    label: '答题记录',
    description: '学生在题库资源中的作答尝试。',
  },
  knowledge_structure: {
    label: '知识结构',
    description: '用于导图和讲解组织的知识层级。',
  },
  code_practice_history: {
    label: '代码练习历史',
    description: '代码练习提交、运行和反馈记录。',
  },
  video_specs: {
    label: '视频规格',
    description: '视频模板、分镜和渲染参数。',
  },
  quality_evaluation_reports: {
    label: '质量评估报告',
    description: '资源质量评分、幻觉风险、缺失知识点和修改建议。',
  },
  assessment_history: {
    label: '评估历史',
    description: '节点评估、课程评估和历史分数。',
  },
  resource_learning_events: {
    label: '资源学习事件',
    description: '文档阅读、视频观看、题目练习等资源使用记录。',
  },
  learning_path_branches: {
    label: '路径补强分支',
    description: '因薄弱点产生的补强学习分支。',
  },
  weak_points: {
    label: '薄弱点',
    description: '评估后发现的待补强知识点。',
  },
  path_adjustment_logs: {
    label: '路径调整日志',
    description: '路径被调整的原因、前后变化和版本记录。',
  },
  course_assessments: {
    label: '课程评估记录',
    description: '课程级综合评价和阶段性结论。',
  },
  conversation_history: {
    label: '辅导对话历史',
    description: '学生与智能辅导的历史问答。',
  },
  current_learning_path: {
    label: '当前学习路径',
    description: '辅导时使用的当前节点和后续路径上下文。',
  },
}

export function agentNodeKind(agentId: string): AgentNodeKind {
  return EXECUTABLE_AGENT_IDS.has(agentId) ? 'executable' : 'orchestration'
}

export function nodeDisplayName(agentId: string, fallbackName: string): string {
  return NODE_DISPLAY_NAMES[agentId] || fallbackName
}

export function toolMeta(toolId: string): WorkflowItemMeta {
  return TOOL_META[toolId] || {
    label: toolId,
    description: '系统内部工具标识，当前暂无中文说明。',
  }
}

export function memoryMeta(memoryId: string): WorkflowItemMeta {
  return MEMORY_META[memoryId] || {
    label: memoryId,
    description: '系统内部记忆或数据源标识，当前暂无中文说明。',
  }
}

export function agentsForRun(
  agents: Map<string, AgentSnapshot>,
  runId: string
): Map<string, AgentSnapshot> {
  if (!runId) return agents

  const scoped = new Map<string, AgentSnapshot>()
  for (const [agentId, agent] of agents.entries()) {
    if (!agent.run_id || agent.run_id === runId) {
      scoped.set(agentId, agent)
      continue
    }

    scoped.set(agentId, {
      ...agent,
      status: 'idle',
      step: undefined,
      percent: undefined,
      message: undefined,
      event_type: undefined,
      run_id: undefined,
    })
  }
  return scoped
}
