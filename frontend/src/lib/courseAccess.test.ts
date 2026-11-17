import { describe, expect, it } from "vitest";
import type { CourseItem } from "@/api/courses";
import {
  canEditCourseContent,
  canPublishCourse,
  describeReadinessMissing,
  isCoursePublished,
} from "./courseAccess";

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

  it("denies editing when can_manage is missing and not owner", () => {
    expect(canEditCourseContent(baseCourse)).toBe(false);
  });

  it("allows editing for the course owner even without can_manage", () => {
    expect(canEditCourseContent({ ...baseCourse, is_owner: true })).toBe(true);
  });

  it("allows editing when not owner but can_manage is true", () => {
    expect(canEditCourseContent({ ...baseCourse, is_owner: false, can_manage: true })).toBe(true);
  });

  it("denies editing when only enrolled, not owner nor manager", () => {
    expect(canEditCourseContent({ ...baseCourse, is_owner: false, can_manage: false })).toBe(false);
  });

  it("denies editing when can_manage is false", () => {
    expect(canEditCourseContent({ ...baseCourse, can_manage: false })).toBe(false);
  });

  it("allows editing when can_manage is true", () => {
    expect(canEditCourseContent({ ...baseCourse, can_manage: true })).toBe(true);
  });
});

describe("course publish state", () => {
  it("detects published courses", () => {
    expect(isCoursePublished({ ...baseCourse, status: "published" })).toBe(true);
    expect(isCoursePublished({ ...baseCourse, status: "draft" })).toBe(false);
    expect(isCoursePublished(null)).toBe(false);
  });

  it("only managers can publish a draft", () => {
    expect(canPublishCourse({ ...baseCourse, status: "draft", can_manage: true })).toBe(true);
    expect(canPublishCourse({ ...baseCourse, status: "draft", is_owner: true })).toBe(true);
    expect(canPublishCourse({ ...baseCourse, status: "draft", can_manage: false })).toBe(false);
  });

  it("cannot publish an already published or archived course", () => {
    expect(canPublishCourse({ ...baseCourse, status: "published", can_manage: true })).toBe(false);
    expect(canPublishCourse({ ...baseCourse, status: "archived", can_manage: true })).toBe(false);
  });

  it("cannot publish without a course", () => {
    expect(canPublishCourse(null)).toBe(false);
  });
});

describe("publish readiness missing labels", () => {
  it("maps known missing items to Chinese labels", () => {
    expect(
      describeReadinessMissing(["knowledge_base", "processed_material", "knowledge_graph"]),
    ).toEqual(["尚未建立课程知识库", "还没有完成解析的教材", "知识图谱中还没有知识点"]);
  });

  it("passes through unknown items", () => {
    expect(describeReadinessMissing(["unknown_item"])).toEqual(["unknown_item"]);
  });

  it("handles an empty list", () => {
    expect(describeReadinessMissing([])).toEqual([]);
  });
});
