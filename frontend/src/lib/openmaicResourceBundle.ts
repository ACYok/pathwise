import type { ResourceItem } from "@/api/resource";
import { resolveClassroomUrl } from "@/api/openmaic";
import { getResourceVideoUrl } from "@/utils/resourceMedia";

export const OPENMAIC_CLASSROOM_RESOURCE_TYPE = "openmaic_classroom";

const RESOURCE_LABELS: Record<string, string> = {
  doc: "teaching document",
  mindmap: "mind map",
  video: "teaching video",
  quiz: "quiz",
  code: "code practice",
};

const MAX_RESOURCE_TEXT_LENGTH = 5000;

export interface OpenmaicResourceBundleInput {
  nodeName: string;
  resources: ResourceItem[];
  branchContent?: string;
}

export interface OpenmaicResourceBundle {
  text: string;
  sourceResourceIds: number[];
}

export interface OpenmaicClassroomStartState {
  hasNode: boolean;
  hasClassroomUrl: boolean;
  classroomLoading: boolean;
  isReviewMode: boolean;
  isBranch?: boolean;
}

function readMetadataString(resource: ResourceItem, keys: string[]): string {
  const metadata = resource.metadata_json || {};
  for (const key of keys) {
    const value = metadata[key];
    if (typeof value === "string" && value.trim()) return value.trim();
  }
  return "";
}

function truncateText(value: string, maxLength = MAX_RESOURCE_TEXT_LENGTH): string {
  const text = value.trim();
  if (text.length <= maxLength) return text;
  return `${text.slice(0, maxLength)}\n[truncated]`;
}

function resourceContentForOpenmaic(resource: ResourceItem): string {
  if (resource.resource_type === "video") {
    const videoUrl = getResourceVideoUrl(resource);
    if (videoUrl) return `Video URL: ${videoUrl}`;
  }
  return truncateText(resource.content || "");
}

export function getOpenmaicClassroomUrl(resource?: ResourceItem | null): string {
  if (!resource || resource.resource_type !== OPENMAIC_CLASSROOM_RESOURCE_TYPE) return "";
  const classroomId = readMetadataString(resource, ["classroom_id", "classroomId", "id"]);
  const metadataUrl = readMetadataString(resource, ["classroom_url", "classroomUrl", "url"]);
  return resolveClassroomUrl({
    classroomId,
    url: metadataUrl || (resource.content || "").trim(),
  });
}

export function findOpenmaicClassroomResource(resources: ResourceItem[]): ResourceItem | null {
  return resources.find((resource) => Boolean(getOpenmaicClassroomUrl(resource))) || null;
}

export function canStartOpenmaicClassroom(state: OpenmaicClassroomStartState): boolean {
  return Boolean(
    state.hasNode
    && !state.hasClassroomUrl
    && !state.classroomLoading
    && !state.isReviewMode,
  );
}

export function buildOpenmaicResourceBundle(input: OpenmaicResourceBundleInput): OpenmaicResourceBundle {
  const sourceResources = input.resources.filter((resource) => {
    if (resource.resource_type === OPENMAIC_CLASSROOM_RESOURCE_TYPE) return false;
    return Boolean(resourceContentForOpenmaic(resource));
  });

  const lines = [
    `Knowledge node: ${input.nodeName}`,
    "Use the following generated learning resources as the source material for an interactive OpenMAIC classroom.",
  ];

  for (const resource of sourceResources) {
    const label = RESOURCE_LABELS[resource.resource_type] || resource.resource_type;
    lines.push(
      "",
      `## ${label}: ${resource.title}`,
      resourceContentForOpenmaic(resource),
    );
  }

  if (input.branchContent?.trim()) {
    lines.push("", "## personalized reinforcement material", truncateText(input.branchContent));
  }

  return {
    text: lines.join("\n"),
    sourceResourceIds: sourceResources.map((resource) => resource.id),
  };
}
