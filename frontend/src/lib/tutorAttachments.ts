import type { TutorAttachment } from "@/api/tutor";

const TEXT_READ_LIMIT = 8000;
const TEXT_FILE_LIMIT = 128 * 1024;
const IMAGE_FILE_LIMIT = 2 * 1024 * 1024;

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
  } else if (attachment.modality === "image" && file.size <= IMAGE_FILE_LIMIT) {
    attachment.image_data_url = await readFileAsDataUrl(file);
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

async function readFileAsDataUrl(file: File): Promise<string> {
  const base64 = arrayBufferToBase64(await file.arrayBuffer());
  return `data:${file.type || "application/octet-stream"};base64,${base64}`;
}

function arrayBufferToBase64(buffer: ArrayBuffer): string {
  if (typeof btoa === "function") {
    const bytes = new Uint8Array(buffer);
    let binary = "";
    for (let index = 0; index < bytes.length; index += 1) {
      binary += String.fromCharCode(bytes[index]);
    }
    return btoa(binary);
  }
  const nodeBuffer = (globalThis as typeof globalThis & {
    Buffer?: { from(input: ArrayBuffer): { toString(encoding: string): string } };
  }).Buffer;
  if (!nodeBuffer) throw new Error("Base64 encoding is not available");
  return nodeBuffer.from(buffer).toString("base64");
}
