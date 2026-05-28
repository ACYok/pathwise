import client from "./client";
import type { ApiResponse } from "@/types/auth";

export interface ResourceItem {
  id: number;
  knowledge_node_id: string;
  resource_type: string;
  title: string;
  content: string | null;
  difficulty: string;
  created_at: string | null;
}

export interface ResourceList {
  knowledge_node_id: string;
  resources: ResourceItem[];
}

export interface GenerationStatus {
  knowledge_node_id: string;
  status: string;
  tasks?: Record<string, string>;
  message?: string;
}

/** 触发知识点资源生成 */
export function generateResources(knowledgeNodeId: string, courseId: number = 1) {
  return client.post<ApiResponse<GenerationStatus>>("/api/resource/generate", {
    knowledge_node_id: knowledgeNodeId,
    course_id: courseId,
  });
}

/** 获取知识点已生成的资源列表 */
export function getNodeResources(knowledgeNodeId: string) {
  return client.get<ApiResponse<ResourceList>>(
    `/api/resource/node/${encodeURIComponent(knowledgeNodeId)}`,
  );
}

/** 查询资源生成状态 */
export function getGenerationStatus(knowledgeNodeId: string) {
  return client.get<ApiResponse<GenerationStatus>>(
    `/api/resource/status/${encodeURIComponent(knowledgeNodeId)}`,
  );
}
