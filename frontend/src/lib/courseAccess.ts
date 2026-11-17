import type { CourseItem } from "@/api/courses";

/**
 * 是否允许编辑课程内容（教材 / 知识点 / 资源 / 知识图谱）。
 * 以服务端返回的 can_manage 为准（课程创建者或管理员）。
 */
export function canEditCourseContent(course: CourseItem | null): boolean {
  return course?.can_manage === true;
}
