import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const entrySource = readFileSync(resolve(__dirname, "StudyCenterEntryView.vue"), "utf8");
const learningSource = readFileSync(resolve(__dirname, "LearningView.vue"), "utf8");

describe("learning entries without a course", () => {
  it("study center links to the course center when no course is available", () => {
    expect(entrySource).toContain("还没有选择课程");
    expect(entrySource).toContain('router.push("/courses")');
  });

  it("learning view prompts for a course instead of the planning button", () => {
    expect(learningSource).toContain("hasCourses");
    expect(learningSource).toContain("还没有选择课程");
  });
});
