import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const viewSource = readFileSync(resolve(__dirname, "LearningView.vue"), "utf8");

describe("LearningView self assessment planning gate", () => {
  it("requires knowledge mastery self assessment before path planning", () => {
    expect(viewSource).toContain("masterySelfAssessmentVisible");
    expect(viewSource).toContain("startPlanningWithSelfAssessment");
    expect(viewSource).toContain("submitSelfAssessmentAndPlan");
    expect(viewSource).toContain("saveSelfAssessment");
    expect(viewSource).toContain("知识点摸底");
    expect(viewSource).toContain("requiresProfileCollection");
    expect(viewSource).toContain("完成画像采集");
    expect(viewSource).toContain("goToProfileCollection");
    expect(viewSource).toContain("@click=\"startPlanningWithSelfAssessment\"");
    expect(viewSource).not.toContain("@click=\"createPath\">开始规划</a-button>");
  });
});
