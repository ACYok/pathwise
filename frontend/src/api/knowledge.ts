import client from "./client";
import type { ApiResponse } from "@/types/auth";

export interface MaterialItem {
  id: number;
  file_name: string;
  file_type: string;
  file_size: number;
  status: string;
  uploaded_at: string;
}

export interface UploadResult {
  material_id: number;
  file_name: string;
  chunk_count: number;
  status: string;
}

export interface ChunkResult {
  chunk_id: number;
  content: string;
  page_range: string | null;
  material_name: string;
  score: number;
}

export function uploadMaterial(file: File, courseId: number = 1) {
  const form = new FormData();
  form.append("file", file);
  return client.post<ApiResponse<UploadResult>>(
    `/api/knowledge/upload?course_id=${courseId}`,
    form,
    { headers: { "Content-Type": "multipart/form-data" } }
  );
}

export function searchKnowledge(q: string, courseId?: number, topK: number = 5) {
  return client.get<ApiResponse<ChunkResult[]>>("/api/knowledge/search", {
    params: { q, course_id: courseId || 0, top_k: topK },
  });
}

export function listMaterials(courseId?: number) {
  return client.get<ApiResponse<MaterialItem[]>>("/api/knowledge/materials", {
    params: courseId ? { course_id: courseId } : {},
  });
}

export interface KnowledgePoint {
  id: number;
  name: string;
  category: string;
  chapter_name: string;
  order_index: number;
  status: string;
}

export interface KnowledgeChapter {
  chapter: string;
  points: KnowledgePoint[];
}

export interface KnowledgePointDetail {
  id: number;
  name: string;
  category: string;
  chapter_name: string;
  summary: string;
  key_concepts: string[];
  prerequisites: string[];
  page_range: string;
  material_name: string;
  neo4j_node_id: string | null;    // 关联的图谱节点
  status: string;
}

export function listKnowledgePoints(courseId: number) {
  return client.get<ApiResponse<KnowledgeChapter[]>>("/api/knowledge/points", {
    params: { course_id: courseId },
  });
}

export function getKnowledgePoint(pointId: number) {
  return client.get<ApiResponse<KnowledgePointDetail>>(`/api/knowledge/points/${pointId}`);
}

export function deleteMaterial(materialId: number) {
  return client.delete<ApiResponse<{ status: string }>>(`/api/knowledge/materials/${materialId}`);
}
