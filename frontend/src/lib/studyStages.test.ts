import { describe, expect, it } from "vitest";
import { canEnterStudyStage, nextStudyStage } from "./studyStages";

const withClassroom = ["concept", "classroom", "practice", "assessment"];
const withoutClassroom = ["concept", "practice", "assessment"];

describe("study stage gating", () => {
  it("only allows the next unfinished stage", () => {
    expect(canEnterStudyStage(withClassroom, ["concept"], "classroom")).toBe(true);
    expect(canEnterStudyStage(withClassroom, ["concept"], "practice")).toBe(false);
    expect(canEnterStudyStage(withClassroom, ["concept", "classroom"], "practice")).toBe(true);

    expect(canEnterStudyStage(withoutClassroom, ["concept"], "practice")).toBe(true);
    expect(canEnterStudyStage(withoutClassroom, ["concept"], "assessment")).toBe(false);
  });

  it("advances to the next configured stage when classroom is disabled", () => {
    expect(nextStudyStage(withoutClassroom, "concept")).toBe("practice");
    expect(nextStudyStage(withoutClassroom, "practice")).toBe("assessment");
    expect(nextStudyStage(withoutClassroom, "assessment")).toBeNull();
  });

  it("advances through the classroom stage when it is enabled", () => {
    expect(nextStudyStage(withClassroom, "concept")).toBe("classroom");
    expect(nextStudyStage(withClassroom, "classroom")).toBe("practice");
  });
});
