import client from "./client";
import type { ApiResponse } from "@/types/auth";
import type { CourseProgress } from "@/api/path";

export interface DashboardTrendPoint {
  date: string;
  seconds: number;
  completed_nodes: number;
}

export interface DashboardActivity {
  type: "node_completed" | "study_session" | string;
  occurred_at: string;
  title: string;
  tone: "green" | "blue" | "orange" | "purple";
  path: string;
}

export interface DashboardData {
  course: {
    id: number;
    name: string;
  };
  profile: {
    complete: boolean;
    learning_pace: string | null;
    weak_points: string | null;
  };
  onboarding: {
    profile_complete: boolean;
    material_uploaded: boolean;
    graph_built: boolean;
    path_planned: boolean;
  };
  progress: CourseProgress;
  active_node: {
    id: number;
    knowledge_node_name: string;
    status: string;
  } | null;
  assessment: {
    overall_score: number;
    weakness_areas: string[];
    recommendation: string;
    assessed_at: string | null;
  };
  mastery: {
    mastered: number;
    weak: number;
    learning: number;
    overall_score: number;
  };
  statistics: {
    total_seconds: number;
    session_count: number;
    study_days: number;
    today_seconds: number;
    week_seconds: number;
    week_days: number;
    week_completed_nodes: number;
    streak_days: number;
  };
  trend: DashboardTrendPoint[];
  calendar: Array<{
    date: string;
    seconds: number;
    completed_nodes?: number;
  }>;
  daily_goal: {
    target_nodes: number;
    completed_nodes: number;
  };
  knowledge: {
    material_count: number;
    knowledge_point_count: number;
    graph_node_count: number;
  };
  recent_activities: DashboardActivity[];
  updated_at: string;
}

export function getDashboard(courseId: number) {
  return client.get<ApiResponse<DashboardData>>("/api/dashboard", {
    params: { course_id: courseId },
  });
}

export function updateDailyGoal(courseId: number, targetNodes: number) {
  return client.put<ApiResponse<{ course_id: number; target_nodes: number; updated_at: string | null }>>(
    "/api/dashboard/daily-goal",
    { target_nodes: targetNodes },
    { params: { course_id: courseId } },
  );
}
