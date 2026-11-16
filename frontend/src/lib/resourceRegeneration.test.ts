import { describe, expect, it } from "vitest";
import { hasPollingExhausted, shouldCancelResourcePoll, shouldRegenerateResources } from "./resourceRegeneration";

describe("resource regeneration", () => {
  it("regenerates when a legacy video or a missing resource type is detected", () => {
    expect(shouldRegenerateResources({
      hasLegacyVideo: true,
      missingResourceTypes: [],
      backendStatus: "completed",
    })).toBe(true);
    expect(shouldRegenerateResources({
      hasLegacyVideo: false,
      missingResourceTypes: ["quiz"],
      backendStatus: "completed",
    })).toBe(true);
  });

  it("regenerates when the backend reports resources built from an older profile", () => {
    expect(shouldRegenerateResources({
      hasLegacyVideo: false,
      missingResourceTypes: [],
      backendStatus: "stale",
      staleResourceTypes: ["doc"],
    })).toBe(true);
  });

  it("does not regenerate when resources are complete and current", () => {
    expect(shouldRegenerateResources({
      hasLegacyVideo: false,
      missingResourceTypes: [],
      backendStatus: "stale",
    })).toBe(false);
    expect(shouldRegenerateResources({
      hasLegacyVideo: false,
      missingResourceTypes: [],
      backendStatus: "completed",
    })).toBe(false);
  });

  it("cancels resource polling when generation never started", () => {
    expect(shouldCancelResourcePoll("not_started")).toBe(true);
    expect(shouldCancelResourcePoll("generating")).toBe(false);
  });

  it("stops classroom polling after the attempt limit", () => {
    expect(hasPollingExhausted(120, 120)).toBe(true);
    expect(hasPollingExhausted(119, 120)).toBe(false);
  });
});
