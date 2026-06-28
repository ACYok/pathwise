import { describe, expect, it } from "vitest";
import { buildPlannedResourceTabs, orderResourcesByPlan } from "./plannedResources";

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
});
