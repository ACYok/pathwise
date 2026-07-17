import { describe, expect, it } from "vitest";
import {
  buildResourceQualityBadge,
  buildResourceQualitySummary,
  type QualityResourceLike,
} from "./resourceQuality";

const ratedResource: QualityResourceLike = {
  metadata_json: {
    quality_score: 88,
    quality_level: "good",
    quality_evaluation: {
      summary: "内容准确，结构清晰，练习覆盖较好。",
      hallucination_risk: "low",
      dimensions: {
        accuracy: 90,
        personalization: 84,
      },
    },
  },
};

describe("resourceQuality", () => {
  it("builds a visible score badge from resource quality metadata", () => {
    expect(buildResourceQualityBadge(ratedResource)).toEqual({
      score: 88,
      level: "good",
      levelLabel: "良好",
      text: "质量 88 分",
      tone: "good",
    });
  });

  it("builds a compact quality summary for generated resource panels", () => {
    expect(buildResourceQualitySummary(ratedResource)).toEqual({
      scoreText: "资源质量评分 88 分",
      levelText: "良好",
      riskText: "幻觉风险：低",
      summary: "内容准确，结构清晰，练习覆盖较好。",
      dimensions: [
        { key: "accuracy", label: "准确性", score: 90 },
        { key: "personalization", label: "个性化匹配", score: 84 },
      ],
    });
  });

  it("localizes evaluator dimension keys and treats an empty risk list as no obvious hallucination risk", () => {
    const resource: QualityResourceLike = {
      metadata_json: {
        quality_score: 85,
        quality_level: "good",
        quality_evaluation: {
          dimensions: {
            learning_value: 90,
            format_validity: 100,
            personalization: 70,
            factual_grounding: 90,
          },
          hallucination_risks: [],
        },
      },
    };

    expect(buildResourceQualitySummary(resource)).toMatchObject({
      riskText: "幻觉风险：未发现明显风险",
      dimensions: [
        { key: "learning_value", label: "学习价值", score: 90 },
        { key: "format_validity", label: "格式规范", score: 100 },
        { key: "personalization", label: "个性化匹配", score: 70 },
        { key: "factual_grounding", label: "事实依据", score: 90 },
      ],
    });
  });

  it("returns null when no quality score is available", () => {
    expect(buildResourceQualityBadge({ metadata_json: {} })).toBeNull();
    expect(buildResourceQualitySummary({ metadata_json: null })).toBeNull();
  });
});
