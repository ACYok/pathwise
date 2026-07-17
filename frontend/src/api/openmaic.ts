const OPENMAIC_BASE = (import.meta.env.VITE_OPENMAIC_PUBLIC_BASE_URL || "http://localhost:3000").replace(/\/+$/, "");
const INTERNAL_OPENMAIC_HOSTS = new Set(["openmaic", "localhost", "127.0.0.1", "0.0.0.0"]);

export interface ClassroomUrlResult {
  classroomId?: string | null;
  url?: string | null;
}

export function getClassroomUrl(classroomId: string): string {
  return `${OPENMAIC_BASE}/classroom/${classroomId}`;
}

function resolveAgainstOpenmaicBase(pathWithSearchAndHash: string): string {
  const normalizedPath = pathWithSearchAndHash.startsWith("/")
    ? pathWithSearchAndHash
    : `/${pathWithSearchAndHash}`;
  if (OPENMAIC_BASE.startsWith("/")) {
    return `${OPENMAIC_BASE}${normalizedPath}`;
  }
  return new URL(normalizedPath, `${OPENMAIC_BASE}/`).toString();
}

function isInternalOpenmaicUrl(url: URL): boolean {
  return INTERNAL_OPENMAIC_HOSTS.has(url.hostname)
    && (!url.port || url.port === "3000");
}

export function resolveClassroomUrl(result: ClassroomUrlResult): string {
  const url = result.url?.trim();
  if (!url) return result.classroomId ? getClassroomUrl(result.classroomId) : "";
  if (url.startsWith("http://") || url.startsWith("https://")) {
    try {
      const parsed = new URL(url);
      if (isInternalOpenmaicUrl(parsed)) {
        return resolveAgainstOpenmaicBase(`${parsed.pathname}${parsed.search}${parsed.hash}`);
      }
    } catch {
      return url;
    }
    return url;
  }
  if (OPENMAIC_BASE.startsWith("/")) {
    return `${OPENMAIC_BASE}/${url.replace(/^\/+/, "")}`;
  }
  return new URL(url, OPENMAIC_BASE).toString();
}
