import { describe, expect, it } from "vitest";
import type { OnboardingStatus } from "@/api/onboarding";
import {
  resolveGuardRedirect,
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
