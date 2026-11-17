import { describe, expect, it } from "vitest";
import type { OnboardingStatus } from "@/api/onboarding";
import {
  resolveGuardRedirect,
  resolveGuardRedirectWithRefresh,
  resolveOnboardingRedirect,
  shouldFetchOnboardingStatus,
  type RouteGuardInput,
} from "./onboardingRoute";

const incompleteProfile = {
  profile_complete: false,
  enrolled_course_count: 0,
  discover_course_count: 0,
  next_action: "complete_profile",
  active_course_id: null,
} satisfies OnboardingStatus;

const profileCompleteWithoutCourse = {
  ...incompleteProfile,
  profile_complete: true,
  next_action: "create_course",
} satisfies OnboardingStatus;

describe("onboarding route redirection", () => {
  it("routes new users through profile and course selection", () => {
    expect(resolveOnboardingRedirect(incompleteProfile, "/dashboard")).toBe("/profile/chat");
    expect(resolveOnboardingRedirect(profileCompleteWithoutCourse, "/dashboard")).toBe("/courses");
    expect(
      resolveOnboardingRedirect(
        {
          profile_complete: true,
          enrolled_course_count: 1,
          discover_course_count: 0,
          next_action: "go_dashboard",
          active_course_id: 3,
        },
        "/dashboard",
      ),
    ).toBeNull();
  });

  it("does not redirect away from profile pages", () => {
    expect(resolveOnboardingRedirect(incompleteProfile, "/profile/chat")).toBeNull();
    expect(resolveOnboardingRedirect(incompleteProfile, "/profile/card")).toBeNull();
  });

  it("redirects profile-incomplete users from the course list to profile collection", () => {
    expect(resolveOnboardingRedirect(incompleteProfile, "/courses")).toBe("/profile/chat");
  });

  it("redirects users without a course away from learning pages", () => {
    expect(resolveOnboardingRedirect(profileCompleteWithoutCourse, "/learning/1")).toBe("/courses");
    expect(resolveOnboardingRedirect(profileCompleteWithoutCourse, "/study-center")).toBe("/courses");
    expect(resolveOnboardingRedirect(profileCompleteWithoutCourse, "/knowledge")).toBe("/courses");
    expect(resolveOnboardingRedirect(profileCompleteWithoutCourse, "/knowledge/resource/1")).toBe(
      "/courses",
    );
  });

  it("does not block pages unrelated to learning", () => {
    expect(resolveOnboardingRedirect(profileCompleteWithoutCourse, "/courses")).toBeNull();
    expect(resolveOnboardingRedirect(profileCompleteWithoutCourse, "/profile/chat")).toBeNull();
    expect(resolveOnboardingRedirect(profileCompleteWithoutCourse, "/settings")).toBeNull();
    expect(resolveOnboardingRedirect(profileCompleteWithoutCourse, "/tutor")).toBeNull();
  });

  it("returns null when status is unavailable so network failures never block navigation", () => {
    expect(resolveOnboardingRedirect(null, "/dashboard")).toBeNull();
  });
});

const guardBase: RouteGuardInput = {
  token: "test-token",
  requiresAuth: true,
  guest: false,
  targetPath: "/dashboard",
  status: null,
};

describe("route guard decisions", () => {
  it("keeps course center reachable without enrollments", () => {
    expect(
      resolveGuardRedirect({
        ...guardBase,
        targetPath: "/courses",
        status: profileCompleteWithoutCourse,
      }),
    ).toBeNull();
    expect(
      resolveGuardRedirect({
        ...guardBase,
        targetPath: "/profile/chat",
        status: profileCompleteWithoutCourse,
      }),
    ).toBeNull();
  });

  it("redirects unauthenticated users away from protected pages", () => {
    expect(resolveGuardRedirect({ ...guardBase, token: null })).toBe("/login");
  });

  it("redirects logged-in users away from guest pages", () => {
    expect(resolveGuardRedirect({ ...guardBase, guest: true, targetPath: "/login" })).toBe(
      "/dashboard",
    );
  });

  it("lets anonymous users reach guest pages", () => {
    expect(
      resolveGuardRedirect({
        ...guardBase,
        token: null,
        requiresAuth: false,
        guest: true,
        targetPath: "/login",
      }),
    ).toBeNull();
  });

  it("routes protected pages through the onboarding flow", () => {
    expect(resolveGuardRedirect({ ...guardBase, status: incompleteProfile })).toBe("/profile/chat");
    expect(resolveGuardRedirect({ ...guardBase, status: profileCompleteWithoutCourse })).toBe(
      "/courses",
    );
  });

  it("allows navigation when onboarding status is unavailable", () => {
    expect(resolveGuardRedirect({ ...guardBase, status: null })).toBeNull();
  });

  it("never redirects to the target itself", () => {
    expect(
      resolveGuardRedirect({ ...guardBase, targetPath: "/profile/chat", status: incompleteProfile }),
    ).toBeNull();
  });

  it("ignores unprotected pages", () => {
    expect(
      resolveGuardRedirect({ ...guardBase, requiresAuth: false, targetPath: "/not-found" }),
    ).toBeNull();
  });

  it("fetches onboarding status only for protected pages with token and unknown status", () => {
    expect(shouldFetchOnboardingStatus(guardBase)).toBe(true);
    expect(shouldFetchOnboardingStatus({ ...guardBase, token: null })).toBe(false);
    expect(shouldFetchOnboardingStatus({ ...guardBase, requiresAuth: false })).toBe(false);
    expect(shouldFetchOnboardingStatus({ ...guardBase, status: profileCompleteWithoutCourse })).toBe(
      false,
    );
  });
});

const completeStatus = {
  profile_complete: true,
  enrolled_course_count: 1,
  discover_course_count: 0,
  next_action: "go_dashboard",
  active_course_id: 3,
} satisfies OnboardingStatus;

describe("guard redirect with refresh", () => {
  it("allows navigation when refresh resolves stale incomplete profile", async () => {
    const redirect = await resolveGuardRedirectWithRefresh(
      { ...guardBase, status: incompleteProfile },
      async () => completeStatus,
    );
    expect(redirect).toBeNull();
  });

  it("allows dashboard when refresh resolves stale missing enrollment", async () => {
    const redirect = await resolveGuardRedirectWithRefresh(
      { ...guardBase, status: profileCompleteWithoutCourse },
      async () => completeStatus,
    );
    expect(redirect).toBeNull();
  });

  it("keeps the original redirect when refresh returns unchanged stale status", async () => {
    const redirect = await resolveGuardRedirectWithRefresh(
      { ...guardBase, status: incompleteProfile },
      async () => incompleteProfile,
    );
    expect(redirect).toBe("/profile/chat");
  });

  it("keeps the original redirect when refresh fails", async () => {
    const redirect = await resolveGuardRedirectWithRefresh(
      { ...guardBase, status: incompleteProfile },
      async () => null,
    );
    expect(redirect).toBe("/profile/chat");
  });

  it("does not refresh when the target itself is exempt from redirection", async () => {
    let calls = 0;
    const refresh = async () => {
      calls += 1;
      return completeStatus;
    };
    expect(
      await resolveGuardRedirectWithRefresh(
        { ...guardBase, targetPath: "/courses", status: profileCompleteWithoutCourse },
        refresh,
      ),
    ).toBeNull();
    expect(
      await resolveGuardRedirectWithRefresh(
        { ...guardBase, targetPath: "/profile/chat", status: incompleteProfile },
        refresh,
      ),
    ).toBeNull();
    expect(calls).toBe(0);
  });

  it("refreshes at most once per navigation when status is unknown", async () => {
    let calls = 0;
    const redirect = await resolveGuardRedirectWithRefresh(
      { ...guardBase, status: null },
      async () => {
        calls += 1;
        return incompleteProfile;
      },
    );
    // 状态未知时拉取一次得到画像未完成 → 重定向；刚拉取的状态不触发第二次刷新
    expect(redirect).toBe("/profile/chat");
    expect(calls).toBe(1);
  });

  it("allows navigation when the unknown-status fetch fails", async () => {
    const redirect = await resolveGuardRedirectWithRefresh(
      { ...guardBase, status: null },
      async () => null,
    );
    expect(redirect).toBeNull();
  });

  it("does not refresh for auth redirects", async () => {
    let calls = 0;
    const redirect = await resolveGuardRedirectWithRefresh(
      { ...guardBase, token: null },
      async () => {
        calls += 1;
        return completeStatus;
      },
    );
    expect(redirect).toBe("/login");
    expect(calls).toBe(0);
  });
});
