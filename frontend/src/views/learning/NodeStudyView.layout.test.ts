import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const viewSource = readFileSync(resolve(__dirname, "NodeStudyView.vue"), "utf8");

describe("NodeStudyView resource panel layout", () => {
  it("lets the concept content area own the only vertical scroll region", () => {
    expect(viewSource).toContain(".stage-panel { display: flex;");
    expect(viewSource).toContain(".concept-content { flex: 1 1 auto;");
    expect(viewSource).not.toContain(".concept-content { height: calc(100% - 122px);");
    expect(viewSource).toContain(".markdown-content { min-height: 100%;");
    expect(viewSource).not.toContain(".markdown-content { height: 100%; max-height: none; overflow: auto;");
  });

  it("routes OpenMAIC classroom generation through the backend classroom API", () => {
    expect(viewSource).toContain("@/api/classroom");
    expect(viewSource).toContain("generatePersonalizedClassroom");
    expect(viewSource).toContain("getPersonalizedClassroomStatus");
    expect(viewSource).toContain("recordClassroomEvent");
    expect(viewSource).not.toContain("generateClassroom");
    expect(viewSource).not.toContain("pollClassroomJob");
    expect(viewSource).not.toContain("buildOpenmaicResourceBundle");
    expect(viewSource).not.toContain("saveOpenmaicClassroomResource");
  });

  it("renders detailed classroom generation progress while polling", () => {
    expect(viewSource).toContain("classroom-progress-card");
    expect(viewSource).toContain("classroomProgressPercent");
    expect(viewSource).toContain("classroomProgressStepLabel");
    expect(viewSource).toContain("classroomSceneProgressText");
    expect(viewSource).toContain("<a-progress");
  });

  it("surfaces generated resource quality scores in the node resource panel", () => {
  expect(viewSource).toContain("buildResourceQualityBadge");
  expect(viewSource).toContain("buildResourceQualitySummary");
  expect(viewSource).toContain("resource-quality-panel");
  expect(viewSource).toContain("currentResourceQuality.scoreText");
  expect(viewSource).toContain("quality-chip");
});
});
