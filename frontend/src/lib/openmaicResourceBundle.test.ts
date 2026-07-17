import { afterEach, describe, expect, it, vi } from "vitest";
import {
  OPENMAIC_CLASSROOM_RESOURCE_TYPE,
  buildOpenmaicResourceBundle,
  canStartOpenmaicClassroom,
  findOpenmaicClassroomResource,
  getOpenmaicClassroomUrl,
} from "./openmaicResourceBundle";

const baseResource = {
  knowledge_node_id: "node-1",
  knowledge_point_name: "Node 1",
  course_id: 2,
  difficulty: "medium",
  source_model: "test",
  created_at: null,
};

describe("openmaic resource bundle", () => {
  afterEach(() => {
    vi.resetModules();
    vi.unstubAllEnvs();
  });

  it("resolves a saved OpenMAIC classroom URL from node resources", () => {
    const resource = {
      ...baseResource,
      id: 10,
      resource_type: OPENMAIC_CLASSROOM_RESOURCE_TYPE,
      title: "AI Classroom",
      content: "",
      metadata_json: {
        classroom_id: "class-1",
        classroom_url: "http://localhost:3000/classroom/class-1",
      },
    };

    expect(getOpenmaicClassroomUrl(resource)).toBe("http://localhost:3000/classroom/class-1");
    expect(findOpenmaicClassroomResource([resource])?.id).toBe(10);
  });

  it("rewrites Docker-internal OpenMAIC URLs to the public origin", async () => {
    vi.stubEnv("VITE_OPENMAIC_PUBLIC_BASE_URL", "http://121.41.122.116:3000");
    vi.resetModules();
    const helpers = await import("./openmaicResourceBundle");
    const resource = {
      ...baseResource,
      id: 12,
      resource_type: helpers.OPENMAIC_CLASSROOM_RESOURCE_TYPE,
      title: "AI Classroom",
      content: "http://openmaic:3000/classroom/class-2",
      metadata_json: {
        classroom_id: "class-2",
        classroom_url: "http://openmaic:3000/classroom/class-2",
      },
    };

    expect(helpers.getOpenmaicClassroomUrl(resource)).toBe("http://121.41.122.116:3000/classroom/class-2");
  });

  it("falls back to classroom id when an old classroom resource has no URL", () => {
    const resource = {
      ...baseResource,
      id: 13,
      resource_type: OPENMAIC_CLASSROOM_RESOURCE_TYPE,
      title: "AI Classroom",
      content: "",
      metadata_json: {
        classroom_id: "class-3",
      },
    };

    expect(getOpenmaicClassroomUrl(resource)).toBe("http://localhost:3000/classroom/class-3");
  });

  it("does not treat a normal resource URL as a reusable OpenMAIC classroom", () => {
    const resource = {
      ...baseResource,
      id: 11,
      resource_type: "doc",
      title: "Doc with URL metadata",
      content: "http://localhost:3000/classroom/class-1",
      metadata_json: {
        classroom_url: "http://localhost:3000/classroom/class-1",
      },
    };

    expect(getOpenmaicClassroomUrl(resource)).toBe("");
    expect(findOpenmaicClassroomResource([resource])).toBeNull();
  });

  it("packages existing agent resources for OpenMAIC without feeding the classroom resource back into itself", () => {
    const bundle = buildOpenmaicResourceBundle({
      nodeName: "Binary Search",
      resources: [
        {
          ...baseResource,
          id: 1,
          resource_type: "doc",
          title: "Concept doc",
          content: "Binary search narrows a sorted interval.",
        },
        {
          ...baseResource,
          id: 2,
          resource_type: "quiz",
          title: "Practice quiz",
          content: "What invariant does binary search keep?",
        },
        {
          ...baseResource,
          id: 3,
          resource_type: OPENMAIC_CLASSROOM_RESOURCE_TYPE,
          title: "Old classroom",
          content: "http://localhost:3000/classroom/class-1",
        },
      ],
      branchContent: "Focus on boundary conditions.",
    });

    expect(bundle.sourceResourceIds).toEqual([1, 2]);
    expect(bundle.text).toContain("Binary Search");
    expect(bundle.text).toContain("Concept doc");
    expect(bundle.text).toContain("Binary search narrows");
    expect(bundle.text).toContain("Practice quiz");
    expect(bundle.text).toContain("Focus on boundary conditions.");
    expect(bundle.text).not.toContain("Old classroom");
  });

  it("allows reinforcement branches to enter the OpenMAIC classroom when no saved classroom exists", () => {
    expect(canStartOpenmaicClassroom({
      hasNode: true,
      hasClassroomUrl: false,
      classroomLoading: false,
      isReviewMode: false,
      isBranch: true,
    })).toBe(true);
  });

  it("reuses a saved OpenMAIC classroom instead of starting generation again", () => {
    expect(canStartOpenmaicClassroom({
      hasNode: true,
      hasClassroomUrl: true,
      classroomLoading: false,
      isReviewMode: false,
      isBranch: true,
    })).toBe(false);
  });
});
