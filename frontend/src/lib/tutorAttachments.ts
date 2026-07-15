import type { TutorAttachment } from "@/api/tutor";

const TEXT_READ_LIMIT = 8000;
const TEXT_FILE_LIMIT = 128 * 1024;

const CODE_EXTENSIONS = new Set([".py", ".js", ".ts", ".tsx", ".vue", ".java", ".cpp", ".c", ".sql", ".ipynb"]);
const TEXT_EXTENSIONS = new Set([".txt", ".md", ".markdown", ".csv", ".json", ".yaml", ".yml", ".log"]);

export type TutorFileModality = "image" | "audio" | "video" | "code" | "file";

export function getTutorFileModality(file: File): TutorFileModality {
  const mime = file.type || "";
  const suffix = getFileSuffix(file.name);
  if (mime.startsWith("image/")) return "image";
  if (mime.startsWith("audio/")) return "audio";
  if (mime.startsWith("video/")) return "video";
  if (CODE_EXTENSIONS.has(suffix)) return "code";
  return "file";
}

export function shouldReadTutorFileAsText(file: File): boolean {
  if (file.size > TEXT_FILE_LIMIT) return false;
  const suffix = getFileSuffix(file.name);
  return file.type.startsWith("text/") || CODE_EXTENSIONS.has(suffix) || TEXT_EXTENSIONS.has(suffix);
}

export async function buildTutorAttachmentFromFile(file: File): Promise<TutorAttachment> {
  const attachment: TutorAttachment = {
    name: file.name || "未命名附件",
    mime_type: file.type || "application/octet-stream",
    modality: getTutorFileModality(file),
    size: file.size,
  };

  if (shouldReadTutorFileAsText(file)) {
    attachment.content_text = trimAttachmentText(await file.text());
  }

  return attachment;
}

function trimAttachmentText(value: string) {
  return value.length <= TEXT_READ_LIMIT ? value : `${value.slice(0, TEXT_READ_LIMIT)}...`;
}

function getFileSuffix(name: string) {
  const dotIndex = name.lastIndexOf(".");
  return dotIndex >= 0 ? name.slice(dotIndex).toLowerCase() : "";
}
