import { describe, expect, it } from "vitest";
import { buildAssessmentHistoryNodeLocation, filterAssessmentHistoryItems, summarizeAssessmentStatus } from "./assessmentHistory";
import type { AssessmentHistoryItem } from "@/api/assessment";

function item(overrides: Partial<AssessmentHistoryItem>): AssessmentHistoryItem {
  return {
    id: overrides.id || "event-1",
    kind: overrides.kind || "node",
    event_type: overrides.event_type || "node_passed",
    title: overrides.title || "Process Scheduling",
    score: overrides.score ?? 80,
    passed: overrides.passed ?? true,
    status_label: overrides.status_label || "Passed",
    attempt_label: overrides.attempt_label || "Node assessment",
    node_id: overrides.node_id ?? 1,
    course_id: overrides.course_id ?? 7,
    dimension_scores: overrides.dimension_scores || {},
    strength_areas: overrides.strength_areas || [],
    weak_points: overrides.weak_points || [],
    recommendation: overrides.recommendation || "",
    assessed_at: overrides.assessed_at || "2026-06-26T09:00:00",
  };
}

describe("assessment history helpers", () => {
  it("filters by result status and keyword across titles and weak points", () => {
    const items = [
      item({ id: "event-1", title: "Process Scheduling", weak_points: ["CPU timer"], passed: true }),
      item({ id: "event-2", title: "Deadlock", weak_points: ["Resource wait"], passed: false }),
      item({ id: "course-1", kind: "course", title: "Operating Systems comprehensive assessment", passed: true }),
    ];

    expect(filterAssessmentHistoryItems(items, { status: "reinforcement", keyword: "resource" }).map((entry) => entry.id)).toEqual(["event-2"]);
    expect(filterAssessmentHistoryItems(items, { status: "passed", keyword: "systems" }).map((entry) => entry.id)).toEqual(["course-1"]);
  });

  it("summarizes empty and non-empty history states for page metrics", () => {
    expect(summarizeAssessmentStatus({ total_count: 0, average_score: null, passed_count: 0, reinforcement_count: 0, latest_score: null, latest_assessed_at: null, weakest_points: [] })).toBe("暂无评估记录");
    expect(summarizeAssessmentStatus({ total_count: 3, average_score: 77, passed_count: 2, reinforcement_count: 1, latest_score: 82, latest_assessed_at: "2026-06-26T09:00:00", weakest_points: ["CPU timer"] })).toBe("3 次评估 · 平均 77 分");
  });

  it("uses the current path node status when routing from history", () => {
    const currentBranchNode = { id: 309, status: "branching" } as any;

    expect(buildAssessmentHistoryNodeLocation(4, item({ kind: "branch", node_id: 309, event_type: "branch_reinforced", passed: false }), currentBranchNode)).toEqual({
      path: "/learning/4/node/309",
      query: { branch: "1" },
    });
  });

  it("routes passed current path nodes to review even when the selected history entry was reinforcement", () => {
    const currentPassedNode = { id: 309, status: "passed" } as any;

    expect(buildAssessmentHistoryNodeLocation(4, item({ kind: "branch", node_id: 309, event_type: "branch_reinforced", passed: false }), currentPassedNode)).toEqual({
      path: "/learning/4/node/309",
      query: { mode: "review" },
    });
  });

  it("falls back to history result only when the node is absent from the current path", () => {
    expect(buildAssessmentHistoryNodeLocation(4, item({ kind: "node", node_id: 309, event_type: "node_passed", passed: true }))).toEqual({
      path: "/learning/4/node/309",
      query: { mode: "review" },
    });

    expect(buildAssessmentHistoryNodeLocation(4, item({ kind: "branch", node_id: 309, event_type: "branch_reinforced", passed: false }))).toEqual({
      path: "/learning/4/node/309",
    });
  });
});
