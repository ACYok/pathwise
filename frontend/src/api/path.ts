import client from "./client";
import type { ApiResponse } from "@/types/auth";

export interface PathNode {
  id: number;
  knowledge_node_id: string;
  knowledge_node_name: string;
  category: string;
  description: string;
  order_index: number;
  status: string;
  suggested_duration_minutes: number;
  unlocked_at: string | null;
  completed_at: string | null;
  branch_id: number | null;
}

export interface LearningPath {
  id: number;
  user_id: number;
  course_id: number;
  status: string;
  nodes: PathNode[];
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

export function planPath(courseId: number = 1) {
  return client.post<ApiResponse<LearningPath>>("/api/path/plan", {
    course_id: courseId,
  });
}

export function getCurrentPath(courseId: number = 1) {
  return client.get<ApiResponse<LearningPath | null>>("/api/path/current", {
    params: { course_id: courseId },
  });
}

export function getPathDetail(pathId: number) {
  return client.get<ApiResponse<LearningPath>>(`/api/path/${pathId}`);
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

export function getCourseProgress(courseId: number = 1) {
  return client.get<ApiResponse<CourseProgress>>("/api/path/progress/course", {
    params: { course_id: courseId },
  });
}
