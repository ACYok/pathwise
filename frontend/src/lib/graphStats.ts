import type { GraphEdge } from "@/api/knowledgeGraph";

export interface GraphRelationSummary {
  total: number;
  prerequisite: number;
  byRelation: Record<string, number>;
}

export function summarizeGraphRelations(edges: GraphEdge[]): GraphRelationSummary {
  const byRelation: Record<string, number> = {};
  for (const edge of edges) {
    const relation = edge.relation || "unknown";
    byRelation[relation] = (byRelation[relation] || 0) + 1;
  }

  return {
    total: edges.length,
    prerequisite: byRelation.prerequisite_of || 0,
    byRelation,
  };
}
