import client from "./client";

export interface FeedbackEvent {
  id: number;
  event_type: string;
  source_data: Record<string, unknown> | null;
  result_data: Record<string, unknown> | null;
  created_at: string;
}

export function getFeedbackEvents(courseId: number = 1, limit: number = 20) {
  return client.get<{ code: number; message: string; data: { events: FeedbackEvent[] } }>(
    "/api/feedback/events",
    { params: { course_id: courseId, limit } }
  );
}

export function applyFeedback(courseId: number = 1) {
  return client.post<{ code: number; message: string; data: { knowledge_base: string; weak_points: string } | null }>(
    "/api/feedback/apply",
    null,
    { params: { course_id: courseId } }
  );
}
