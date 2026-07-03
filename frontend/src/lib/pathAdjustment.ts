import type { PathAdjustment } from "@/api/path";

export function getPathAdjustmentSuccessMessage(adjustment: PathAdjustment): string {
  return adjustment.adjustment?.summary || adjustment.summary || "学习路径已调整";
}
