import type { CourseItem } from "@/api/courses";

/**
 * 是否允许编辑课程内容（教材 / 知识点 / 资源 / 知识图谱）。
 * 以服务端返回的 can_manage 为准（课程创建者或管理员）；
 * is_owner 作为兜底（历史数据可能缺少 can_manage 字段）。
 */
export function canEditCourseContent(course: CourseItem | null): boolean {
  return course?.can_manage === true || course?.is_owner === true;
}

/** 课程是否已发布（可出现在发现页） */
export function isCoursePublished(course: CourseItem | null): boolean {
  return course?.status === "published";
}

/** 是否允许执行"发布到发现"：可管理课程内容，且当前不是已发布 / 已归档状态 */
export function canPublishCourse(course: CourseItem | null): boolean {
  if (!canEditCourseContent(course)) return false;
  const status = course?.status;
  return status !== "published" && status !== "archived";
}

const READINESS_MISSING_LABELS: Record<string, string> = {
  knowledge_base: "尚未建立课程知识库",
  processed_material: "还没有完成解析的教材",
  knowledge_graph: "知识图谱中还没有知识点",
};

/** 发布就绪缺失项 → 中文提示文案；未知项原样透传 */
export function describeReadinessMissing(missing: string[]): string[] {
  return missing.map((key) => READINESS_MISSING_LABELS[key] || key);
}
