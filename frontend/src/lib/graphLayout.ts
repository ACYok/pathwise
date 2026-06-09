import type { GraphEdge, GraphNode } from "@/api/knowledgeGraph";

export interface GraphPoint {
  x: number;
  y: number;
}

const LAYER_X_START = 180;
const LAYER_X_GAP = 1100;
const MIN_NODE_Y_GAP = 360;
const REPULSION_ITERATIONS = 120;

export function layoutDependencyGraph(nodes: GraphNode[], edges: GraphEdge[]): Record<string, GraphPoint> {
  const nodeIds = new Set(nodes.map((node) => node.id));
  const prereqEdges = edges.filter((edge) =>
    edge.relation === "prerequisite_of" &&
    nodeIds.has(edge.source) &&
    nodeIds.has(edge.target)
  );
  const incoming = new Map<string, string[]>();
  const outgoing = new Map<string, string[]>();
  for (const node of nodes) {
    incoming.set(node.id, []);
    outgoing.set(node.id, []);
  }
  for (const edge of prereqEdges) {
    incoming.get(edge.target)?.push(edge.source);
    outgoing.get(edge.source)?.push(edge.target);
  }

  const layers = new Map<string, number>();
  const visiting = new Set<string>();

  function layerOf(nodeId: string): number {
    const existing = layers.get(nodeId);
    if (existing !== undefined) return existing;
    if (visiting.has(nodeId)) return 0;
    visiting.add(nodeId);
    const parents = incoming.get(nodeId) || [];
    const layer = parents.length ? Math.max(...parents.map((parent) => layerOf(parent))) + 1 : 0;
    visiting.delete(nodeId);
    layers.set(nodeId, layer);
    return layer;
  }

  for (const node of nodes) {
    layerOf(node.id);
  }

  const grouped = new Map<number, GraphNode[]>();
  for (const node of nodes) {
    const layer = layers.get(node.id) || 0;
    const group = grouped.get(layer) || [];
    group.push(node);
    grouped.set(layer, group);
  }

  const positions: Record<string, GraphPoint> = {};

  for (const [layer, group] of grouped.entries()) {
    group.sort((a, b) =>
      (a.chapter_name || "").localeCompare(b.chapter_name || "", "zh-CN") ||
      a.name.localeCompare(b.name, "zh-CN")
    );
    const yPositions = spreadLayerVertically(group);
    group.forEach((node, index) => {
      positions[node.id] = {
        x: LAYER_X_START + layer * LAYER_X_GAP,
        y: yPositions[index],
      };
    });
  }

  return positions;
}

function spreadLayerVertically(group: GraphNode[]): number[] {
  if (group.length === 1) return [0];

  const centerOffset = (group.length - 1) / 2;
  const positions = group.map((node, index) =>
    (index - centerOffset) * MIN_NODE_Y_GAP + stableJitter(node.id, 120)
  );

  for (let iteration = 0; iteration < REPULSION_ITERATIONS; iteration++) {
    positions.sort((a, b) => a - b);
    for (let index = 1; index < positions.length; index++) {
      const delta = positions[index] - positions[index - 1];
      if (delta >= MIN_NODE_Y_GAP) continue;
      const push = (MIN_NODE_Y_GAP - delta) / 2;
      positions[index - 1] -= push;
      positions[index] += push;
    }
  }

  return positions;
}

function stableJitter(value: string, range: number): number {
  let hash = 0;
  for (let index = 0; index < value.length; index++) {
    hash = (hash * 31 + value.charCodeAt(index)) >>> 0;
  }
  return (hash % (range * 2 + 1)) - range;
}
