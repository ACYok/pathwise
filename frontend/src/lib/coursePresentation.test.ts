import { describe, expect, it } from "vitest";
import type { CourseItem } from "@/api/courses";
import {
  filterArchivedCourses,
  filterDiscoverCourses,
  filterMyCourses,
  formatCourseStatus,
  formatLearnerCount,
} from "./coursePresentation";

function makeCourse(overrides: Partial<CourseItem> = {}): CourseItem {
  return {
    id: 1,
    name: "机器学习",
    description: null,
    status: "draft",
    created_at: null,
    visibility: "private",
    ...overrides,
  };
}

describe("filterMyCourses", () => {
  it("splits owned and enrolled courses from discoverable courses", () => {
    const owned = makeCourse({ id: 1, is_owner: true, is_enrolled: true, status: "draft" });
    const enrolled = makeCourse({ id: 2, is_enrolled: true, status: "published", visibility: "public" });
    const stranger = makeCourse({ id: 3, status: "published", visibility: "public" });

    expect(filterMyCourses([owned, enrolled, stranger])).toEqual([owned, enrolled]);
  });

  it("excludes archived courses even when owned or enrolled", () => {
    const ownedArchived = makeCourse({ id: 1, is_owner: true, is_enrolled: true, status: "archived" });
    const enrolledArchived = makeCourse({ id: 2, is_enrolled: true, status: "archived" });

    expect(filterMyCourses([ownedArchived, enrolledArchived])).toEqual([]);
  });

  it("excludes courses without owner or enrollment flags", () => {
    const publicPublished = makeCourse({ id: 1, status: "published", visibility: "public" });

    expect(filterMyCourses([publicPublished])).toEqual([]);
  });
});

describe("filterDiscoverCourses", () => {
  it("splits owned and enrolled courses from discoverable courses", () => {
    const owned = makeCourse({ id: 1, is_owner: true, is_enrolled: true, status: "draft" });
    const strangerPublic = makeCourse({ id: 2, status: "published", visibility: "public" });

    expect(filterDiscoverCourses([owned, strangerPublic])).toEqual([strangerPublic]);
  });

  it("excludes published courses that are not public", () => {
    const privatePublished = makeCourse({ id: 1, status: "published", visibility: "private" });

    expect(filterDiscoverCourses([privatePublished])).toEqual([]);
  });

  it("excludes public courses that are not published", () => {
    const publicDraft = makeCourse({ id: 1, status: "draft", visibility: "public" });
    const publicArchived = makeCourse({ id: 2, status: "archived", visibility: "public" });

    expect(filterDiscoverCourses([publicDraft, publicArchived])).toEqual([]);
  });
});

describe("formatLearnerCount", () => {
  it("renders empty count as 暂无学员", () => {
    expect(formatLearnerCount(0)).toBe("暂无学员");
  });

  it("renders negative or non-finite counts as 暂无学员", () => {
    expect(formatLearnerCount(-1)).toBe("暂无学员");
    expect(formatLearnerCount(Number.NaN)).toBe("暂无学员");
    expect(formatLearnerCount(Number.POSITIVE_INFINITY)).toBe("暂无学员");
  });

  it("renders small counts directly", () => {
    expect(formatLearnerCount(1)).toBe("1 学员");
    expect(formatLearnerCount(999)).toBe("999 学员");
  });

  it("renders thousands in compact k format", () => {
    expect(formatLearnerCount(1000)).toBe("1k 学员");
    expect(formatLearnerCount(1200)).toBe("1.2k 学员");
    expect(formatLearnerCount(1500)).toBe("1.5k 学员");
  });

  it("rounds large counts to whole k", () => {
    expect(formatLearnerCount(10000)).toBe("10k 学员");
    expect(formatLearnerCount(12345)).toBe("12k 学员");
  });
});

describe("filterArchivedCourses", () => {
  it("keeps only archived courses", () => {
    const archived = makeCourse({ id: 1, status: "archived", is_owner: true });
    const published = makeCourse({ id: 2, status: "published" });
    const draft = makeCourse({ id: 3, status: "draft" });

    expect(filterArchivedCourses([archived, published, draft])).toEqual([archived]);
  });

  it("returns an empty list when nothing is archived", () => {
    expect(filterArchivedCourses([makeCourse({ status: "published" })])).toEqual([]);
    expect(filterArchivedCourses([])).toEqual([]);
  });
});

describe("formatCourseStatus", () => {
  it("maps known statuses to Chinese labels", () => {
    expect(formatCourseStatus("draft")).toBe("草稿");
    expect(formatCourseStatus("published")).toBe("已发布");
    expect(formatCourseStatus("archived")).toBe("已归档");
  });

  it("passes through unknown statuses", () => {
    expect(formatCourseStatus("mystery")).toBe("mystery");
  });
});
