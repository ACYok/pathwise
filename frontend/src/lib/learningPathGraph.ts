import type { GraphData, GraphEdge, GraphNode } from "@/api/knowledgeGraph";
import type { CandidateNode, LearningPath, PathNode } from "@/api/path";

interface BuildLearningPathGraphOptions {
  path: LearningPath | null;
  graph: GraphData;
  currentNodeId?: string | null;
  limit?: number;
  courseId?: number;
}

export type LearningPathRouteStatus = "review" | "learning" | "reinforcement" | "locked" | "candidate";

export interface LearningPathRouteNode {
  id: string;
  pathNodeId?: number;
  branchId?: number | null;
  sequence: number;
  label: string;
  fullLabel: string;
  category: string;
  status: LearningPathRouteStatus;
  strategy?: string;
  durationMinutes?: number;
  reason?: string;
  x: number;
  y: number;
}

export interface LearningPathRouteEdge {
  id: string;
  source: string;
  target: string;
  path: string;
  labelX: number;
  labelY: number;
}

export interface LearningPathRouteData {
  nodes: LearningPathRouteNode[];
  edges: LearningPathRouteEdge[];
  width: number;
  height: number;
}

const finishedStatuses = new Set(["passed", "completed", "branch_passed"]);
const learningStatuses = new Set(["active"]);
const slugPattern = /^[a-z0-9]+(?:[-_][a-z0-9]+)+$/i;

export function buildLearningPathGraph({
  path,
  graph,
  currentNodeId,
  limit = 8,
  courseId,
}: BuildLearningPathGraphOptions): GraphData {
  if (!path) return { nodes: [], edges: [] };

  const graphNodeMap = new Map(graph.nodes.map((node) => [node.id, node]));
  const pendingNodes = getVisiblePathNodes(path, currentNodeId, limit)
    .filter((node) => isKnownToGraph(node.knowledge_node_id, graphNodeMap));
  const remainingSlots = Math.max(0, limit - pendingNodes.length);
  const visibleCandidates = (path.candidate_nodes || [])
    .filter((node) => isKnownToGraph(node.knowledge_node_id, graphNodeMap))
    .slice(0, remainingSlots);

  const nodes = [
    ...pendingNodes.map((node, index) => pathNodeToGraphNode(node, graphNodeMap, courseId ?? path.course_id, index)),
    ...visibleCandidates.map((node, index) =>
      candidateToGraphNode(node, graphNodeMap, courseId ?? path.course_id, pendingNodes.length + index),
    ),
  ];
  const ids = nodes.map((node) => node.id);

  return {
    nodes,
    edges: buildSequentialEdges(ids),
  };
}

export function buildLearningPathRoute({
  path,
  graph,
  currentNodeId,
  limit = 8,
}: BuildLearningPathGraphOptions): LearningPathRouteData {
  if (!path) return { nodes: [], edges: [], width: 860, height: 320 };

  const graphNodeMap = new Map(graph.nodes.map((node) => [node.id, node]));
  const pendingNodes = getVisiblePathNodes(path, currentNodeId, limit)
    .filter((node) => isKnownToGraph(node.knowledge_node_id, graphNodeMap));
  const remainingSlots = Math.max(0, limit - pendingNodes.length);
  const visibleCandidates = (path.candidate_nodes || [])
    .filter((node) => isKnownToGraph(node.knowledge_node_id, graphNodeMap))
    .slice(0, remainingSlots);
  const rawNodes = [
    ...pendingNodes.map((node, index) => pathNodeToRouteNode(node, graphNodeMap, index)),
    ...visibleCandidates.map((node, index) => candidateToRouteNode(node, graphNodeMap, pendingNodes.length + index)),
  ];

  const width = Math.max(760, rawNodes.length * 190 + 120);
  const height = 340;
  const yLanes = [122, 228, 154, 252];
  const nodes = rawNodes.map((node, index) => ({
    ...node,
    x: 86 + index * 190,
    y: yLanes[index % yLanes.length],
  }));

  return {
    nodes,
    edges: buildRouteEdges(nodes),
    width,
    height,
  };
}

function isKnownToGraph(nodeId: string, graphNodeMap: Map<string, GraphNode>): boolean {
  return graphNodeMap.size === 0 || graphNodeMap.has(nodeId);
}
function getVisiblePathNodes(path: LearningPath, currentNodeId?: string | null, limit = 8) {
  const orderedNodes = [...path.nodes].sort((a, b) => a.order_index - b.order_index || a.id - b.id);
  const foundIndex = currentNodeId
    ? orderedNodes.findIndex((node) => node.knowledge_node_id === currentNodeId)
    : 0;
  if (foundIndex < 0) return orderedNodes.slice(0, limit);

  const contextBeforeCurrent = Math.max(0, Math.floor(limit / 2) - 1);
  const maxStartIndex = Math.max(0, orderedNodes.length - limit);
  const startIndex = Math.min(Math.max(0, foundIndex - contextBeforeCurrent), maxStartIndex);
  return orderedNodes.slice(startIndex, startIndex + limit);
}

function getPathNodeMastery(node: PathNode) {
  if (finishedStatuses.has(node.status)) return { score: 100, status: "mastered" };
  if (learningStatuses.has(node.status)) return { score: 50, status: "learning" };
  return { score: 0, status: "not_started" };
}

function pathNodeToGraphNode(
  node: PathNode,
  graphNodeMap: Map<string, GraphNode>,
  courseId: number,
  index: number,
): GraphNode {
  const graphNode = graphNodeMap.get(node.knowledge_node_id);
  const name = resolveDisplayName(
    [node.task_profile?.task_title, node.knowledge_node_name, graphNode?.name],
    index,
  );
  const mastery = getPathNodeMastery(node);
  return {
    id: node.knowledge_node_id,
    name,
    category: node.category || graphNode?.category || "concept",
    description: node.description || graphNode?.description || "",
    course_id: graphNode?.course_id ?? courseId,
    chapter_name: node.chapter_name || graphNode?.chapter_name || "",
    chapter_order: graphNode?.chapter_order ?? node.order_index,
    mastery_score: mastery.score,
    mastery_status: mastery.status,
  };
}

function candidateToGraphNode(
  node: CandidateNode,
  graphNodeMap: Map<string, GraphNode>,
  courseId: number,
  index: number,
): GraphNode {
  const graphNode = graphNodeMap.get(node.knowledge_node_id);
  const name = resolveDisplayName(
    [node.task_profile?.task_title, node.name, graphNode?.name],
    index,
  );
  return {
    id: node.knowledge_node_id,
    name,
    category: node.category || graphNode?.category || "concept",
    description: graphNode?.description || node.reason || "",
    course_id: graphNode?.course_id ?? courseId,
    chapter_name: graphNode?.chapter_name || "",
    chapter_order: graphNode?.chapter_order ?? 999,
    mastery_score: 0,
    mastery_status: "not_started",
  };
}

function pathNodeToRouteNode(
  node: PathNode,
  graphNodeMap: Map<string, GraphNode>,
  index: number,
): Omit<LearningPathRouteNode, "x" | "y"> {
  const graphNode = graphNodeMap.get(node.knowledge_node_id);
  const baseLabel = resolveDisplayName(
    [node.task_profile?.task_title, node.knowledge_node_name, graphNode?.name],
    index,
  );
  const isReview = finishedStatuses.has(node.status);
  const isReinforcement = node.status === "branching";
  const fullLabel = isReinforcement ? `补强练习：${baseLabel}` : baseLabel;
  return {
    id: node.knowledge_node_id,
    pathNodeId: node.id,
    branchId: node.branch_id,
    sequence: node.order_index + 1,
    label: compactLabel(fullLabel),
    fullLabel,
    category: isReinforcement ? "reinforcement" : node.category || graphNode?.category || "concept",
    status: isReview ? "review" : isReinforcement ? "reinforcement" : learningStatuses.has(node.status) ? "learning" : "locked",
    strategy: isReinforcement ? "reinforce" : node.personalization_strategy || node.task_profile?.task_type,
    durationMinutes: node.suggested_duration_minutes,
    reason: isReinforcement
      ? node.remediation_strategy || node.task_profile?.failure_policy?.next_action || node.personalization_reason || node.adjustment_reason || ""
      : node.personalization_reason || node.adjustment_reason || "",
  };
}

function candidateToRouteNode(
  node: CandidateNode,
  graphNodeMap: Map<string, GraphNode>,
  index: number,
): Omit<LearningPathRouteNode, "x" | "y"> {
  const graphNode = graphNodeMap.get(node.knowledge_node_id);
  const fullLabel = resolveDisplayName(
    [node.task_profile?.task_title, node.name, graphNode?.name],
    index,
  );
  return {
    id: node.knowledge_node_id,
    sequence: node.order_index + 1,
    label: compactLabel(fullLabel),
    fullLabel,
    category: node.category || graphNode?.category || "concept",
    status: "candidate",
    strategy: node.personalization_strategy || node.task_profile?.task_type,
    durationMinutes: node.suggested_duration_minutes,
    reason: node.personalization_reason || node.reason || "",
  };
}

function resolveDisplayName(candidates: Array<string | undefined | null>, index: number): string {
  for (const candidate of candidates) {
    const name = candidate?.trim();
    if (name && !looksLikeTechnicalId(name)) return name;
  }
  return `知识点 ${index + 1}`;
}

function looksLikeTechnicalId(value: string): boolean {
  return slugPattern.test(value) || value.length > 24 && /^[a-z0-9_-]+$/i.test(value);
}

function compactLabel(label: string): string {
  return label.length > 10 ? `${label.slice(0, 10)}...` : label;
}

function buildSequentialEdges(ids: string[]): GraphEdge[] {
  return ids.slice(0, -1).map((source, index) => ({
    source,
    target: ids[index + 1],
    relation: "prerequisite_of",
    description: "学习路径顺序",
  }));
}

function buildRouteEdges(nodes: LearningPathRouteNode[]): LearningPathRouteEdge[] {
  return nodes.slice(0, -1).map((source, index) => {
    const target = nodes[index + 1];
    const controlOffset = source.y <= target.y ? 48 : -48;
    const startX = source.x + 40;
    const startY = source.y;
    const endX = target.x - 40;
    const endY = target.y;
    const midX = (startX + endX) / 2;
    const path = `M ${startX} ${startY} C ${midX} ${startY + controlOffset}, ${midX} ${endY - controlOffset}, ${endX} ${endY}`;
    return {
      id: `${source.id}->${target.id}`,
      source: source.id,
      target: target.id,
      path,
      labelX: midX,
      labelY: (startY + endY) / 2 - Math.sign(controlOffset) * 20,
    };
  });
}