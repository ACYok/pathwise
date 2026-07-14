import { describe, expect, it } from "vitest";

import { shouldRefreshAuthentication } from "./client";

describe("api client auth refresh guard", () => {
  it("does not refresh or redirect for login failures", () => {
    expect(shouldRefreshAuthentication(401, "/api/auth/login", false)).toBe(false);
  });

  it("does not refresh or redirect for public auth endpoints", () => {
    expect(shouldRefreshAuthentication(401, "/api/auth/register", false)).toBe(false);
    expect(shouldRefreshAuthentication(401, "/api/auth/refresh", false)).toBe(false);
  });

  it("refreshes protected api requests once when they return 401", () => {
    expect(shouldRefreshAuthentication(401, "/api/dashboard?course_id=4", false)).toBe(true);
    expect(shouldRefreshAuthentication(401, "/api/dashboard?course_id=4", true)).toBe(false);
  });

  it("does not refresh non-401 failures", () => {
    expect(shouldRefreshAuthentication(400, "/api/dashboard", false)).toBe(false);
    expect(shouldRefreshAuthentication(500, "/api/dashboard", false)).toBe(false);
  });
});
