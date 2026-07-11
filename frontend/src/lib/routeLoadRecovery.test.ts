import { describe, expect, it, vi } from "vitest";
import {
  isRecoverableRouteLoadError,
  recoverFromRouteLoadError,
  ROUTE_LOAD_RELOAD_KEY,
} from "./routeLoadRecovery";

function fakeWindow() {
  const storage = new Map<string, string>();
  return {
    location: {
      href: "http://localhost:5173/learning/4",
      reload: vi.fn(),
    },
    sessionStorage: {
      getItem: (key: string) => storage.get(key) ?? null,
      setItem: (key: string, value: string) => storage.set(key, value),
      removeItem: (key: string) => storage.delete(key),
    },
  };
}

describe("route load recovery", () => {
  it("recognizes dynamic import load failures", () => {
    expect(isRecoverableRouteLoadError(new Error("Failed to fetch dynamically imported module"))).toBe(true);
    expect(isRecoverableRouteLoadError(new Error("Network timeout"))).toBe(false);
  });

  it("reloads once for a recoverable route load failure", () => {
    const win = fakeWindow();

    expect(recoverFromRouteLoadError(new Error("Failed to fetch dynamically imported module"), win)).toBe(true);
    expect(win.location.reload).toHaveBeenCalledTimes(1);

    expect(recoverFromRouteLoadError(new Error("Failed to fetch dynamically imported module"), win)).toBe(false);
    expect(win.location.reload).toHaveBeenCalledTimes(1);
    expect(win.sessionStorage.getItem(ROUTE_LOAD_RELOAD_KEY)).toBe("http://localhost:5173/learning/4");
  });

  it("navigates to the target route when the failed navigation has one", () => {
    const win = fakeWindow();

    expect(recoverFromRouteLoadError(
      new Error("Failed to fetch dynamically imported module"),
      win,
      "/knowledge",
    )).toBe(true);

    expect(win.location.href).toBe("http://localhost:5173/knowledge");
    expect(win.location.reload).not.toHaveBeenCalled();
  });
});
