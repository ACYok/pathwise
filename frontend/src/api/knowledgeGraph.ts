import client from "./client";
import type { ApiResponse } from "@/types/auth";

export interface GraphNode {
  id: string;
  name: string;
  category: string;
  description: string | null;
  course_id: number | null;
  chapter_name: string | null;      // 所属章节
}

export interface GraphChapter {
  chapter_name: string;
  chapter_order: number | null;
  nodes: GraphNode[];
}

export interface GraphEdge {
  source: string;
  target: string;
  relation: string;
  description: string | null;
}

export interface GraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface NodeDetail extends GraphNode {
  neighbors: {
    id: string;
    name: string;
    category: string;
    relation: string;
    relation_description: string | null;
  }[];
  chapter_name: string | null;
  resource_count?: number;
  learning_status?: string;
  suggested_duration?: number;
}

export interface BuildResult {
  node_count?: number;
  edge_count?: number;
  status: string;
  message?: string;
}

export function getGraphData(courseId: number = 1) {
  return client.get<ApiResponse<GraphData>>("/api/knowledge-graph", {
    params: { course_id: courseId },
  });
}

export function getNodeDetail(nodeId: string) {
  return client.get<ApiResponse<NodeDetail>>(`/api/knowledge-graph/node/${nodeId}`);
}

export function buildGraph(courseId: number = 1) {
  return client.post<ApiResponse<BuildResult>>("/api/knowledge-graph/build", {
    course_id: courseId,
  });
}

export function getBuildStatus() {
  return client.get<ApiResponse<BuildResult>>("/api/knowledge-graph/build/status");
}

export function deleteGraph(courseId: number = 1) {
  return client.delete<ApiResponse<{ status: string }>>("/api/knowledge-graph", {
    params: { course_id: courseId },
  });
}
