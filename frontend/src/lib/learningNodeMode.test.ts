import { describe, expect, it } from "vitest";
import { buildNodeStudyLocation, isCompletedLearningNode, isLockedLearningNode, isReviewModeRequested } from "./learningNodeMode";
import type { PathNode } from "@/api/path";

function node(status: string): PathNode {
  return {
    id: 12,
    knowledge_node_id: "linear-regression",
    knowledge_node_name: "Linear Regression",
    category: "concept",
    description: "",
    chapter_name: "Basics",
    order_index: 0,
    status,
    suggested_duration_minutes: 30,
    node_source: "initial",
    depth: "standard",
    adjustment_reason: null,
    personalization_strategy: "standard",
    resource_plan: ["doc"],
    task_profile: {},
    skip_recommended: false,
    priority_score: 50,
    personalization_reason: "",
    success_criteria: "",
    remediation_strategy: "",
    unlocked_at: null,
    completed_at: status === "passed" ? "2026-06-25T00:00:00" : null,
    branch_id: null,
  };
}

describe("learning node mode", () => {
  it("routes completed nodes into read-only review mode", () => {
    expect(buildNodeStudyLocation(7, node("passed"))).toEqual({
      path: "/learning/7/node/12",
      query: { mode: "review" },
    });
  });

  it("keeps active nodes in normal study mode", () => {
    expect(buildNodeStudyLocation(7, node("active"))).toEqual({
      path: "/learning/7/node/12",
      query: undefined,
    });
  });

  it("keeps branching nodes in reinforcement study mode", () => {
    const branching = node("branching");
    branching.branch_id = 44;

    expect(buildNodeStudyLocation(7, branching)).toEqual({
      path: "/learning/7/node/12",
      query: { branch: "1" },
    });
  });

  it("only treats finished node statuses as completed", () => {
    expect(isCompletedLearningNode(node("completed"))).toBe(true);
    expect(isCompletedLearningNode(node("branch_passed"))).toBe(true);
    expect(isCompletedLearningNode(node("active"))).toBe(false);
    expect(isCompletedLearningNode(node("locked"))).toBe(false);
  });

  it("blocks entry into locked nodes", () => {
    expect(isLockedLearningNode(node("locked"))).toBe(true);
    expect(isLockedLearningNode(node("active"))).toBe(false);
    expect(isLockedLearningNode(node("branching"))).toBe(false);
    expect(isLockedLearningNode(node("passed"))).toBe(false);
    expect(isLockedLearningNode(null)).toBe(false);
  });

  it("requires both the review query and a completed node", () => {
    expect(isReviewModeRequested({ mode: "review" }, node("passed"))).toBe(true);
    expect(isReviewModeRequested({ mode: "review" }, node("active"))).toBe(false);
    expect(isReviewModeRequested({}, node("passed"))).toBe(false);
  });
});
