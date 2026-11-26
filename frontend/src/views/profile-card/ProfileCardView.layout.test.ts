import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const viewSource = readFileSync(resolve(__dirname, "ProfileCardView.vue"), "utf8");

describe("ProfileCardView multi-course layout", () => {
  it("loads the user-level profile independently of any course", () => {
    expect(viewSource).toContain("getMyProfile");
    expect(viewSource).toContain("resolveProfileCourseId");
    expect(viewSource).not.toContain('throw new Error("请先创建或选择课程")');
  });

  it("switches course-scoped data with an in-page selector", () => {
    expect(viewSource).toContain("selectedCourseId");
    expect(viewSource).toContain("课程学习表现");
    expect(viewSource).toContain("还没有选择课程");
    expect(viewSource).toContain('router.push("/courses")');
  });

  it("clears stale course data and handles missing dashboards", () => {
    expect(viewSource).toContain("dashboard.value = null");
    expect(viewSource).toContain("选择课程后查看");
    expect(viewSource).toContain("courseStore.fetchCourses");
  });
});
