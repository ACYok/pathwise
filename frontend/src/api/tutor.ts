import { getToken } from "@/utils/token";
import client from "./client";

const BASE_URL = "";

export interface TutorChatCallbacks {
  onToken: (text: string) => void;
  onDone: (text: string) => void;
  onSources: (sources: { chunk_id: number; content: string; score: number }[]) => void;
  onGuidance?: (guidance: TutorGuidance) => void;
  onMultimodalCards?: (cards: TutorMultimodalCard[]) => void;
  onCaseEvidence?: (evidence: TutorCaseEvidence) => void;
  onError: (error: string) => void;
}

export interface TutorGuidanceStep {
  title: string;
  detail: string;
}

export interface TutorGuidance {
  style: "socratic" | string;
  question_type: string;
  supported_question_types?: { key: string; label: string; description: string }[];
  modalities: string[];
  socratic_prompts: string[];
  steps: TutorGuidanceStep[];
  next_steps: string[];
  precision_policy?: string;
}

export interface TutorMultimodalCard {
  resource_id: number | null;
  resource_type: string;
  modality: string;
  title: string;
  summary: string;
  preview_text?: string;
  preview_format?: "plain" | "markdown" | "outline" | "qa" | "code" | "media" | string;
  action_label?: string;
  url?: string | null;
  quality_score?: number | null;
  evidence?: string;
  score?: number;
}

export interface TutorCaseEvidence {
  total_cases: number;
  matched_case_ids: string[];
  matched_cases?: {
    case_id: string;
    question_type: string;
    title: string;
    modalities: string[];
    verification_focus: string;
  }[];
  coverage?: {
    different_question_types: string[];
    multimodal_modalities: string[];
    socratic_guidance: boolean;
  };
}

export interface TutorGeneratedImage {
  url: string;
  width: number;
  height: number;
  model: string;
}

export interface TutorImageRequest {
  prompt: string;
  course_id: number;
  node_id?: number | null;
  width?: number;
  height?: number;
}

export interface TutorAttachment {
  name: string;
  mime_type: string;
  modality?: "image" | "audio" | "video" | "file" | "code" | string | null;
  size?: number | null;
  content_text?: string;
  image_data_url?: string;
  description?: string;
}

export interface TutorChatOptions {
  answerMode?: "text" | "diagram" | "video";
  questionType?: string;
  modalities?: string[];
  attachments?: TutorAttachment[];
}

export interface ConversationItem {
  id: number;
  role: string;
  content: string;
  node_id: number | null;
  created_at: string;
}

export interface ConversationListResponse {
  conversations: ConversationItem[];
}

export function streamTutorChat(
  message: string,
  courseId: number,
  nodeId: number | null,
  history: { role: string; content: string }[],
  callbacks: TutorChatCallbacks,
  options: TutorChatOptions = {}
): AbortController {
  const controller = new AbortController();
  const token = getToken();

  fetch(`${BASE_URL}/api/tutor/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({
      message,
      course_id: courseId,
      node_id: nodeId,
      history,
      answer_mode: options.answerMode,
      question_type: options.questionType,
      modalities: options.modalities || [],
      attachments: options.attachments || [],
    }),
    signal: controller.signal,
  })
    .then(async (response) => {
      if (!response.ok) {
        const err = await response.json();
        callbacks.onError(err.message || err.detail || "请求失败");
        return;
      }

      const reader = response.body?.getReader();
      if (!reader) return;

      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const parts = buffer.split("\n\n");
        buffer = parts.pop() || "";

        for (const part of parts) {
          const lines = part.split("\n");
          let event = "";
          let data = "";

          for (const line of lines) {
            if (line.startsWith("event: ")) event = line.slice(7);
            if (line.startsWith("data: ")) data = line.slice(6);
          }

          if (!event || !data) continue;

          try {
            const parsed = JSON.parse(data);
            dispatchTutorStreamEvent(event, parsed, callbacks);
          } catch {
            // ignore parse errors
          }
        }
      }
    })
    .catch((err) => {
      if (err.name !== "AbortError") {
        callbacks.onError(err.message || "网络错误");
      }
    });

  return controller;
}

export function dispatchTutorStreamEvent(event: string, parsed: unknown, callbacks: TutorChatCallbacks) {
  switch (event) {
    case "token":
      callbacks.onToken(String(parsed || ""));
      break;
    case "done":
      callbacks.onDone(String(parsed || ""));
      break;
    case "sources":
      callbacks.onSources(Array.isArray(parsed) ? parsed as { chunk_id: number; content: string; score: number }[] : []);
      break;
    case "guidance":
      callbacks.onGuidance?.(parsed as TutorGuidance);
      break;
    case "multimodal_cards":
      callbacks.onMultimodalCards?.(Array.isArray(parsed) ? parsed as TutorMultimodalCard[] : []);
      break;
    case "case_evidence":
      callbacks.onCaseEvidence?.(parsed as TutorCaseEvidence);
      break;
    case "error": {
      const detail = typeof parsed === "object" && parsed !== null && "detail" in parsed
        ? String((parsed as { detail?: unknown }).detail || "")
        : String(parsed || "");
      callbacks.onError(detail || "请求失败");
      break;
    }
  }
}

export function getConversations(
  courseId: number,
  nodeId?: number | null,
  limit: number = 50
) {
  return client.get<{ code: number; message: string; data: ConversationListResponse }>(
    "/api/tutor/conversations",
    { params: { course_id: courseId, node_id: nodeId, limit } }
  );
}

export async function generateTutorImage(request: TutorImageRequest): Promise<TutorGeneratedImage> {
  const { data } = await client.post<{ code: number; message: string; data: TutorGeneratedImage }>(
    "/api/tutor/image",
    request,
  );
  return data.data;
}

export function clearConversations(courseId: number) {
  return client.delete("/api/tutor/conversations", {
    params: { course_id: courseId },
  });
}
