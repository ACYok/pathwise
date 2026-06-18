import { getToken } from "@/utils/token";
import client from "./client";

const BASE_URL = "";

export interface TutorChatCallbacks {
  onToken: (text: string) => void;
  onDone: (text: string) => void;
  onSources: (sources: { chunk_id: number; content: string; score: number }[]) => void;
  onError: (error: string) => void;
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
  callbacks: TutorChatCallbacks
): AbortController {
  const controller = new AbortController();
  const token = getToken();

  fetch(`${BASE_URL}/api/tutor/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ message, course_id: courseId, node_id: nodeId, history }),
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
            switch (event) {
              case "token":
                callbacks.onToken(parsed);
                break;
              case "done":
                callbacks.onDone(parsed);
                break;
              case "sources":
                callbacks.onSources(parsed);
                break;
              case "error":
                callbacks.onError(parsed.detail || parsed);
                break;
            }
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

export function clearConversations(courseId: number) {
  return client.delete("/api/tutor/conversations", {
    params: { course_id: courseId },
  });
}
