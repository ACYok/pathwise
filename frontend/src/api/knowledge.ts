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

export function searchKnowledge(q: string, topK: number = 5) {
  return client.get<ApiResponse<ChunkResult[]>>("/api/knowledge/search", {
    params: { q, top_k: topK },
  });
}

export function listMaterials() {
  return client.get<ApiResponse<MaterialItem[]>>("/api/knowledge/materials");
}
