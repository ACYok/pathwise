/**
 * 控制台渲染状态判定（纯函数，供 DashboardView 使用）
 * 优先级：loading > error > profile-required > course-required > ready
 */
export type DashboardViewState =
  | "loading"
  | "error"
  | "profile-required"
  | "course-required"
  | "ready";

export interface DashboardStateInput {
  loading: boolean;
  error: string;
  hasCourse: boolean;
  hasProfile: boolean;
}

export function resolveDashboardState({
  loading,
  error,
  hasCourse,
  hasProfile,
}: DashboardStateInput): DashboardViewState {
  if (loading) return "loading";
  if (error) return "error";
  if (!hasProfile) return "profile-required";
  if (!hasCourse) return "course-required";
  return "ready";
}
