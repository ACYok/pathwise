/**
 * OpenMAIC API 封装 — 课堂生成 + 轮询
 *
 * 通过 Vite 代理 /openmaic-api → http://localhost:3000/api 避免跨域问题
 * 生成的课堂页面（/classroom/{id}）通过 iframe 直接加载，不经过代理
 */

const OPENMAIC_BASE = "http://localhost:3000";
const OPENMAIC_API = "/openmaic-api";

export interface GenerateClassroomInput {
  requirement: string;
  pdfContent?: {
    text: string;
    images?: string[];
  };
  language?: string;
  agentMode?: string;
  enableWebSearch?: boolean;
  enableImageGeneration?: boolean;
  enableVideoGeneration?: boolean;
  enableTTS?: boolean;
}

export interface ClassroomJobResult {
  classroomId: string;
  url: string;
  scenesCount: number;
}

export type JobStatus = "queued" | "running" | "succeeded" | "failed";

export interface ClassroomJob {
  jobId: string;
  status: JobStatus;
  step: string;
  progress: number;
  message: string;
  pollUrl: string;
  pollIntervalMs: number;
  scenesGenerated: number;
  totalScenes: number;
  result: ClassroomJobResult | null;
  error: string | null;
  done: boolean;
}

interface OpenmaicSuccess<T> {
  success: true;
  [key: string]: unknown;
}
interface OpenmaicError {
  success: false;
  errorCode: string;
  error: string;
  details?: string;
}
type OpenmaicResponse<T> = (OpenmaicSuccess<T> & T) | OpenmaicError;

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, options);
  const json: OpenmaicResponse<T> = await res.json();
  if (!json.success) {
    throw new Error((json as OpenmaicError).error || "Unknown error");
  }
  return json as T;
}

/** 触发课堂生成，返回 jobId */
export async function generateClassroom(
  input: GenerateClassroomInput,
): Promise<{ jobId: string; pollIntervalMs: number }> {
  const data = await request<{ jobId: string; pollIntervalMs: number }>(
    `${OPENMAIC_API}/generate-classroom`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        requirement: input.requirement,
        pdfContent: input.pdfContent,
        language: input.language,
        agentMode: input.agentMode,
        enableWebSearch: input.enableWebSearch ?? true,
        enableImageGeneration: input.enableImageGeneration ?? false,
        enableVideoGeneration: input.enableVideoGeneration ?? false,
        enableTTS: input.enableTTS ?? false,
      }),
    },
  );
  return { jobId: data.jobId, pollIntervalMs: data.pollIntervalMs };
}

/** 轮询课堂生成任务状态 */
export async function pollClassroomJob(jobId: string): Promise<ClassroomJob> {
  return request<ClassroomJob>(`${OPENMAIC_API}/generate-classroom/${jobId}`);
}

/** 根据 classroomId 构造可嵌入的 URL */
export function getClassroomUrl(classroomId: string): string {
  return `${OPENMAIC_BASE}/classroom/${classroomId}`;
}

export function resolveClassroomUrl(result: Pick<ClassroomJobResult, "classroomId" | "url">): string {
  const url = result.url?.trim();
  if (!url) return getClassroomUrl(result.classroomId);
  if (url.startsWith("http://") || url.startsWith("https://")) return url;
  return new URL(url, OPENMAIC_BASE).toString();
}
