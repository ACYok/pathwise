import { describe, expect, it } from "vitest";
import { resolveProfileCourseId } from "./profileCourseView";

describe("resolveProfileCourseId", () => {
  const courses = [{ id: 3 }, { id: 7 }];

  it("prefers the active course when it is in my courses", () => {
    expect(resolveProfileCourseId(courses, 7)).toBe(7);
  });

  it("falls back to the first course when the active course is missing", () => {
    expect(resolveProfileCourseId(courses, 99)).toBe(3);
    expect(resolveProfileCourseId(courses, 0)).toBe(3);
  });

  it("returns null when there are no courses", () => {
    expect(resolveProfileCourseId([], 5)).toBeNull();
  });
});
