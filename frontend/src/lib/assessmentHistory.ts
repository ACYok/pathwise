import type { AssessmentHistoryItem, AssessmentHistorySummary } from "@/api/assessment";

export type AssessmentHistoryStatusFilter = "all" | "passed" | "reinforcement" | "course";

export interface AssessmentHistoryFilters {
  status: AssessmentHistoryStatusFilter;
  keyword: string;
}

function normalize(value: string): string {
  return value.trim().toLowerCase();
}

export function filterAssessmentHistoryItems(
  items: AssessmentHistoryItem[],
  filters: AssessmentHistoryFilters,
): AssessmentHistoryItem[] {
  const keyword = normalize(filters.keyword);

  return items.filter((item) => {
    if (filters.status === "passed" && item.passed !== true) return false;
    if (filters.status === "reinforcement" && item.passed !== false) return false;
    if (filters.status === "course" && item.kind !== "course") return false;

    if (!keyword) return true;

    const haystack = [
      item.title,
      item.status_label,
      item.attempt_label,
      item.recommendation,
      ...item.weak_points,
      ...item.strength_areas,
    ].join(" ").toLowerCase();

    return haystack.includes(keyword);
  });
}

export function summarizeAssessmentStatus(summary: AssessmentHistorySummary): string {
  if (!summary.total_count) return "暂无评估记录";
  return `${summary.total_count} 次评估 · 平均 ${summary.average_score ?? "-"} 分`;
}
