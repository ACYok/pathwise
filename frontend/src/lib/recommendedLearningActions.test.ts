import { describe, expect, it } from "vitest";
import type { CourseAssessmentResult } from "@/api/assessment";
import type { PathNode } from "@/api/path";
import { buildRecommendedLearningActions } from "./recommendedLearningActions";

function node(overrides: Partial<PathNode>): PathNode {
  const status = overrides.status || "active";
  return {
    id: overrides.id || 1,
    knowledge_node_id: overrides.knowledge_node_id || `node-${overrides.id || 1}`,
    knowledge_node_name: overrides.knowledge_node_name || "核心概念",
    category: overrides.category || "concept",
    description: overrides.description || "",
    chapter_name: overrides.chapter_name || "基础章节",
    order_index: overrides.order_index || 1,
    status,
    suggested_duration_minutes: overrides.suggested_duration_minutes || 30,
    node_source: overrides.node_source || "initial",
    depth: overrides.depth || "standard",
    adjustment_reason: overrides.adjustment_reason || null,
    personalization_strategy: overrides.personalization_strategy || "standard",
    resource_plan: overrides.resource_plan || ["doc"],
    task_profile: overrides.task_profile || {},
    skip_recommended: overrides.skip_recommended || false,
    priority_score: overrides.priority_score || 50,
    personalization_reason: overrides.personalization_reason || "",
    success_criteria: overrides.success_criteria || "",
    remediation_strategy: overrides.remediation_strategy || "",
    unlocked_at: overrides.unlocked_at || null,
    completed_at: overrides.completed_at || (status === "passed" ? "2026-06-25T08:00:00" : null),
    branch_id: overrides.branch_id || null,
  };
}

function assessment(weaknessAreas: string[]): CourseAssessmentResult {
  return {
    id: 1,
    overall_score: 62,
    dimension_scores: {},
    strength_areas: [],
    weakness_areas: weaknessAreas,
    recommendation: "",
    assessed_at: "2026-06-25T08:00:00",
  };
}

describe("recommended learning actions", () => {
  it("routes review, practice, and weakness actions to distinct suitable entries", () => {
    const recentWeakNode = node({
      id: 11,
      knowledge_node_id: "bayes-review",
      knowledge_node_name: "贝叶斯公式",
      order_index: 2,
      status: "passed",
    });
    const currentPracticeNode = node({
      id: 12,
      knowledge_node_id: "decision-tree",
      knowledge_node_name: "决策树分类",
      order_index: 3,
      status: "active",
    });

    const actions = buildRecommendedLearningActions({
      courseId: 7,
      nodes: [
        node({ id: 10, knowledge_node_name: "线性回归", order_index: 1, status: "passed" }),
        recentWeakNode,
        currentPracticeNode,
      ],
      assessment: assessment(["贝叶斯"]),
    });

    expect(actions.map((action) => action.kind)).toEqual(["review", "practice", "weakness"]);
    expect(actions[0].node?.id).toBe(recentWeakNode.id);
    expect(actions[0].location).toEqual({ path: "/learning/7/node/11", query: { mode: "review" } });
    expect(actions[1].node?.id).toBe(currentPracticeNode.id);
    expect(actions[1].location).toEqual({ path: "/learning/7/node/12", query: { stage: "practice" } });
    expect(actions[2].node?.id).toBe(currentPracticeNode.id);
    expect(actions[2].location).toEqual({
      path: "/learning/7/node/12",
      query: { stage: "assessment", focus: "weakness", weakness: "贝叶斯" },
    });
  });

  it("falls back to the latest completed node for read-only weakness review after a path is complete", () => {
    const latestCompleted = node({
      id: 21,
      knowledge_node_name: "数组与链表",
      order_index: 8,
      status: "completed",
      completed_at: "2026-06-25T09:30:00",
    });

    const actions = buildRecommendedLearningActions({
      courseId: 3,
      nodes: [
        node({ id: 20, knowledge_node_name: "基础语法", order_index: 7, status: "passed" }),
        latestCompleted,
        node({ id: 22, knowledge_node_name: "排序算法", order_index: 9, status: "locked" }),
      ],
      assessment: assessment(["链表"]),
    });

    expect(actions[0].node?.id).toBe(latestCompleted.id);
    expect(actions[1].node?.id).toBe(latestCompleted.id);
    expect(actions[2].node?.id).toBe(latestCompleted.id);
    expect(actions[2].location).toEqual({
      path: "/learning/3/node/21",
      query: { mode: "review", focus: "weakness", weakness: "链表" },
    });
  });
});
