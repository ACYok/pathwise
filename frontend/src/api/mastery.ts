import client from "./client";
import type { ApiResponse } from "@/types/auth";

export type SelfAssessmentLevel = "unknown" | "heard" | "weak" | "basic" | "mastered";

export interface SelfAssessmentItem {
  knowledge_node_id: string;
  level: SelfAssessmentLevel;
  confidence?: number | null;
}

export interface SelfAssessmentStatusItem {
  knowledge_node_id: string;
  name: string;
  category: string;
  chapter_name?: string;
  mastery_score: number;
  mastery_status: string;
  assessed: boolean;
}

export interface SelfAssessmentStatus {
  course_id: number;
  total_count: number;
  assessed_count: number;
  complete: boolean;
  items: SelfAssessmentStatusItem[];
  missing_items: SelfAssessmentStatusItem[];
}

export interface SelfAssessmentResult {
  course_id: number;
  assessed_count: number;
  status: string;
}

export function getSelfAssessmentStatus(courseId: number) {
  return client.get<ApiResponse<SelfAssessmentStatus>>("/api/mastery/self-assessment/status", {
    params: { course_id: courseId },
  });
}

export function saveSelfAssessment(courseId: number, items: SelfAssessmentItem[]) {
  return client.post<ApiResponse<SelfAssessmentResult>>("/api/mastery/self-assessment", {
    course_id: courseId,
    items,
  });
}
