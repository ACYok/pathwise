import { describe, expect, it } from "vitest";

import type { GraphEdge, GraphNode } from "@/api/knowledgeGraph";
import { layoutDependencyGraph } from "./graphLayout";

const nodes: GraphNode[] = [
  { id: "a", name: "A", category: "concept", description: null, course_id: 1, chapter_name: "第一章" },
  { id: "b", name: "B", category: "concept", description: null, course_id: 1, chapter_name: "第二章" },
  { id: "c", name: "C", category: "concept", description: null, course_id: 1, chapter_name: "第二章" },
  { id: "d", name: "D", category: "concept", description: null, course_id: 1, chapter_name: "第三章" },
];

const edges: GraphEdge[] = [
  { source: "a", target: "b", relation: "prerequisite_of", description: null },
  { source: "a", target: "c", relation: "prerequisite_of", description: null },
  { source: "c", target: "d", relation: "prerequisite_of", description: null },
];

describe("layoutDependencyGraph", () => {
  it("places prerequisite nodes to the left of their successors", () => {
    const positions = layoutDependencyGraph(nodes, edges);

    expect(positions.a.x).toBeLessThan(positions.b.x);
    expect(positions.a.x).toBeLessThan(positions.c.x);
    expect(positions.c.x).toBeLessThan(positions.d.x);
    expect(positions.b.x - positions.a.x).toBeGreaterThanOrEqual(900);
    expect(positions.d.x - positions.c.x).toBeGreaterThanOrEqual(900);
  });

  it("keeps nodes in the same dependency layer on one vertical lane", () => {
    const positions = layoutDependencyGraph(nodes, edges);

    expect(positions.b.x).toBe(positions.c.x);
    expect(Math.abs(positions.b.y - positions.c.y)).toBeGreaterThanOrEqual(340);
  });

  it("spreads crowded dependency layers vertically without wrapping into subcolumns", () => {
    const crowdedNodes: GraphNode[] = Array.from({ length: 18 }, (_, index) => ({
      id: `n-${index}`,
      name: `N${index}`,
      category: "concept",
      description: null,
      course_id: 1,
      chapter_name: "第一章",
    }));

    const positions = layoutDependencyGraph(crowdedNodes, []);
    const xLevels = new Set(Object.values(positions).map((point) => point.x));
    const yValues = Object.values(positions).map((point) => point.y);
    const xValues = Object.values(positions).map((point) => point.x);

    expect(xLevels.size).toBe(1);
    expect(Math.max(...yValues) - Math.min(...yValues)).toBeGreaterThan(18 * 300);
    expect(Math.max(...xValues) - Math.min(...xValues)).toBe(0);
  });
});
