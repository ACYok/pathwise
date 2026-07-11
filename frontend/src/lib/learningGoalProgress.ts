import type { CandidateNode, LearningPath, PathNode } from "@/api/path";
import { isCompletedLearningNode } from "./learningNodeMode";

export interface LearningGoalProgressSummary {
  progressPercent: number;
  requiredCompleted: number;
  requiredTotal: number;
  pendingRequired: number;
  optionalCount: number;
  goalAchieved: boolean;
  goalText?: string;
  optionalNodeNames: string[];
  thresholdPercent: number;
  thresholdMet: boolean;
  fullyCompleted: boolean;
  remainingRequiredCount: number;
  completionDecision: string;
  needsCompletionDecision: boolean;
  hasGoalContract: boolean;
}

const emptyProgress: LearningGoalProgressSummary = {
  progressPercent: 0,
  requiredCompleted: 0,
  requiredTotal: 0,
  pendingRequired: 0,
  optionalCount: 0,
  goalAchieved: false,
  optionalNodeNames: [],
  thresholdPercent: 100,
  thresholdMet: false,
  fullyCompleted: false,
  remainingRequiredCount: 0,
  completionDecision: "pending",
  needsCompletionDecision: false,
  hasGoalContract: false,
};

function candidateName(candidate: CandidateNode): string {
  return candidate.name || candidate.knowledge_node_id;
}

function pathNodeName(node: PathNode): string {
  return node.task_profile?.task_title || node.knowledge_node_name || node.knowledge_node_id;
}

function getOptionalNodeNames(path: LearningPath): string[] {
  const optionalIds = path.goal_contract?.optional_node_ids?.length
    ? path.goal_contract.optional_node_ids
    : (path.candidate_nodes || []).map((node) => node.knowledge_node_id);
  if (!optionalIds.length) return [];

  const nameById = new Map<string, string>();
  path.nodes.forEach((node) => nameById.set(node.knowledge_node_id, pathNodeName(node)));
  (path.candidate_nodes || []).forEach((node) => nameById.set(node.knowledge_node_id, candidateName(node)));

  return optionalIds.map((id) => nameById.get(id) || id);
}

export function getLearningGoalProgress(path: LearningPath | null | undefined): LearningGoalProgressSummary {
  if (!path) return emptyProgress;

  const completedPathNodes = path.nodes.filter((node) => isCompletedLearningNode(node)).length;
  const hasGoalContract = Boolean(path.goal_contract?.required_node_ids?.length);
  const hasGoalCoverage = hasGoalContract && Boolean(path.goal_coverage);
  const requiredTotal = hasGoalCoverage
    ? path.goal_coverage?.required_total_count ?? 0
    : path.nodes.length;
  const requiredCompleted = hasGoalCoverage
    ? path.goal_coverage?.required_completed_count ?? 0
    : completedPathNodes;
  const progressPercent = hasGoalCoverage
    ? path.goal_coverage?.coverage_percent ?? 0
    : requiredTotal > 0
      ? Math.round((requiredCompleted / requiredTotal) * 100)
      : 0;
  const optionalNodeNames = getOptionalNodeNames(path);
  const optionalCount = path.goal_contract?.optional_node_ids?.length ?? path.candidate_nodes?.length ?? 0;
  const thresholdPercent = hasGoalContract
    ? path.goal_coverage?.threshold_percent ?? Math.round((path.goal_contract?.completion_threshold ?? 1) * 100)
    : 100;
  const thresholdMet = hasGoalContract
    ? path.goal_coverage?.threshold_met ?? (requiredTotal > 0 && progressPercent >= thresholdPercent)
    : false;
  const fullyCompleted = hasGoalContract
    ? path.goal_coverage?.fully_completed ?? (requiredTotal > 0 && requiredCompleted >= requiredTotal)
    : requiredTotal > 0 && requiredCompleted >= requiredTotal;
  const remainingRequiredCount = hasGoalContract
    ? path.goal_coverage?.remaining_required_count ?? Math.max(0, requiredTotal - requiredCompleted)
    : 0;
  const completionDecision = hasGoalContract
    ? path.goal_coverage?.completion_decision || path.goal_completion_decision || "pending"
    : "pending";
  const needsCompletionDecision = hasGoalContract && thresholdMet && !fullyCompleted && completionDecision === "pending";

  return {
    progressPercent,
    requiredCompleted,
    requiredTotal,
    pendingRequired: Math.max(0, requiredTotal - requiredCompleted),
    optionalCount,
    goalAchieved: Boolean(path.goal_coverage?.goal_achieved),
    goalText: path.goal_contract?.goal_text || undefined,
    optionalNodeNames,
    thresholdPercent,
    thresholdMet,
    fullyCompleted,
    remainingRequiredCount,
    completionDecision,
    needsCompletionDecision,
    hasGoalContract,
  };
}
