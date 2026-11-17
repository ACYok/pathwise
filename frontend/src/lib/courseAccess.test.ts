import { describe, expect, it } from "vitest";
import type { CourseItem } from "@/api/courses";
import { canEditCourseContent } from "./courseAccess";

const baseCourse = {
  id: 1,
  name: "机器学习",
  description: null,
  status: "published",
  created_at: null,
} satisfies CourseItem;

describe("course content edit permission", () => {
  it("denies editing when there is no course", () => {
    expect(canEditCourseContent(null)).toBe(false);
  });

  it("denies editing when can_manage is missing", () => {
    expect(canEditCourseContent(baseCourse)).toBe(false);
  });

  it("denies editing when can_manage is false", () => {
    expect(canEditCourseContent({ ...baseCourse, can_manage: false })).toBe(false);
  });

  it("allows editing when can_manage is true", () => {
    expect(canEditCourseContent({ ...baseCourse, can_manage: true })).toBe(true);
  });
});
