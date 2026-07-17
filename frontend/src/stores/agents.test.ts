import { beforeEach, describe, expect, it } from "vitest";
import { createPinia, setActivePinia } from "pinia";
import { useAgentStore } from "./agents";

describe("agents store", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
  });

  it("preserves pipeline tools and memory when a live event updates an agent", () => {
    const store = useAgentStore();
    store.agents.set("resource_quality_evaluator", {
      agent_id: "resource_quality_evaluator",
      name: "资源质量评估Agent",
      description: "调用独立外部模型对生成资源进行质量评分和幻觉风险审查",
      status: "idle",
      icon: "audit",
      group: "resource",
      pipeline_order: 8,
      tools: ["external_llm_evaluator", "quality_rubric", "hallucination_risk_checker"],
      memory: ["resource_generation_history", "quality_evaluation_reports", "student_profile"],
    });

    store.handleAgentEvent({
      run_id: "run-1",
      agent_id: "resource_quality_evaluator",
      event_type: "progress",
      status: "done",
      step: "quality_complete",
      message: "评分完成",
      timestamp: 1,
    });

    expect(store.agents.get("resource_quality_evaluator")?.tools).toEqual([
      "external_llm_evaluator",
      "quality_rubric",
      "hallucination_risk_checker",
    ]);
    expect(store.agents.get("resource_quality_evaluator")?.memory).toContain("quality_evaluation_reports");
  });
});
