import type { ApiResponse } from "@/types/auth";
import { getToken } from "@/utils/token";

export interface GeneratePersonalizedClassroomRequest {
  course_id: number;
  knowledge_node_id: string;
  node_name?: string | null;
  branch_id?: number | null;
  force_regenerate?: boolean;
}

export interface ClassroomRunResponse {
  run_id: string;
  status: string;
  resource_id: number | null;
  classroom_url: string | null;
  openmaic_job_id: string | null;
  poll_interval_ms: number;
  message: string;
  progress_percent: number;
  progress_step: string;
  progress_message?: string | null;
  scenes_generated?: number | null;
  total_scenes?: number | null;
}

export type ClassroomEventType = "viewed" | "completed" | "feedback";

export interface ClassroomEventRequest {
  resource_id: number;
  course_id: number;
  knowledge_node_id: string;
  event_type: ClassroomEventType;
  progress_percent?: number | null;
  duration_seconds?: number | null;
  rating?: number | null;
  note?: string | null;
}

export interface ClassroomEventResponse {
  id: number;
  resource_id: number;
  course_id?: number;
  knowledge_node_id?: string;
  event_type: ClassroomEventType;
  progress_percent?: number | null;
  duration_seconds?: number | null;
  rating?: number | null;
  note?: string | null;
  occurred_at?: string | null;
}

function authHeaders(): Record<string, string> {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function readApiResponse<T>(res: Response): Promise<T> {
  let json: ApiResponse<T> | null = null;
  try {
    json = await res.json();
  } catch {
    // Use the HTTP status fallback below when the response body is unavailable.
  }
  if (!res.ok) {
    throw new Error(json?.message || `HTTP ${res.status}`);
  }
  if (!json || json.code !== 0) {
    throw new Error(json?.message || "Classroom request failed");
  }
  if (json.data == null) {
    throw new Error("Classroom response is empty");
  }
  return json.data;
}

async function request<T>(url: string, options: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...options,
    headers: {
      ...authHeaders(),
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...options.headers,
    },
  });
  return readApiResponse<T>(res);
}

export function generatePersonalizedClassroom(
  payload: GeneratePersonalizedClassroomRequest,
): Promise<ClassroomRunResponse> {
  return request<ClassroomRunResponse>("/api/classroom/generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getPersonalizedClassroomStatus(runId: string): Promise<ClassroomRunResponse> {
  return request<ClassroomRunResponse>(
    `/api/classroom/status/${encodeURIComponent(runId)}`,
    { method: "GET" },
  );
}

export function recordClassroomEvent(payload: ClassroomEventRequest): Promise<ClassroomEventResponse> {
  return request<ClassroomEventResponse>("/api/classroom/events", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
