import type { OnboardingStatus } from "@/api/onboarding";

const PROFILE_PATH = "/profile";
const PROFILE_CHAT_PATH = "/profile/chat";
const COURSES_PATH = "/courses";

function isProfilePath(targetPath: string): boolean {
  return targetPath === PROFILE_PATH || targetPath.startsWith(`${PROFILE_PATH}/`);
}

/** 学习入口页：dashboard 或 /learning、/study-center、/knowledge 前缀 */
const LEARNING_PATH_PREFIXES = ["/learning", "/study-center", "/knowledge"] as const;

function isLearningEntryPath(targetPath: string): boolean {
  if (targetPath === "/dashboard") return true;
  return LEARNING_PATH_PREFIXES.some(
    (prefix) => targetPath === prefix || targetPath.startsWith(`${prefix}/`),
  );
}

/**
 * 计算首次登录引导重定向（供路由守卫使用）：
 * - status 为 null（网络失败等）时返回 null，不阻塞导航
 * - 画像未完成：目标不在 /profile 前缀下时先去画像采集
 * - 画像完成但未选课：目标是 dashboard / 学习类页面时先去选课
 * - 其余情况（含 /courses、/profile/*）不重定向
 */
export function resolveOnboardingRedirect(
  status: OnboardingStatus | null,
  targetPath: string,
): string | null {
  if (!status) return null;

  if (!status.profile_complete && !isProfilePath(targetPath)) {
    return PROFILE_CHAT_PATH;
  }

  if (status.enrolled_course_count === 0 && isLearningEntryPath(targetPath)) {
    return COURSES_PATH;
  }

  return null;
}
