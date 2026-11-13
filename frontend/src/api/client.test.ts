import axios from "axios";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { authFetch, shouldRefreshAuthentication } from "./client";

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

function createStorage(): Storage {
  const store = new Map<string, string>();
  return {
    get length() {
      return store.size;
    },
    clear: () => store.clear(),
    getItem: (key: string) => store.get(key) ?? null,
    key: (index: number) => Array.from(store.keys())[index] ?? null,
    removeItem: (key: string) => {
      store.delete(key);
    },
    setItem: (key: string, value: string) => {
      store.set(key, value);
    },
  };
}

function authorizationOf(call: unknown[]): string | null {
  const init = call[1] as RequestInit;
  return new Headers(init.headers).get("Authorization");
}

describe("authFetch", () => {
  beforeEach(() => {
    vi.stubGlobal("localStorage", createStorage());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("attaches the current access token", async () => {
    localStorage.setItem("access_token", "token-1");
    const fetchMock = vi.fn().mockResolvedValue({ status: 200 });
    vi.stubGlobal("fetch", fetchMock);

    const response = await authFetch("/api/chat/stream");

    expect(response.status).toBe(200);
    expect(authorizationOf(fetchMock.mock.calls[0])).toBe("Bearer token-1");
  });

  it("refreshes once and retries the request after a 401", async () => {
    localStorage.setItem("access_token", "expired");
    localStorage.setItem("refresh_token", "refresh-1");
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({ status: 401 })
      .mockResolvedValueOnce({ status: 200 });
    vi.stubGlobal("fetch", fetchMock);
    const postMock = vi.spyOn(axios, "post").mockResolvedValue({
      data: { code: 0, data: { access_token: "fresh", refresh_token: "refresh-2" } },
    } as never);

    const response = await authFetch("/api/tutor/stream", { method: "POST", body: "{}" });

    expect(response.status).toBe(200);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(postMock).toHaveBeenCalledTimes(1);
    expect(authorizationOf(fetchMock.mock.calls[1])).toBe("Bearer fresh");
    expect(localStorage.getItem("access_token")).toBe("fresh");
    expect(localStorage.getItem("refresh_token")).toBe("refresh-2");
  });

  it("shares a single refresh across concurrent 401 responses", async () => {
    localStorage.setItem("access_token", "expired");
    localStorage.setItem("refresh_token", "refresh-1");
    let resolveRefresh!: (value: unknown) => void;
    const pendingRefresh = new Promise((resolve) => {
      resolveRefresh = resolve;
    });
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({ status: 401 })
      .mockResolvedValueOnce({ status: 401 })
      .mockResolvedValue({ status: 200 });
    vi.stubGlobal("fetch", fetchMock);
    const postMock = vi.spyOn(axios, "post").mockReturnValue(pendingRefresh as never);

    const first = authFetch("/api/chat/stream");
    const second = authFetch("/api/agents/stream");
    await vi.waitFor(() => expect(postMock).toHaveBeenCalledTimes(1));
    resolveRefresh({ data: { code: 0, data: { access_token: "fresh", refresh_token: "refresh-2" } } });

    const responses = await Promise.all([first, second]);

    expect(responses.map((response) => response.status)).toEqual([200, 200]);
    expect(postMock).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenCalledTimes(4);
  });

  it("clears the session and redirects when the refresh token is missing", async () => {
    localStorage.setItem("access_token", "expired");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ status: 401 }));
    vi.stubGlobal("window", { location: { href: "" } });

    const response = await authFetch("/api/agents/stream");

    expect(response.status).toBe(401);
    expect(localStorage.getItem("access_token")).toBeNull();
    const location = (globalThis as unknown as { window: { location: { href: string } } }).window.location;
    expect(location.href).toBe("/login");
  });
});
