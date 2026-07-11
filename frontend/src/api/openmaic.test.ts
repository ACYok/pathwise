import { describe, expect, it } from "vitest";
import { getClassroomUrl, resolveClassroomUrl } from "./openmaic";

describe("openmaic api helpers", () => {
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
});
