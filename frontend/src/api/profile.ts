import client from "./client";
import type { ApiResponse } from "@/types/auth";
import type { ProfileData } from "@/api/chat";

export type LearningGoalStatus = "not_started" | "in_progress" | "completed";

export interface ProfileDashboardGoal {
  id: number | null;
  kind: "custom" | "course_progress" | "profile" | "study_habit" | string;
  title: string;
  note: string;
  status: LearningGoalStatus;
  deadline: string | null;
  completed_at: string | null;
  editable: boolean;
}

export interface ProfileDashboardData {
  profile: (ProfileData & {
    created_at?: string | null;
    updated_at?: string | null;
  }) | null;
  summary: {
    level: number;
    progress_percent: number;
    study_days: number;
    overall_score: number | null;
    practice_score: number | null;
    practice_level: string;
  };
  progress: {
    course_id: number;
    path_id: number | null;
    current_node_id: number | null;
    completed_nodes_count: number;
    total_nodes_count: number;
    status: string;
  };
  assessment: {
    overall_score: number;
    dimension_scores: Record<string, number>;
    strength_areas: string[];
    weakness_areas: string[];
    recommendation: string;
    assessed_at: string | null;
  } | null;
  radar: {
    dimensions: string[];
    requirement: number[];
    mastery: number[];
    sample_counts: number[];
    max: number;
  };
  weaknesses: Array<{
    knowledge_node_id: string;
    name: string;
    description: string;
    mastery: number | null;
    attempts: number;
    status: string;
  }>;
  error_patterns: Array<{
    key: string;
    label: string;
    percentage: number;
    sample_size: number;
  }>;
  goals: ProfileDashboardGoal[];
  suggestion: {
    summary: string;
    action_items: string[];
  };
  updated_at: string;
}

export interface LearningGoalPayload {
  title: string;
  note?: string | null;
  deadline?: string | null;
}

/** 用户级画像（GET /api/profile/me 响应），与课程无关 */
export interface MyProfileData extends ProfileData {
  created_at?: string | null;
  updated_at?: string | null;
}

export function getMyProfile() {
  return client.get<ApiResponse<MyProfileData | null>>("/api/profile/me");
}

export function getProfileDashboard(courseId: number) {
  return client.get<ApiResponse<ProfileDashboardData>>("/api/profile/dashboard", {
    params: { course_id: courseId },
  });
}

export function createLearningGoal(courseId: number, payload: LearningGoalPayload) {
  return client.post<ApiResponse<ProfileDashboardGoal>>("/api/profile/goals", payload, {
    params: { course_id: courseId },
  });
}

export function updateLearningGoal(
  goalId: number,
  payload: Partial<LearningGoalPayload> & { status?: LearningGoalStatus },
) {
  return client.patch<ApiResponse<ProfileDashboardGoal>>(
    `/api/profile/goals/${goalId}`,
    payload,
  );
}

export function deleteLearningGoal(goalId: number) {
  return client.delete<ApiResponse<{ deleted: boolean; goal_id: number }>>(
    `/api/profile/goals/${goalId}`,
  );
}
