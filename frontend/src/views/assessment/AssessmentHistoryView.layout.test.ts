import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const viewSource = readFileSync(resolve(__dirname, "AssessmentHistoryView.vue"), "utf8");

describe("AssessmentHistoryView empty course state", () => {
  it("keeps the page usable without a course", () => {
    expect(viewSource).toContain("还没有选择课程");
    expect(viewSource).toContain('router.push("/courses")');
    expect(viewSource).not.toContain('message.warning("请先选择课程")');
  });

  it("distinguishes a failed course list from an empty one", () => {
    expect(viewSource).toContain("coursesLoaded");
    expect(viewSource).toContain("课程列表加载失败");
  });
});
