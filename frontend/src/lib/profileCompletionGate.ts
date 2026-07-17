import type { ProfileData } from "@/api/chat";

export type LearningProfileLike = Pick<ProfileData, "status"> | null | undefined;

const COMPLETED_PROFILE_STATUSES = new Set(["completed", "complete"]);

export interface ProfileCompletionGate {
  checked: boolean;
  ready: boolean;
  title: string;
  description: string;
  actionText: string;
}

export function isLearningProfileComplete<T extends LearningProfileLike>(
  profile: T,
): profile is NonNullable<T> {
  return !!profile?.status && COMPLETED_PROFILE_STATUSES.has(profile.status);
}

export function resolveDashboardProfile<T>(
  dashboardProfile: T | null | undefined,
  cachedProfile: T | null | undefined,
  dashboardLoaded: boolean,
): T | null {
  if (dashboardLoaded) return dashboardProfile || null;
  return cachedProfile || null;
}

export function getProfileCompletionGate(
  profile: LearningProfileLike,
  checked = true,
): ProfileCompletionGate {
  const ready = checked && isLearningProfileComplete(profile);
  return {
    checked,
    ready,
    title: ready ? "学习画像已完成" : "请先完成画像采集",
    description: ready
      ? "系统已具备生成个性化学习路径所需的画像信息。"
      : "新账号还没有学习画像。先与 AI 导师完成画像采集，系统才能规划学习路径、推荐资源和后续学习顺序。",
    actionText: ready ? "继续规划" : "前往画像采集",
  };
}
