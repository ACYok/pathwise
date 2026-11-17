import { describe, expect, it } from "vitest";
import type { OnboardingStatus } from "@/api/onboarding";
import { resolveOnboardingRedirect } from "./onboardingRoute";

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
