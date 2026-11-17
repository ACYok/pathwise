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

/** 仅按引导状态计算重定向（auth 分流之外的部分）；无重定向时返回 null */
function onboardingRedirectFor(input: RouteGuardInput): string | null {
  if (!input.token || !input.requiresAuth) return null;
  const redirect = resolveOnboardingRedirect(input.status, input.targetPath);
  if (redirect !== null && redirect !== input.targetPath) return redirect;
  return null;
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
  return onboardingRedirectFor(input);
}

/** 引导状态刷新函数（与 stores/onboarding 的 refresh 同签名） */
export type OnboardingRefresh = () => Promise<OnboardingStatus | null>;

/**
 * 带引导状态保障的守卫决策（异步，供 router.beforeEach 使用）：
 * 1. auth 分流（未登录→/login、已登录访问 guest→/dashboard）不触发任何刷新；
 * 2. 受保护页已登录且状态未知（null）：先拉取一次，失败放行（网络异常不阻塞导航）；
 * 3. 基于状态计算出引导重定向后，若状态来自 store 缓存（可能陈旧，
 *    如页内完成画像/选课后未同步 store），再刷新重算一次：
 *    - 刷新成功且状态已变化 → 按新状态决定（可能放行）；
 *    - 刷新返回不变 → 原重定向保持；
 *    - 刷新失败（null）→ 保持原重定向（重定向目标本身豁免，不会循环）。
 * 每次导航最多刷新一次；刚拉取的状态不会触发第二轮刷新。
 */
export async function resolveGuardRedirectWithRefresh(
  input: RouteGuardInput,
  refresh: OnboardingRefresh,
): Promise<string | null> {
  if (input.requiresAuth && !input.token) return LOGIN_PATH;
  if (input.guest && input.token) return DASHBOARD_PATH;
  if (!input.token || !input.requiresAuth) return null;

  let status = input.status;
  let justFetched = false;
  if (shouldFetchOnboardingStatus(input)) {
    const fetched = await refresh();
    if (fetched === null) return null;
    status = fetched;
    justFetched = true;
  }

  const redirect = onboardingRedirectFor({ ...input, status });
  if (redirect === null || justFetched) return redirect;

  // 状态来自 store 且可能陈旧：刷新一次后重算
  const fresh = await refresh();
  if (fresh === null) return redirect;
  return onboardingRedirectFor({ ...input, status: fresh });
}
