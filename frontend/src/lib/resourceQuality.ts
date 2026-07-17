export interface QualityResourceLike {
  metadata_json?: Record<string, unknown> | null;
}

export interface ResourceQualityBadge {
  score: number;
  level: string;
  levelLabel: string;
  text: string;
  tone: "excellent" | "good" | "warning" | "danger" | "neutral";
}

export interface ResourceQualityDimension {
  key: string;
  label: string;
  score: number;
}

export interface ResourceQualitySummary {
  scoreText: string;
  levelText: string;
  riskText: string;
  summary: string;
  dimensions: ResourceQualityDimension[];
}

const LEVEL_LABELS: Record<string, string> = {
  excellent: "优秀",
  good: "良好",
  pass: "合格",
  fair: "一般",
  warning: "需复核",
  poor: "较低",
  risk: "高风险",
};

const RISK_LABELS: Record<string, string> = {
  low: "低",
  medium: "中",
  high: "高",
  unknown: "未知",
  none: "未发现明显风险",
  review: "需复核",
};

const DIMENSION_LABELS: Record<string, string> = {
  accuracy: "准确性",
  completeness: "完整性",
  factual_grounding: "事实依据",
  knowledge_alignment: "知识点匹配",
  personalization: "个性化匹配",
  format_validity: "格式规范",
  learning_value: "学习价值",
  pedagogy: "教学设计",
  clarity: "表达清晰",
  usability: "可用性",
  hallucination_control: "幻觉防控",
};

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : {};
}

function toScore(value: unknown): number | null {
  const number = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(number)) return null;
  return Math.max(0, Math.min(100, Math.round(number)));
}

function qualityMetadata(resource: QualityResourceLike) {
  const metadata = asRecord(resource.metadata_json);
  const evaluation = asRecord(metadata.quality_evaluation);
  const score = toScore(metadata.quality_score ?? evaluation.score ?? evaluation.total_score);
  if (score == null) return null;
  const level = String(metadata.quality_level || evaluation.level || scoreToLevel(score));
  return { metadata, evaluation, score, level };
}

function scoreToLevel(score: number) {
  if (score >= 90) return "excellent";
  if (score >= 80) return "good";
  if (score >= 70) return "pass";
  if (score >= 60) return "fair";
  return "poor";
}

function levelTone(score: number, level: string): ResourceQualityBadge["tone"] {
  if (level === "risk" || score < 60) return "danger";
  if (level === "warning" || score < 70) return "warning";
  if (score >= 90) return "excellent";
  if (score >= 80) return "good";
  return "neutral";
}

function evaluationSummary(evaluation: Record<string, unknown>) {
  const value = evaluation.summary || evaluation.overall_comment || evaluation.comment || evaluation.feedback;
  return typeof value === "string" ? value.trim() : "";
}

function hallucinationRisk(evaluation: Record<string, unknown>, metadata: Record<string, unknown>) {
  const risks = evaluation.hallucination_risks;
  if (Array.isArray(risks)) {
    if (risks.length === 0) return RISK_LABELS.none;
    return RISK_LABELS.review;
  }
  const risk = String(evaluation.hallucination_risk || metadata.hallucination_risk || "unknown");
  return RISK_LABELS[risk] || risk;
}

function qualityDimensions(evaluation: Record<string, unknown>): ResourceQualityDimension[] {
  const dimensions = asRecord(evaluation.dimensions || evaluation.dimension_scores);
  return Object.entries(dimensions)
    .map(([key, value]) => ({ key, label: DIMENSION_LABELS[key] || key, score: toScore(value) }))
    .filter((item): item is ResourceQualityDimension => item.score != null)
    .slice(0, 4);
}

export function buildResourceQualityBadge(resource: QualityResourceLike): ResourceQualityBadge | null {
  const quality = qualityMetadata(resource);
  if (!quality) return null;
  const levelLabel = LEVEL_LABELS[quality.level] || quality.level;
  return {
    score: quality.score,
    level: quality.level,
    levelLabel,
    text: `质量 ${quality.score} 分`,
    tone: levelTone(quality.score, quality.level),
  };
}

export function buildResourceQualitySummary(resource: QualityResourceLike): ResourceQualitySummary | null {
  const quality = qualityMetadata(resource);
  if (!quality) return null;
  return {
    scoreText: `资源质量评分 ${quality.score} 分`,
    levelText: LEVEL_LABELS[quality.level] || quality.level,
    riskText: `幻觉风险：${hallucinationRisk(quality.evaluation, quality.metadata)}`,
    summary: evaluationSummary(quality.evaluation),
    dimensions: qualityDimensions(quality.evaluation),
  };
}
