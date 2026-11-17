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

const LOGIN_PATH = "/login";
const DASHBOARD_PATH = "/dashboard";

/** 路由守卫的导航输入（来自 to.meta、当前 token 与引导状态） */
export interface RouteGuardInput {
  token: string | null;
  requiresAuth: boolean;
  guest: boolean;
  targetPath: string;
  status: OnboardingStatus | null;
}

/** 守卫是否需要先拉取引导状态：受保护页 + 已登录 + 状态未知 */
export function shouldFetchOnboardingStatus(input: RouteGuardInput): boolean {
  return Boolean(input.token && input.requiresAuth && input.status === null);
}

/**
 * 路由守卫导航决策（纯函数，供 router.beforeEach 使用）：
 * - 受保护页未登录 → /login
 * - 已登录访问 guest 页 → /dashboard
 * - 受保护页已登录 → 按引导状态分流；状态为 null（网络失败）时放行，避免死循环
 * - 重定向目标与当前路径相同时放行（防循环）
 * - 其余情况返回 null 放行
 */
export function resolveGuardRedirect(input: RouteGuardInput): string | null {
  if (input.requiresAuth && !input.token) return LOGIN_PATH;
  if (input.guest && input.token) return DASHBOARD_PATH;

  if (input.token && input.requiresAuth) {
    const redirect = resolveOnboardingRedirect(input.status, input.targetPath);
    if (redirect !== null && redirect !== input.targetPath) return redirect;
  }

  return null;
}
