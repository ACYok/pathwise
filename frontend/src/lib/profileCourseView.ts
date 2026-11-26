/** 画像页课程选择：优先当前课程，失效时回退第一门课，无课程返回 null */
export function resolveProfileCourseId(
  courses: Array<{ id: number }>,
  activeCourseId: number,
): number | null {
  if (courses.some((course) => course.id === activeCourseId)) return activeCourseId;
  return courses[0]?.id ?? null;
}
