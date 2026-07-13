import { describe, expect, it } from 'vitest';

import { buildZhijingGenerateClassroomInput, type ZhijingClassroomSpec } from '@/lib/server/zhijing-classroom-adapter';

function buildSpec(overrides: Partial<ZhijingClassroomSpec> = {}): ZhijingClassroomSpec {
  return {
    brand: {
      product_name: '智径互动课堂',
      engine: 'OpenMAIC',
      adapter: 'zhijing-openmaic-v1',
    },
    course: {
      id: 2,
      name: '机器学习',
      description: '回归、分类与模型评估',
    },
    knowledge_node: {
      id: 'linear-regression',
      name: '线性回归',
    },
    student_profile: {
      learning_goal: '能独立解释线性回归并完成实验',
      cognitive_style: '案例驱动',
      resource_preference: '视频+练习',
      weak_points: ['损失函数', '梯度下降'],
    },
    learning_context: {
      personalization_strategy: 'remedial',
      depth: 'deep',
      remediation_strategy: '先用可视化演示损失函数，再给小题巩固',
      success_criteria: '能够写出 MSE 并解释参数更新',
    },
    classroom_strategy: {
      must_focus_on: ['损失函数', '梯度下降'],
    },
    resource_bundle: {
      source_resource_ids: [101, 102],
      text: '线性回归讲义：MSE 是常用损失函数。\n线性回归测验：MSE 的作用是什么？',
    },
    ...overrides,
  };
}

describe('buildZhijingGenerateClassroomInput', () => {
  it('builds a Chinese multi-agent classroom requirement from personalization context', () => {
    const input = buildZhijingGenerateClassroomInput(buildSpec());

    expect(input.requirement).toContain('智径互动课堂 - 线性回归');
    expect(input.requirement).toContain('课程：机器学习');
    expect(input.requirement).toContain('知识点：线性回归');
    expect(input.requirement).toContain('学生目标：能独立解释线性回归并完成实验');
    expect(input.requirement).toContain('认知风格：案例驱动');
    expect(input.requirement).toContain('资源偏好：视频+练习');
    expect(input.requirement).toContain('个性化策略：remedial');
    expect(input.requirement).toContain('学习深度：deep');
    expect(input.requirement).toContain('必须聚焦薄弱点：损失函数、梯度下降');
    expect(input.requirement).toContain('补救策略：先用可视化演示损失函数，再给小题巩固');
    expect(input.requirement).toContain('达成标准：能够写出 MSE 并解释参数更新');
    expect(input.requirement).toContain('中文多智能体课堂');
    expect(input.enableWebSearch).toBe(true);
    expect(input.enableImageGeneration).toBe(false);
    expect(input.enableVideoGeneration).toBe(false);
    expect(input.enableTTS).toBe(false);
    expect(input.agentMode).toBe('generate');
  });

  it('passes source resource ids and resource text through pdfContent', () => {
    const input = buildZhijingGenerateClassroomInput(buildSpec());

    expect(input.pdfContent?.text).toContain('智径个性化课堂上下文');
    expect(input.pdfContent?.text).toContain('source resource ids: 101, 102');
    expect(input.pdfContent?.text).toContain('线性回归讲义：MSE 是常用损失函数');
    expect(input.pdfContent?.images).toEqual([]);
  });

  it('uses a base context fallback when no resource text exists', () => {
    const input = buildZhijingGenerateClassroomInput(
      buildSpec({
        resource_bundle: {
          source_resource_ids: [],
          text: '',
        },
      }),
    );

    expect(input.pdfContent?.text).toContain('智径个性化课堂上下文');
    expect(input.pdfContent?.text).toContain('课程：机器学习');
    expect(input.pdfContent?.text).toContain('知识点：线性回归');
    expect(input.pdfContent?.text).toContain('暂无已发布学习资源正文');
  });
});
