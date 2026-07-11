import { describe, expect, it } from "vitest";
import type { LearningPath, PathNode } from "@/api/path";
import { getLearningGoalProgress } from "./learningGoalProgress";

function node(status: string): PathNode {
  return {
    id: 1,
    knowledge_node_id: status,
    knowledge_node_name: status,
    category: "concept",
    description: "",
    chapter_name: "chapter",
    order_index: 1,
    status,
    suggested_duration_minutes: 30,
    node_source: "initial",
    depth: "standard",
    adjustment_reason: null,
    personalization_strategy: "standard",
    resource_plan: [],
    task_profile: {},
    skip_recommended: false,
    priority_score: 0,
    personalization_reason: "",
    success_criteria: "",
    remediation_strategy: "",
    unlocked_at: null,
    completed_at: null,
    branch_id: null,
  };
}

function path(overrides: Partial<LearningPath>): LearningPath {
  return {
    id: 1,
    user_id: 1,
    course_id: 4,
    status: "active",
    nodes: [],
    chapters: [],
    candidate_nodes: [],
    path_version: 1,
    summary: "",
    created_at: null,
    goal_id: null,
    goal_contract: null,
    goal_coverage: null,
    ...overrides,
  };
}

describe("getLearningGoalProgress", () => {
  it("uses goal coverage and keeps optional candidates out of required progress", () => {
    const learningPath = path({
      status: "active",
      nodes: [node("passed"), node("active")],
      candidate_nodes: [{ knowledge_node_id: "exam", name: "期末冲刺", category: "practice", order_index: 3, suggested_duration_minutes: 45, reason: "optional" }],
      goal_id: 7,
      goal_contract: {
        goal_id: 7,
        goal_text: "finish project",
        target_node_ids: ["active"],
        required_node_ids: ["passed", "active"],
        optional_node_ids: ["exam"],
        evidence: "pass target nodes",
        completion_threshold: 1,
      },
      goal_coverage: {
        required_completed_count: 1,
        required_total_count: 2,
        target_completed_count: 0,
        target_total_count: 1,
        coverage_percent: 50,
        goal_achieved: false,
      },
    });

    expect(getLearningGoalProgress(learningPath)).toEqual({
      progressPercent: 50,
      requiredCompleted: 1,
      requiredTotal: 2,
      pendingRequired: 1,
      optionalCount: 1,
      goalAchieved: false,
      goalText: "finish project",
      thresholdPercent: 100,
      thresholdMet: false,
      fullyCompleted: false,
      remainingRequiredCount: 1,
      completionDecision: "pending",
      needsCompletionDecision: false,
      hasGoalContract: true,
      optionalNodeNames: ["期末冲刺"],
    });
  });

  it("falls back to path nodes when a legacy path has no goal coverage", () => {
    const learningPath = path({
      status: "active",
      nodes: [node("completed"), node("locked")],
    });

    expect(getLearningGoalProgress(learningPath)).toMatchObject({
      progressPercent: 50,
      requiredCompleted: 1,
      requiredTotal: 2,
      pendingRequired: 1,
      optionalCount: 0,
      goalAchieved: false,
      optionalNodeNames: [],
      hasGoalContract: false,
    });
  });

  it("reports threshold-met progress separately from full completion", () => {
    const learningPath = path({
      status: "active",
      nodes: [node("passed"), node("passed"), node("active")],
      goal_completion_decision: "pending",
      goal_contract: {
        goal_id: 7,
        goal_text: "完成项目目标",
        target_node_ids: ["project"],
        required_node_ids: ["foundation", "project", "review"],
        optional_node_ids: [],
        evidence: "threshold test",
        completion_threshold: 0.66,
      },
      goal_coverage: {
        required_completed_count: 2,
        required_total_count: 3,
        target_completed_count: 1,
        target_total_count: 1,
        coverage_percent: 67,
        threshold_percent: 66,
        threshold_met: true,
        fully_completed: false,
        remaining_required_count: 1,
        completion_decision: "pending",
        goal_achieved: false,
      },
    });

    expect(getLearningGoalProgress(learningPath)).toMatchObject({
      progressPercent: 67,
      thresholdPercent: 66,
      thresholdMet: true,
      fullyCompleted: false,
      remainingRequiredCount: 1,
      needsCompletionDecision: true,
      goalAchieved: false,
      hasGoalContract: true,
    });
  });

  it("names optional nodes that are no longer required after the goal is achieved", () => {
    const optionalNode = node("locked");
    optionalNode.knowledge_node_id = "deep-dive";
    optionalNode.knowledge_node_name = "拓展项目";

    const learningPath = path({
      status: "completed",
      nodes: [node("passed"), optionalNode],
      candidate_nodes: [{ knowledge_node_id: "exam", name: "期末刷题", category: "practice", order_index: 3, suggested_duration_minutes: 45, reason: "optional" }],
      goal_contract: {
        goal_id: 7,
        goal_text: "完成项目入门目标",
        target_node_ids: ["passed"],
        required_node_ids: ["passed"],
        optional_node_ids: ["exam", "deep-dive"],
        evidence: "核心节点达标",
        completion_threshold: 1,
      },
      goal_coverage: {
        required_completed_count: 1,
        required_total_count: 1,
        target_completed_count: 1,
        target_total_count: 1,
        coverage_percent: 100,
        goal_achieved: true,
      },
    });

    expect(getLearningGoalProgress(learningPath)).toEqual({
      progressPercent: 100,
      requiredCompleted: 1,
      requiredTotal: 1,
      pendingRequired: 0,
      optionalCount: 2,
      goalAchieved: true,
      thresholdPercent: 100,
      thresholdMet: true,
      fullyCompleted: true,
      remainingRequiredCount: 0,
      completionDecision: "pending",
      needsCompletionDecision: false,
      goalText: "完成项目入门目标",
      optionalNodeNames: ["期末刷题", "拓展项目"],
      hasGoalContract: true,
    });
  });
});
