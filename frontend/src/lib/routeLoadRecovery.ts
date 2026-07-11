export const ROUTE_LOAD_RELOAD_KEY = "route-load-reload-attempted";

const RECOVERABLE_ROUTE_LOAD_PATTERNS = [
  "Failed to fetch dynamically imported module",
  "Importing a module script failed",
  "error loading dynamically imported module",
];

interface RouteLoadWindow {
  location: {
    href: string;
    reload: () => void;
  };
  sessionStorage: Pick<Storage, "getItem" | "setItem" | "removeItem">;
}

export function isRecoverableRouteLoadError(error: unknown): boolean {
  const message = error instanceof Error ? error.message : String(error || "");
  return RECOVERABLE_ROUTE_LOAD_PATTERNS.some((pattern) =>
    message.toLowerCase().includes(pattern.toLowerCase()),
  );
}

export function recoverFromRouteLoadError(
  error: unknown,
  win: RouteLoadWindow = window,
  targetPath?: string,
): boolean {
  if (!isRecoverableRouteLoadError(error)) return false;

  const targetHref = targetPath ? new URL(targetPath, win.location.href).href : win.location.href;
  if (win.sessionStorage.getItem(ROUTE_LOAD_RELOAD_KEY) === targetHref) return false;

  win.sessionStorage.setItem(ROUTE_LOAD_RELOAD_KEY, targetHref);
  if (targetHref === win.location.href) {
    win.location.reload();
  } else {
    win.location.href = targetHref;
  }
  return true;
}

export function clearRouteLoadRecoveryMarker(win: RouteLoadWindow = window): void {
  win.sessionStorage.removeItem(ROUTE_LOAD_RELOAD_KEY);
}
