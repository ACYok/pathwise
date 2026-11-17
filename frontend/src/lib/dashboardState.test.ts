import { describe, expect, it } from "vitest";
import { resolveDashboardState } from "./dashboardState";

describe("resolveDashboardState", () => {
  it("shows course onboarding instead of an error when no course is enrolled", () => {
    expect(
      resolveDashboardState({ loading: false, error: "", hasCourse: false, hasProfile: true }),
    ).toBe("course-required");
    expect(
      resolveDashboardState({ loading: false, error: "x", hasCourse: false, hasProfile: true }),
    ).toBe("error");
  });

  it("prioritizes loading above error and empty states", () => {
    expect(
      resolveDashboardState({ loading: true, error: "x", hasCourse: false, hasProfile: false }),
    ).toBe("loading");
  });

  it("prioritizes error above the empty states", () => {
    expect(
      resolveDashboardState({
        loading: false,
        error: "加载失败",
        hasCourse: true,
        hasProfile: true,
      }),
    ).toBe("error");
  });

  it("requires the profile first, with or without a course", () => {
    expect(
      resolveDashboardState({ loading: false, error: "", hasCourse: false, hasProfile: false }),
    ).toBe("profile-required");
    expect(
      resolveDashboardState({ loading: false, error: "", hasCourse: true, hasProfile: false }),
    ).toBe("profile-required");
  });

  it("reaches ready only with a complete profile and an enrolled course", () => {
    expect(
      resolveDashboardState({ loading: false, error: "", hasCourse: true, hasProfile: true }),
    ).toBe("ready");
  });
});
