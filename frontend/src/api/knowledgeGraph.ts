import client from "./client";
import type { ApiResponse } from "@/types/auth";

export interface GraphNode {
  id: string;
  name: string;
  category: string;
  description: string | null;
  course_id: number | null;
  chapter_name: string | null;
  chapter_order?: number | null;
  mastery_score?: number;
  mastery_status?: "not_started" | "learning" | "mastered" | "weak" | string;
}

export interface GraphEdge {
  source: string;
  target: string;
  relation: string;
  description: string | null;
  weight?: number;
}

export interface GraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface NodeRelation {
  id: string;
  name: string;
  category: string;
  relation: string;
  relation_description: string | null;
  weight?: number;
  direction?: "in" | "out" | string;
}

export interface NodeDetail extends GraphNode {
  neighbors: NodeRelation[];
  prerequisites?: NodeRelation[];
  successors?: NodeRelation[];
  related?: NodeRelation[];
  resource_count?: number;
  learning_status?: string;
  suggested_duration?: number;
}

export interface BuildResult {
  node_count?: number;
  edge_count?: number;
  prerequisite_edge_count?: number;
  status: string;
  message?: string;
}

export function getGraphData(courseId: number, withMastery = false) {
  return client.get<ApiResponse<GraphData>>("/api/knowledge-graph", {
    params: { course_id: courseId, with_mastery: withMastery },
  });
}

export function getNodeDetail(nodeId: string) {
  return client.get<ApiResponse<NodeDetail>>(`/api/knowledge-graph/node/${nodeId}`);
}

export function buildGraph(courseId: number) {
  return client.post<ApiResponse<BuildResult>>("/api/knowledge-graph/build", {
    course_id: courseId,
  });
}

export function getBuildStatus(courseId?: number) {
  return client.get<ApiResponse<BuildResult>>("/api/knowledge-graph/build/status", {
    params: courseId ? { course_id: courseId } : {},
  });
}

export function deleteGraph(courseId: number) {
  return client.delete<ApiResponse<{ status: string }>>("/api/knowledge-graph", {
    params: { course_id: courseId },
  });
}
