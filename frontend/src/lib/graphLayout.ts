import type { GraphEdge, GraphNode } from "@/api/knowledgeGraph";

export interface GraphPoint {
  x: number;
  y: number;
}

/* ------------------------------------------------------------------ */
/*  Chapter-grouped hierarchical layout                                */
/* ------------------------------------------------------------------ */

const CHAPTER_Y = 0;
const CHAPTER_X_START = 480;
const KP_Y_START = 660;
const GRID_COLS = 3;
const NODE_H_GAP = 400;
const NODE_V_GAP = 460;
const MIN_CHAPTER_X_GAP = 1200;

export interface ChapterGroup {
  chapterName: string;
  chapterOrder: number;
  color: string;
  anchorX: number;
  anchorY: number;
  nodeIds: string[];
}

export interface ChapterGroupedLayout {
  positions: Record<string, GraphPoint>;
  chapters: ChapterGroup[];
}

const chapterLayoutPalette = [
  "#2563eb", "#16a34a", "#f59e0b", "#dc2626",
  "#0891b2", "#7c3aed", "#db2777", "#475569",
];

export function layoutChapterGrouped(
  nodes: GraphNode[],
  _edges: GraphEdge[],
): ChapterGroupedLayout {
  // 1. Group nodes by chapter
  const chapterMap = new Map<string, GraphNode[]>();
  for (const node of nodes) {
    const chapter = node.chapter_name || "未分类";
    if (!chapterMap.has(chapter)) chapterMap.set(chapter, []);
    chapterMap.get(chapter)!.push(node);
  }

  // 2. Determine chapter ordering
  interface ChapterInfo { name: string; order: number }
  const chapterInfos: ChapterInfo[] = [];
  for (const [name, group] of chapterMap) {
    const orderVal = group.find((n) => n.chapter_order != null)?.chapter_order;
    chapterInfos.push({ name, order: orderVal ?? 999 });
  }
  chapterInfos.sort((a, b) => {
    if (a.order !== b.order) return a.order - b.order;
    return a.name.localeCompare(b.name, "zh-CN");
  });

  // 3. Compute chapter width requirements to determine spacing
  const chapterWidths = chapterInfos.map((info) => {
    const count = (chapterMap.get(info.name) || []).length;
    const cols = Math.min(count, GRID_COLS);
    return (cols - 1) * NODE_H_GAP;
  });
  const maxChapterWidth = Math.max(0, ...chapterWidths);
  const chapterGap = Math.max(MIN_CHAPTER_X_GAP, maxChapterWidth + 440);

  // 4. Place chapter headers and knowledge point grids
  const positions: Record<string, GraphPoint> = {};
  const chapters: ChapterGroup[] = [];

  chapterInfos.forEach((info, chapterIndex) => {
    const anchorX = CHAPTER_X_START + chapterIndex * chapterGap;
    const anchorY = CHAPTER_Y;
    const group = chapterMap.get(info.name) || [];

    // Sort within chapter for stability
    group.sort((a, b) => a.name.localeCompare(b.name, "zh-CN"));

    // Arrange in grid: GRID_COLS per row
    group.forEach((node, idx) => {
      const col = idx % GRID_COLS;
      const row = Math.floor(idx / GRID_COLS);
      const colsInRow = Math.min(GRID_COLS, group.length - row * GRID_COLS);
      const rowCenterOffset = (colsInRow - 1) / 2;

      positions[node.id] = {
        x: anchorX + (col - rowCenterOffset) * NODE_H_GAP,
        y: KP_Y_START + row * NODE_V_GAP,
      };
    });

    chapters.push({
      chapterName: info.name,
      chapterOrder: info.order,
      color: chapterLayoutPalette[chapterIndex % chapterLayoutPalette.length],
      anchorX,
      anchorY,
      nodeIds: group.map((n) => n.id),
    });
  });

  return { positions, chapters };
}

/* ------------------------------------------------------------------ */
/*  Original DAG layout (kept for backward compatibility)              */
/* ------------------------------------------------------------------ */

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
