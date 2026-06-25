import type { LocationQueryRaw } from "vue-router";
import type { PathNode } from "@/api/path";

const completedStatuses = new Set(["passed", "completed", "branch_passed"]);

export interface NodeStudyLocation {
  path: string;
  query?: LocationQueryRaw;
}

export function isCompletedLearningNode(node: Pick<PathNode, "status"> | null | undefined): boolean {
  return Boolean(node && completedStatuses.has(node.status));
}

export function isReviewModeRequested(
  query: Record<string, unknown>,
  node: Pick<PathNode, "status"> | null | undefined,
): boolean {
  const mode = query.mode;
  const requested = Array.isArray(mode) ? mode.includes("review") : mode === "review";
  return requested && isCompletedLearningNode(node);
}

export function buildNodeStudyLocation(
  courseId: number,
  node: Pick<PathNode, "id" | "status">,
): NodeStudyLocation {
  const location: NodeStudyLocation = {
    path: `/learning/${courseId}/node/${node.id}`,
  };

  if (isCompletedLearningNode(node)) {
    location.query = { mode: "review" };
  } else if (node.status === "branching") {
    location.query = { branch: "1" };
  }

  return location;
}
