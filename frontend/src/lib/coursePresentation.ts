import type { CourseItem } from "@/api/courses";

/**
 * 课程展示辅助：我的课程 / 发现页过滤与文案格式化。
 * 服务端列表接口已按同样规则过滤，这里作为前端兜底与单元测试锚点。
 */

/** 我的课程：我创建的或已选课的课程，归档课程不出现 */
export function filterMyCourses(courses: CourseItem[]): CourseItem[] {
  return courses.filter(
    (course) =>
      (course.is_owner === true || course.is_enrolled === true) &&
      course.status !== "archived",
  );
}

/** 发现页课程：仅公开 + 已发布 */
export function filterDiscoverCourses(courses: CourseItem[]): CourseItem[] {
  return courses.filter(
    (course) =>
      course.visibility === "public" && course.status === "published",
  );
}

/** 归档课程列表：仅保留已归档状态（后端已按 owner/admin 范围过滤，这里作为兜底） */
export function filterArchivedCourses(courses: CourseItem[]): CourseItem[] {
  return courses.filter((course) => course.status === "archived");
}

/** 学员数可读格式：0 → "暂无学员"，1000 → "1k 学员"，1200 → "1.2k 学员" */
export function formatLearnerCount(count: number): string {
  if (!Number.isFinite(count) || count <= 0) return "暂无学员";
  if (count >= 1000) {
    const k = count / 1000;
    const text = k >= 10 ? String(Math.round(k)) : k.toFixed(1).replace(/\.0$/, "");
    return `${text}k 学员`;
  }
  return `${count} 学员`;
}

const COURSE_STATUS_LABELS: Record<string, string> = {
  draft: "草稿",
  published: "已发布",
  archived: "已归档",
};

/** 课程状态中文标签，未知状态原样返回 */
export function formatCourseStatus(status: string): string {
  return COURSE_STATUS_LABELS[status] || status;
}
