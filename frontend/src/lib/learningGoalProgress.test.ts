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

describe("getLearningGoalProgress", () => {
  it("uses goal coverage and keeps optional candidates out of required progress", () => {
    const path = {
      id: 1,
      user_id: 1,
      course_id: 4,
      status: "active",
      nodes: [node("passed"), node("active")],
      chapters: [],
      candidate_nodes: [{ knowledge_node_id: "exam", name: "exam", category: "practice", order_index: 3, suggested_duration_minutes: 45, reason: "optional" }],
      path_version: 1,
      summary: "",
      created_at: null,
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
    } satisfies LearningPath;

    expect(getLearningGoalProgress(path)).toEqual({
      progressPercent: 50,
      requiredCompleted: 1,
      requiredTotal: 2,
      pendingRequired: 1,
      optionalCount: 1,
    });
  });

  it("falls back to path nodes when a legacy path has no goal coverage", () => {
    const path = {
      id: 2,
      user_id: 1,
      course_id: 4,
      status: "active",
      nodes: [node("completed"), node("locked")],
      chapters: [],
      candidate_nodes: [],
      path_version: 1,
      summary: "",
      created_at: null,
      goal_id: null,
      goal_contract: null,
      goal_coverage: null,
    } satisfies LearningPath;

    expect(getLearningGoalProgress(path)).toMatchObject({
      progressPercent: 50,
      requiredCompleted: 1,
      requiredTotal: 2,
      pendingRequired: 1,
      optionalCount: 0,
    });
  });
});
