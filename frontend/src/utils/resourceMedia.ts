export interface VideoLikeResource {
  content?: string | null;
}

function readVideoUrlFromJson(content: string): string {
  try {
    const parsed = JSON.parse(content) as Record<string, unknown>;
    const value = parsed.video_url || parsed.url || parsed.src;
    return typeof value === "string" ? value.trim() : "";
  } catch {
    return "";
  }
}

function isPlayableVideoUrl(value: string): boolean {
  return /^(https?:\/\/|\/media\/|\/storage\/|data:video\/)/.test(value) || /\.(mp4|webm|mov)(\?.*)?$/i.test(value);
}

export function getResourceVideoUrl(resource?: VideoLikeResource | null): string {
  const content = resource?.content?.trim() || "";
  if (!content) return "";
  const fromJson = content.startsWith("{") ? readVideoUrlFromJson(content) : "";
  const url = fromJson || content;
  return isPlayableVideoUrl(url) ? url : "";
}
