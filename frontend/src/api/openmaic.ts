const OPENMAIC_BASE = "http://localhost:3000";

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
  return new URL(url, OPENMAIC_BASE).toString();
}
