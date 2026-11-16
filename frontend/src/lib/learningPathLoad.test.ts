import { describe, expect, it } from "vitest";
import { isPathRequestFailure } from "./learningPathLoad";

describe("learning path loading", () => {
  it("distinguishes request failures from a course without a path", () => {
    expect(isPathRequestFailure(null)).toBe(true);
    expect(isPathRequestFailure({ data: { code: -1 } })).toBe(true);
    expect(isPathRequestFailure({ data: { code: 0 } })).toBe(false);
  });
});
