import { describe, expect, it } from "vitest";
import {
  parsePositiveInteger,
  resolveRenderConcurrency,
} from "./render-resource-video.mjs";

describe("render-resource-video options", () => {
  it("uses a conservative default concurrency", () => {
    expect(resolveRenderConcurrency({ argv: [], env: {} })).toBe(1);
  });

  it("allows the command line to override the default concurrency", () => {
    expect(resolveRenderConcurrency({ argv: ["--concurrency", "2"], env: {} })).toBe(2);
  });

  it("allows an environment variable to override the default concurrency", () => {
    expect(resolveRenderConcurrency({ argv: [], env: { REMOTION_RENDER_CONCURRENCY: "3" } })).toBe(3);
  });

  it("ignores invalid concurrency values", () => {
    expect(parsePositiveInteger("0")).toBeNull();
    expect(parsePositiveInteger("abc")).toBeNull();
    expect(resolveRenderConcurrency({ argv: ["--concurrency", "abc"], env: { REMOTION_RENDER_CONCURRENCY: "0" } })).toBe(1);
  });
});
