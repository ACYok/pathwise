import client from "./client";
import type { ApiResponse } from "@/types/auth";

/** 首次登录引导状态（GET /api/onboarding/status 响应） */
export interface OnboardingStatus {
  profile_complete: boolean;
  enrolled_course_count: number;
  discover_course_count: number;
  active_course_id: number | null;
  next_action: string;
}

export function getOnboardingStatus() {
  return client.get<ApiResponse<OnboardingStatus>>("/api/onboarding/status");
}
