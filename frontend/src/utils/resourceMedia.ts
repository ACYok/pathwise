export interface VideoLikeResource {
  content?: string | null;
  metadata_json?: Record<string, unknown> | null;
}

function readVideoUrlFromRecord(record?: Record<string, unknown> | null): string {
  if (!record) return "";
  const value = record.video_url || record.url || record.src;
  return typeof value === "string" ? value.trim() : "";
}

function readVideoUrlFromJson(content: string): string {
  try {
    const parsed = JSON.parse(content) as Record<string, unknown>;
    return readVideoUrlFromRecord(parsed);
  } catch {
    return "";
  }
}

function isPlayableVideoUrl(value: string): boolean {
  return /^(https?:\/\/|\/media\/|\/storage\/|data:video\/)/.test(value) || /\.(mp4|webm|mov)(\?.*)?$/i.test(value);
}

export function getResourceVideoUrl(resource?: VideoLikeResource | null): string {
  const content = resource?.content?.trim() || "";
  const fromMetadata = readVideoUrlFromRecord(resource?.metadata_json);
  const fromJson = content.startsWith("{") ? readVideoUrlFromJson(content) : "";
  const url = fromMetadata || fromJson || content;
  return isPlayableVideoUrl(url) ? url : "";
}
