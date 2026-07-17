import { afterEach, describe, expect, it, vi } from "vitest";
import { getClassroomUrl, resolveClassroomUrl } from "./openmaic";

describe("openmaic api helpers", () => {
  afterEach(() => {
    vi.resetModules();
    vi.unstubAllEnvs();
  });

  it("builds a canonical classroom URL from an id", () => {
    expect(getClassroomUrl("class-1")).toBe("http://localhost:3000/classroom/class-1");
  });

  it("normalizes relative classroom URLs to the OpenMAIC origin", () => {
    expect(resolveClassroomUrl({ classroomId: "class-1", url: "/classroom/class-2" }))
      .toBe("http://localhost:3000/classroom/class-2");
  });

  it("falls back to classroom id when the job result has no URL", () => {
    expect(resolveClassroomUrl({ classroomId: "class-1", url: "" }))
      .toBe("http://localhost:3000/classroom/class-1");
  });

  it("uses the configured public OpenMAIC origin", async () => {
    vi.stubEnv("VITE_OPENMAIC_PUBLIC_BASE_URL", "https://classroom.example.com");
    vi.resetModules();
    const helpers = await import("./openmaic");

    expect(helpers.getClassroomUrl("class-1")).toBe("https://classroom.example.com/classroom/class-1");
    expect(helpers.resolveClassroomUrl({ url: "/classroom/class-2" })).toBe("https://classroom.example.com/classroom/class-2");
    expect(helpers.resolveClassroomUrl({ url: "http://openmaic:3000/classroom/class-3" })).toBe("https://classroom.example.com/classroom/class-3");
  });

  it("supports a reverse-proxy path prefix for local single-domain deployments", async () => {
    vi.stubEnv("VITE_OPENMAIC_PUBLIC_BASE_URL", "/openmaic");
    vi.resetModules();
    const helpers = await import("./openmaic");

    expect(helpers.getClassroomUrl("class-1")).toBe("/openmaic/classroom/class-1");
    expect(helpers.resolveClassroomUrl({ url: "/classroom/class-2" })).toBe("/openmaic/classroom/class-2");
  });
});
