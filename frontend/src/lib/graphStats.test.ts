import { describe, expect, it } from "vitest";

import { summarizeGraphRelations } from "./graphStats";

describe("summarizeGraphRelations", () => {
  it("counts prerequisite edges separately from other relation types", () => {
    const summary = summarizeGraphRelations([
      { source: "a", target: "b", relation: "prerequisite_of", description: null },
      { source: "b", target: "c", relation: "related_to", description: null },
      { source: "c", target: "d", relation: "prerequisite_of", description: null },
      { source: "d", target: "e", relation: "contains", description: null },
    ]);

    expect(summary.total).toBe(4);
    expect(summary.prerequisite).toBe(2);
    expect(summary.byRelation).toEqual({
      contains: 1,
      prerequisite_of: 2,
      related_to: 1,
    });
  });
});
