export interface ZhijingClassroomSpec {
  brand?: {
    product_name?: string;
    engine?: string;
    adapter?: string;
  };
  course?: {
    id?: number;
    name?: string;
    description?: string;
  };
  knowledge_node: {
    id?: string;
    name: string;
  };
  student_profile?: {
    learning_goal?: string;
    cognitive_style?: string;
    resource_preference?: string;
    weak_points?: string[];
  };
  learning_context?: {
    personalization_strategy?: string;
    depth?: string;
    remediation_strategy?: string;
    success_criteria?: string;
  };
  classroom_strategy?: {
    must_focus_on?: string[];
  };
  resource_bundle?: {
    source_resource_ids?: number[];
    text?: string;
  };
}

export interface ZhijingGenerateClassroomInput {
  requirement: string;
  pdfContent: {
    text: string;
    images: string[];
  };
  enableWebSearch: boolean;
  enableImageGeneration: boolean;
  enableVideoGeneration: boolean;
  enableTTS: boolean;
  agentMode: 'generate';
}

function valueOrFallback(value: unknown, fallback: string): string {
  return typeof value === 'string' && value.trim() ? value.trim() : fallback;
}

function listOrFallback(values: string[] | undefined, fallback: string): string {
  const normalized = values?.map((item) => item.trim()).filter(Boolean) ?? [];
  return normalized.length ? normalized.join('、') : fallback;
}

export function buildZhijingGenerateClassroomInput(
  spec: ZhijingClassroomSpec,
): ZhijingGenerateClassroomInput {
  const productName = valueOrFallback(spec.brand?.product_name, '智径互动课堂');
  const courseName = valueOrFallback(spec.course?.name, '未命名课程');
  const courseDescription = valueOrFallback(spec.course?.description, '暂无课程描述');
  const knowledgeNodeName = valueOrFallback(spec.knowledge_node?.name, '未命名知识点');
  const learningGoal = valueOrFallback(spec.student_profile?.learning_goal, '完成本知识点学习');
  const cognitiveStyle = valueOrFallback(spec.student_profile?.cognitive_style, '未指定');
  const resourcePreference = valueOrFallback(spec.student_profile?.resource_preference, '未指定');
  const personalizationStrategy = valueOrFallback(
    spec.learning_context?.personalization_strategy,
    'standard',
  );
  const depth = valueOrFallback(spec.learning_context?.depth, 'standard');
  const focusWeakPoints = listOrFallback(
    spec.classroom_strategy?.must_focus_on ?? spec.student_profile?.weak_points,
    '暂无明确薄弱点',
  );
  const remediationStrategy = valueOrFallback(
    spec.learning_context?.remediation_strategy,
    '根据学生反馈动态补救',
  );
  const successCriteria = valueOrFallback(
    spec.learning_context?.success_criteria,
    '能够准确解释核心概念并完成课堂练习',
  );
  const sourceResourceIds = spec.resource_bundle?.source_resource_ids ?? [];
  const resourceText = valueOrFallback(spec.resource_bundle?.text, '暂无已发布学习资源正文');

  const baseContext = [
    '智径个性化课堂上下文',
    `课程：${courseName}`,
    `课程说明：${courseDescription}`,
    `知识点：${knowledgeNodeName}`,
    `学生目标：${learningGoal}`,
    `认知风格：${cognitiveStyle}`,
    `资源偏好：${resourcePreference}`,
    `个性化策略：${personalizationStrategy}`,
    `学习深度：${depth}`,
    `必须聚焦薄弱点：${focusWeakPoints}`,
    `补救策略：${remediationStrategy}`,
    `达成标准：${successCriteria}`,
    `source resource ids: ${sourceResourceIds.length ? sourceResourceIds.join(', ') : 'none'}`,
  ].join('\n');

  const requirement = [
    `${productName} - ${knowledgeNodeName}`,
    `课程：${courseName}`,
    `知识点：${knowledgeNodeName}`,
    `学生目标：${learningGoal}`,
    `认知风格：${cognitiveStyle}`,
    `资源偏好：${resourcePreference}`,
    `个性化策略：${personalizationStrategy}`,
    `学习深度：${depth}`,
    `必须聚焦薄弱点：${focusWeakPoints}`,
    `补救策略：${remediationStrategy}`,
    `达成标准：${successCriteria}`,
    '请生成中文多智能体课堂，包含教师、助教、互动提问、练习反馈与面向薄弱点的补救讲解。',
  ].join('\n');

  return {
    requirement,
    pdfContent: {
      text: `${baseContext}\n\n资源正文：\n${resourceText}`,
      images: [],
    },
    enableWebSearch: true,
    enableImageGeneration: false,
    enableVideoGeneration: false,
    enableTTS: false,
    agentMode: 'generate',
  };
}
