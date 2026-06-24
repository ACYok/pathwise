import { describe, expect, it } from "vitest";
import { getVideoGenerationFeedback } from "./resourceGeneration";

describe("getVideoGenerationFeedback", () => {
  it("returns retryable feedback for failed video generation", () => {
    const feedback = getVideoGenerationFeedback({
      status: "error",
      tasks: { video: "error" },
      task_errors: { video: "Remotion render failed" },
    });

    expect(feedback.kind).toBe("error");
    expect(feedback.canRetry).toBe(true);
    expect(feedback.title).toBe("视频生成失败");
    expect(feedback.description).toContain("Remotion render failed");
  });

  it("returns retryable feedback for stale video generation", () => {
    const feedback = getVideoGenerationFeedback({
      status: "stale",
      tasks: { video: "running" },
      stale_tasks: ["video"],
    });

    expect(feedback.kind).toBe("stale");
    expect(feedback.canRetry).toBe(true);
    expect(feedback.title).toBe("视频生成超时");
  });
});
