import { describe, expect, it, vi } from "vitest";
import { dispatchTutorStreamEvent, type TutorChatCallbacks } from "./tutor";

describe("dispatchTutorStreamEvent", () => {
  it("dispatches structured guidance and multimodal tutor evidence events", () => {
    const callbacks: TutorChatCallbacks = {
      onToken: vi.fn(),
      onDone: vi.fn(),
      onSources: vi.fn(),
      onGuidance: vi.fn(),
      onMultimodalCards: vi.fn(),
      onCaseEvidence: vi.fn(),
      onError: vi.fn(),
    };

    dispatchTutorStreamEvent("guidance", {
      style: "socratic",
      question_type: "exercise",
      socratic_prompts: ["你先判断题目在问概念、条件还是结论？"],
      steps: [{ title: "定位误解", detail: "先让学生说出自己的判断依据。" }],
      next_steps: ["完成同类题"],
    }, callbacks);
    dispatchTutorStreamEvent("multimodal_cards", [
      {
        resource_id: 12,
        resource_type: "video",
        modality: "video",
        title: "90 秒讲解",
        summary: "用短视频复盘题目条件。",
        preview_format: "media",
        preview_text: "点击打开已生成的视频讲解资源。",
        action_label: "打开视频",
      },
    ], callbacks);
    dispatchTutorStreamEvent("case_evidence", {
      total_cases: 5,
      matched_case_ids: ["exercise-remediation"],
    }, callbacks);

    expect(callbacks.onGuidance).toHaveBeenCalledWith(expect.objectContaining({
      style: "socratic",
      question_type: "exercise",
    }));
    expect(callbacks.onMultimodalCards).toHaveBeenCalledWith([
      expect.objectContaining({
        modality: "video",
        resource_type: "video",
        preview_format: "media",
        action_label: "打开视频",
      }),
    ]);
    expect(callbacks.onCaseEvidence).toHaveBeenCalledWith(expect.objectContaining({
      total_cases: 5,
    }));
  });
});
