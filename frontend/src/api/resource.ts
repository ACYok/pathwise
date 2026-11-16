import client from "./client";
import type { ApiResponse } from "@/types/auth";
import type { ResourceFilterResult } from "@/lib/plannedResources";

export interface ResourceItem {
  id: number;
  user_id?: number | null;
  knowledge_node_id: string;
  knowledge_point_name: string;
  course_id: number;
  resource_type: string;
  title: string;
  content: string | null;
  file_path?: string | null;
  metadata_json?: Record<string, unknown> | null;
  difficulty: string;
  source_model: string;
  created_at: string | null;
  learning_state?: ResourceLearningState;
  resource_filter?: ResourceFilterResult;
}

export interface ResourceLearningState {
  completed: boolean;
  latest_event_type: ResourceLearningEventType | null;
  progress_percent: number | null;
  duration_seconds: number | null;
  rating: number | null;
  note: string | null;
  updated_at: string | null;
}

export type ResourceLearningEventType = "viewed" | "completed" | "feedback";

export interface ResourceLearningEventPayload {
  event_type: ResourceLearningEventType;
  progress_percent?: number | null;
  duration_seconds?: number | null;
  rating?: number | null;
  note?: string | null;
}

export interface ResourceLearningEventResult extends ResourceLearningEventPayload {
  id: number;
  resource_id: number;
  course_id: number;
  knowledge_node_id: string;
  resource_type: string;
  occurred_at: string | null;
}

export interface SaveOpenmaicClassroomPayload {
  knowledge_node_id: string;
  course_id: number;
  node_name?: string;
  classroom_id: string;
  classroom_url: string;
  job_id?: string | null;
  scenes_count?: number | null;
  source_resource_ids?: number[];
}

export interface ResourceList {
  knowledge_node_id: string;
  resources: ResourceItem[];
  resource_filter?: ResourceFilterResult;
}

export interface PaginatedResources {
  total: number;
  page: number;
  page_size: number;
  items: ResourceItem[];
}

export interface GenerationStatus {
  knowledge_node_id: string;
  status: string;
  tasks?: Record<string, string>;
  task_errors?: Record<string, string | null>;
  stale_tasks?: string[];
  stale_resource_types?: string[];
  message?: string;
}

/** 触发知识点资源生成 */
export function generateResources(knowledgeNodeId: string, courseId: number) {
  return client.post<ApiResponse<GenerationStatus>>("/api/resource/generate", {
    knowledge_node_id: knowledgeNodeId,
    course_id: courseId,
  });
}

/** 获取知识点已生成的资源列表 */
export function getNodeResources(knowledgeNodeId: string, courseId: number, nodeName?: string) {
  return client.get<ApiResponse<ResourceList>>(
    `/api/resource/node/${encodeURIComponent(knowledgeNodeId)}`,
    { params: { course_id: courseId, node_name: nodeName || undefined } },
  );
}

/** 查询资源生成状态 */
export function getGenerationStatus(knowledgeNodeId: string, courseId: number) {
  return client.get<ApiResponse<GenerationStatus>>(
    `/api/resource/status/${encodeURIComponent(knowledgeNodeId)}`,
    { params: { course_id: courseId } },
  );
}

/** 获取当前用户学习路径中的分页资源列表 */
export function listResources(courseId: number, page = 1, pageSize = 20) {
  return client.get<ApiResponse<PaginatedResources>>("/api/resource/list", {
    params: { course_id: courseId, page, page_size: pageSize },
  });
}

/** 按 ID 获取单个资源详情 */
export function getResourceById(resourceId: number) {
  return client.get<ApiResponse<ResourceItem>>(`/api/resource/item/${resourceId}`);
}

export function saveOpenmaicClassroomResource(payload: SaveOpenmaicClassroomPayload) {
  return client.post<ApiResponse<ResourceItem>>("/api/resource/openmaic-classroom", payload);
}

/** Record resource view, completion, or feedback events. */
export function recordResourceLearningEvent(resourceId: number, payload: ResourceLearningEventPayload) {
  return client.post<ApiResponse<ResourceLearningEventResult>>(
    `/api/resource/item/${resourceId}/event`,
    payload,
  );
}
