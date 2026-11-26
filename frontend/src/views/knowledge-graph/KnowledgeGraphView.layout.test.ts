import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const viewSource = readFileSync(resolve(__dirname, "KnowledgeGraphView.vue"), "utf8");

describe("KnowledgeGraphView course handling", () => {
  it("does not hardcode course id 1", () => {
    expect(viewSource).not.toContain("ref(1)");
    expect(viewSource).toContain("useCourseStore");
  });

  it("prompts for a course when none is available", () => {
    expect(viewSource).toContain("还没有选择课程");
    expect(viewSource).toContain('router.push("/courses")');
  });
});
