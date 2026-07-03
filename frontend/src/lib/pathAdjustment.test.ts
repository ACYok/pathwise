import { describe, expect, it } from "vitest";
import { getPathAdjustmentSuccessMessage } from "./pathAdjustment";

describe("path adjustment UI helpers", () => {
  it("uses the nested adjustment summary returned by the backend", () => {
    expect(getPathAdjustmentSuccessMessage({
      adjusted: true,
      adjustment: {
        adjusted: true,
        summary: "RL policy recalculated the remaining learning sequence.",
      },
    })).toBe("RL policy recalculated the remaining learning sequence.");
  });

  it("falls back to the default success message when no summary is returned", () => {
    expect(getPathAdjustmentSuccessMessage({ adjusted: true })).toBe("学习路径已调整");
  });
});
