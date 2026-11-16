import type { LocationQueryRaw } from "vue-router";
import type { PathNode } from "@/api/path";

const completedStatuses = new Set(["passed", "completed", "branch_passed"]);

export interface NodeStudyLocation {
  path: string;
  query?: LocationQueryRaw;
}

export type NodeStudyStage = "concept" | "classroom" | "practice" | "assessment";

export interface NodeStudyLocationOptions {
  stage?: NodeStudyStage;
  focus?: string;
  weakness?: string;
}

export function isCompletedLearningNode(node: Pick<PathNode, "status"> | null | undefined): boolean {
  return Boolean(node && completedStatuses.has(node.status));
}

export function isLockedLearningNode(node: Pick<PathNode, "status"> | null | undefined): boolean {
  return Boolean(node && node.status === "locked");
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
  options: NodeStudyLocationOptions = {},
): NodeStudyLocation {
  const location: NodeStudyLocation = {
    path: `/learning/${courseId}/node/${node.id}`,
  };
  const query: LocationQueryRaw = {};

  if (isCompletedLearningNode(node)) {
    query.mode = "review";
  } else if (node.status === "branching") {
    query.branch = "1";
  }

  if (!isCompletedLearningNode(node) && options.stage) {
    query.stage = options.stage;
  }
  if (options.focus) {
    query.focus = options.focus;
  }
  if (options.weakness) {
    query.weakness = options.weakness;
  }

  if (Object.keys(query).length) {
    location.query = query;
  }

  return location;
}
