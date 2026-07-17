import { describe, expect, it } from "vitest";
import type { ProfileData } from "@/api/chat";
import {
  getProfileCompletionGate,
  isLearningProfileComplete,
  resolveDashboardProfile,
} from "./profileCompletionGate";

const completedProfile = {
  id: 1,
  user_id: 1,
  major: "计算机科学与技术",
  grade: "大三",
  knowledge_base: "Python",
  learning_goal: "掌握机器学习",
  learning_pace: "每周 10 小时",
  cognitive_style: "理论型",
  weak_points: null,
  resource_preference: "文档",
  status: "completed",
  summary: null,
} satisfies ProfileData;

describe("profile completion gate", () => {
  it("treats a missing profile as not ready", () => {
    expect(isLearningProfileComplete(null)).toBe(false);
    expect(getProfileCompletionGate(null).ready).toBe(false);
  });

  it("requires a completed profile status before learning path planning", () => {
    expect(isLearningProfileComplete({ ...completedProfile, status: "draft" })).toBe(false);
    expect(isLearningProfileComplete(completedProfile)).toBe(true);
  });

  it("does not fall back to cached profile after dashboard confirms no profile", () => {
    expect(resolveDashboardProfile(null, completedProfile, true)).toBeNull();
    expect(resolveDashboardProfile(null, completedProfile, false)).toBe(completedProfile);
  });
});
