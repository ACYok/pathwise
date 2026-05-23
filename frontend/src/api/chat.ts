import { getToken } from "@/utils/token";

const BASE_URL = "";

export interface SSECallbacks {
  onToken: (text: string) => void;
  onDone: (text: string) => void;
  onStatus: (text: string) => void;
  onProfile: (profile: ProfileData) => void;
  onError: (error: string) => void;
}

export interface ProfileData {
  id: number;
  user_id: number;
  major: string | null;
  grade: string | null;
  knowledge_base: string | null;
  learning_goal: string | null;
  learning_pace: string | null;
  cognitive_style: string | null;
  weak_points: string | null;
  resource_preference: string | null;
  status: string;
  summary: string | null;
}

export function streamChat(
  message: string,
  history: { role: string; content: string }[],
  callbacks: SSECallbacks
): AbortController {
  const controller = new AbortController();
  const token = getToken();

  fetch(`${BASE_URL}/api/chat/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ message, history }),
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
              case "token": callbacks.onToken(parsed); break;
              case "done": callbacks.onDone(parsed); break;
              case "status": callbacks.onStatus(parsed); break;
              case "profile": callbacks.onProfile(parsed); break;
              case "error": callbacks.onError(parsed); break;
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
