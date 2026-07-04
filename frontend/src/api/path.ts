import client from "./client";
import type { ApiResponse } from "@/types/auth";
import type { ResourceFilterResult } from "@/lib/plannedResources";

export interface LearningTaskProfile {
  task_type?: string;
  task_title?: string;
  required?: boolean;
  learning_depth?: string;
  resource_plan?: string[];
  primary_resource?: string;
  skip_condition?: string;
  entry_criteria?: string;
  action_steps?: string[];
  completion_gate?: {
    type?: string;
    min_score?: number;
    evidence?: string;
  };
  failure_policy?: {
    creates_branch?: boolean;
    next_action?: string;
    resource_types?: string[];
  };
  adaptation_rule?: string;
  resource_filter?: ResourceFilterResult;
}

export interface PathNode {
  id: number;
  knowledge_node_id: string;
  knowledge_node_name: string;
  category: string;
  description: string;
  chapter_name: string;           // 所属章节
  order_index: number;
  status: string;
  suggested_duration_minutes: number;
  node_source: string;  // initial / adjusted / reinforced
  depth: string;        // basic / standard / deep
  adjustment_reason: string | null;
  personalization_strategy: string;
  resource_plan: string[];
  task_profile: LearningTaskProfile;
  skip_recommended: boolean;
  priority_score: number;
  personalization_reason: string;
  success_criteria: string;
  remediation_strategy: string;
  unlocked_at: string | null;
  completed_at: string | null;
  branch_id: number | null;
}

export interface ChapterGroup {
  chapter_name: string;
  chapter_order: number;
  nodes: PathNode[];
  completed_count: number;
  total_count: number;
}

export interface CandidateNode {
  knowledge_node_id: string;
  name: string;
  category: string;
  order_index: number;
  suggested_duration_minutes: number;
  reason: string;
  personalization_strategy?: string;
  resource_plan?: string[];
  task_profile?: LearningTaskProfile;
  skip_recommended?: boolean;
  priority_score?: number;
  personalization_reason?: string;
  success_criteria?: string;
  remediation_strategy?: string;
}

export interface GoalContract {
  goal_id: number | null;
  goal_text: string;
  target_node_ids: string[];
  required_node_ids: string[];
  optional_node_ids: string[];
  evidence: string;
  completion_threshold: number;
}

export interface GoalCoverage {
  required_completed_count: number;
  required_total_count: number;
  target_completed_count: number;
  target_total_count: number;
  coverage_percent: number;
  threshold_percent?: number;
  threshold_met?: boolean;
  fully_completed?: boolean;
  remaining_required_count?: number;
  completion_decision?: "pending" | "continue_to_full" | "finish_at_threshold" | string;
  goal_achieved: boolean;
}
export interface LearningPath {
  id: number;
  user_id: number;
  course_id: number;
  status: string;
  nodes: PathNode[];
  chapters: ChapterGroup[];        // 章节分组
  candidate_nodes: CandidateNode[];
  goal_id?: number | null;
  goal_contract?: GoalContract | null;
  goal_coverage?: GoalCoverage | null;
  goal_completion_decision?: "pending" | "continue_to_full" | "finish_at_threshold" | string;
  path_version: number;
  summary: string;
  created_at: string | null;
}

export interface CourseProgress {
  course_id: number;
  current_node_id: number | null;
  completed_nodes_count: number;
  total_nodes_count: number;
  status: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface BranchContent {
  branch_id: number;
  node_name: string;
  round: number;
  content: string;
  resource_id: number;
  cached: boolean;
}

export interface PathAdjustmentItem {
  action: string;       // skip / insert / reorder / deepen / compress
  target_node_id: string;
  before_node_id: string | null;
  depth: string;
  reason: string;
}

export interface PathAdjustment {
  adjusted: boolean;
  reason?: string;
  adjustment?: PathAdjustment;
  path_version?: number;
  adjustments?: PathAdjustmentItem[];
  summary?: string;
  next_node_suggestion?: string;
  path?: LearningPath;
}

export interface PathAdjustmentLog {
  id: number;
  trigger_event: string;
  adjustments: PathAdjustmentItem[];
  summary: string;
  path_version: number;
  created_at: string | null;
}

export function planPath(courseId: number, goalId?: number | null) {
  return client.post<ApiResponse<LearningPath>>("/api/path/plan", {
    course_id: courseId,
    ...(goalId ? { goal_id: goalId } : {}),
  });
}

export function getCurrentPath(courseId: number) {
  return client.get<ApiResponse<LearningPath | null>>("/api/path/current", {
    params: { course_id: courseId },
  });
}

export function getPathDetail(pathId: number) {
  return client.get<ApiResponse<LearningPath>>(`/api/path/${pathId}`);
}

export function setGoalCompletionDecision(
  pathId: number,
  decision: "continue_to_full" | "finish_at_threshold",
) {
  return client.post<ApiResponse<LearningPath>>(`/api/path/${pathId}/goal-decision`, { decision });
}

export function completeNode(nodeId: number) {
  return client.post<ApiResponse<LearningPath>>(`/api/path/node/${nodeId}/complete`);
}

export function evaluateNode(nodeId: number, result: string) {
  return client.post<ApiResponse<LearningPath>>(`/api/path/node/${nodeId}/evaluate`, {
    result,
  });
}

export function evaluateBranch(branchId: number, result: string) {
  return client.post<ApiResponse<LearningPath>>(`/api/path/branch/${branchId}/evaluate`, {
    result,
  });
}

export function generateBranchContent(branchId: number) {
  return client.post<ApiResponse<BranchContent>>(`/api/path/branch/${branchId}/generate-content`);
}

export function adjustPath(pathId: number) {
  return client.post<ApiResponse<PathAdjustment>>("/api/path/adjust", null, {
    params: { path_id: pathId },
  });
}

export function getAdjustmentHistory(pathId: number) {
  return client.get<ApiResponse<PathAdjustmentLog[]>>(`/api/path/adjustments/${pathId}`);
}

export function getCourseProgress(courseId: number) {
  return client.get<ApiResponse<CourseProgress>>("/api/path/progress/course", {
    params: { course_id: courseId },
  });
}
