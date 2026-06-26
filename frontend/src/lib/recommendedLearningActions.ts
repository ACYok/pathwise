import type { CourseAssessmentResult } from "@/api/assessment";
import type { PathNode } from "@/api/path";
import { buildNodeStudyLocation, isCompletedLearningNode, type NodeStudyLocation } from "./learningNodeMode";

export type RecommendedLearningActionKind = "review" | "practice" | "weakness";

export interface RecommendedLearningAction {
  kind: RecommendedLearningActionKind;
  title: string;
  cta: string;
  description: string;
  node: PathNode | null;
  location: NodeStudyLocation | null;
  weakness?: string;
}

export interface RecommendedLearningActionInput {
  courseId: number;
  nodes: PathNode[];
  assessment: CourseAssessmentResult | null;
}

function normalize(value: string | null | undefined): string {
  return (value || "").trim().toLowerCase();
}

function getWeaknessAreas(assessment: CourseAssessmentResult | null): string[] {
  return (assessment?.weakness_areas || []).map((item) => item.trim()).filter(Boolean);
}

function nodeSearchText(node: PathNode): string {
  return normalize([
    node.knowledge_node_id,
    node.knowledge_node_name,
    node.category,
    node.chapter_name,
    node.description,
    node.personalization_reason,
    node.remediation_strategy,
    node.task_profile?.task_title,
    ...(node.task_profile?.action_steps || []),
  ].filter(Boolean).join(" "));
}

function matchesWeakness(node: PathNode, weaknessAreas: string[]): boolean {
  const text = nodeSearchText(node);
  return weaknessAreas.some((area) => text.includes(normalize(area)));
}

function findLatestCompletedNode(nodes: PathNode[]): PathNode | null {
  return [...nodes]
    .filter(isCompletedLearningNode)
    .sort((a, b) => b.order_index - a.order_index)[0] || null;
}

function findCurrentNode(nodes: PathNode[]): PathNode | null {
  return nodes.find((node) => node.status === "active" || node.status === "branching")
    || nodes.find((node) => node.status !== "locked" && !isCompletedLearningNode(node))
    || null;
}

function findWeaknessCompletedNode(nodes: PathNode[], weaknessAreas: string[]): PathNode | null {
  return [...nodes]
    .filter((node) => isCompletedLearningNode(node) && matchesWeakness(node, weaknessAreas))
    .sort((a, b) => b.order_index - a.order_index)[0] || null;
}

function firstWeakness(assessment: CourseAssessmentResult | null): string | undefined {
  return getWeaknessAreas(assessment)[0];
}

export function buildRecommendedLearningActions({
  courseId,
  nodes,
  assessment,
}: RecommendedLearningActionInput): RecommendedLearningAction[] {
  const weaknessAreas = getWeaknessAreas(assessment);
  const currentNode = findCurrentNode(nodes);
  const latestCompletedNode = findLatestCompletedNode(nodes);
  const weaknessCompletedNode = findWeaknessCompletedNode(nodes, weaknessAreas);
  const weakness = firstWeakness(assessment);

  const reviewNode = weaknessCompletedNode || latestCompletedNode || currentNode;
  const practiceNode = currentNode || latestCompletedNode;
  const weaknessNode = currentNode || weaknessCompletedNode || latestCompletedNode;

  return [
    {
      kind: "review",
      title: "复习当前知识点的核心概念",
      cta: "去复习",
      description: reviewNode
        ? `回到「${reviewNode.knowledge_node_name}」巩固概念`
        : "回顾最近已学内容",
      node: reviewNode || null,
      location: reviewNode ? buildNodeStudyLocation(courseId, reviewNode) : null,
      weakness,
    },
    {
      kind: "practice",
      title: "完成 2 道针对性练习",
      cta: "开始练习",
      description: practiceNode
        ? `进入「${practiceNode.knowledge_node_name}」实践练习`
        : "完成当前路径练习",
      node: practiceNode || null,
      location: practiceNode ? buildNodeStudyLocation(courseId, practiceNode, { stage: "practice" }) : null,
      weakness,
    },
    {
      kind: "weakness",
      title: "查看测验薄弱项解析",
      cta: "查看",
      description: weakness
        ? `聚焦「${weakness}」的评估解析`
        : "查看最近评估中的薄弱环节",
      node: weaknessNode || null,
      location: weaknessNode
        ? buildNodeStudyLocation(courseId, weaknessNode, {
            stage: "assessment",
            focus: "weakness",
            ...(weakness ? { weakness } : {}),
          })
        : null,
      weakness,
    },
  ];
}
