import { describe, expect, it } from "vitest";
import {
  buildNodeResourceTabs,
  buildPlannedResourceTabs,
  buildResourcePreferenceRows,
  findMissingResourceTypes,
  firstNodeResourceTab,
  orderResourcesByPlan,
} from "./plannedResources";

const tabs = [
  { key: "doc", label: "Doc" },
  { key: "mindmap", label: "Mindmap" },
  { key: "video", label: "Video" },
  { key: "quiz", label: "Quiz" },
  { key: "code", label: "Code" },
];

const resources = [
  { id: 1, resource_type: "doc", title: "Doc" },
  { id: 2, resource_type: "mindmap", title: "Mindmap" },
  { id: 3, resource_type: "video", title: "Video" },
  { id: 4, resource_type: "quiz", title: "Quiz" },
  { id: 5, resource_type: "code", title: "Code" },
];

describe("planned resources", () => {
  it("shows only tabs requested by the path resource plan in plan order", () => {
    expect(buildPlannedResourceTabs(tabs, ["video", "mindmap"]).map((tab) => tab.key)).toEqual([
      "video",
      "mindmap",
    ]);
  });

  it("orders generated resources by the path resource plan before fallback resources", () => {
    expect(orderResourcesByPlan(resources, ["code", "quiz"]).map((item) => item.resource_type)).toEqual([
      "code",
      "quiz",
      "doc",
      "mindmap",
      "video",
    ]);
  });

  it("keeps the full resource set when no plan is available", () => {
    expect(buildPlannedResourceTabs(tabs, []).map((tab) => tab.key)).toEqual([
      "doc",
      "mindmap",
      "video",
      "quiz",
      "code",
    ]);
  });

  it("promotes reinforcement material to its own resource tab", () => {
    const reinforcementTab = { key: "reinforcement", label: "Reinforcement" };

    expect(buildNodeResourceTabs(tabs, ["video", "doc"], reinforcementTab).map((tab) => tab.key)).toEqual([
      "reinforcement",
      "video",
      "doc",
    ]);
    expect(firstNodeResourceTab(tabs, ["video", "doc"], reinforcementTab)).toBe("reinforcement");
  });

  it("does not add a reinforcement tab for normal resources", () => {
    expect(buildNodeResourceTabs(tabs, ["video", "doc"]).map((tab) => tab.key)).toEqual([
      "video",
      "doc",
    ]);
    expect(firstNodeResourceTab(tabs, ["video", "doc"])).toBe("video");
  });

  it("builds rows that expose recommended, weakened, and skipped resource types", () => {
    const rows = buildResourcePreferenceRows(["video", "mindmap"], {
      recommended_resource_types: ["video", "mindmap"],
      preferred_resource_types: ["video", "mindmap"],
      weakened_resource_types: ["quiz", "code"],
      skipped_resource_types: ["doc"],
      type_reasons: {
        video: "Ranked #1 by the node resource plan.",
        doc: "Skipped by profile preference.",
        quiz: "Available but not in this node resource plan.",
      },
    }, {
      doc: "Doc",
      mindmap: "Mindmap",
      video: "Video",
      quiz: "Quiz",
      code: "Code",
    });

    expect(rows.map((row) => [row.type, row.status])).toEqual([
      ["video", "recommended"],
      ["mindmap", "recommended"],
      ["quiz", "weakened"],
      ["code", "weakened"],
      ["doc", "skipped"],
    ]);
    expect(rows[0].reason).toContain("Ranked #1");
    expect(rows[4].reason).toContain("Skipped");
  });

  it("ignores virtual reinforcement tab when checking missing generated resources", () => {
    const nodeTabs = [{ key: "doc" }, { key: "reinforcement" }];

    expect(findMissingResourceTypes(nodeTabs, ["doc"], ["reinforcement"])).toEqual([]);
    expect(findMissingResourceTypes(nodeTabs, ["doc"])).toEqual(["reinforcement"]);
  });
});
