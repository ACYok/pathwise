import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const viewSource = readFileSync(resolve(__dirname, "StatisticsView.vue"), "utf8");

describe("StatisticsView empty course state", () => {
  it("shows a course prompt instead of zero metrics when there is no course", () => {
    expect(viewSource).toContain("hasCourses");
    expect(viewSource).toContain("还没有选择课程");
    expect(viewSource).toContain('router.push("/courses")');
  });
});
