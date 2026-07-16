const OPENMAIC_BASE = (import.meta.env.VITE_OPENMAIC_PUBLIC_BASE_URL || "http://localhost:3000").replace(/\/+$/, "");

export interface ClassroomUrlResult {
  classroomId?: string | null;
  url?: string | null;
}

export function getClassroomUrl(classroomId: string): string {
  return `${OPENMAIC_BASE}/classroom/${classroomId}`;
}

export function resolveClassroomUrl(result: ClassroomUrlResult): string {
  const url = result.url?.trim();
  if (!url) return result.classroomId ? getClassroomUrl(result.classroomId) : "";
  if (url.startsWith("http://") || url.startsWith("https://")) return url;
  if (OPENMAIC_BASE.startsWith("/")) {
    return `${OPENMAIC_BASE}/${url.replace(/^\/+/, "")}`;
  }
  return new URL(url, OPENMAIC_BASE).toString();
}
