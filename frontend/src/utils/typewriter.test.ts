import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createTypewriter, TYPE_INTERVAL_MS } from "./typewriter";

describe("createTypewriter", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("reveals queued text one character per interval", () => {
    const seen: string[] = [];
    const writer = createTypewriter((text) => seen.push(text), 10);

    writer.push("abc");

    expect(seen).toEqual(["a"]);
    vi.advanceTimersByTime(10);
    expect(seen).toEqual(["a", "b"]);
    vi.advanceTimersByTime(10);
    expect(seen).toEqual(["a", "b", "c"]);
  });

  it("appends tokens that arrive while typing", () => {
    const seen: string[] = [];
    const writer = createTypewriter((text) => seen.push(text), 10);

    writer.push("ab");
    vi.advanceTimersByTime(10);
    writer.push("cd");
    vi.advanceTimersByTime(30);

    expect(seen.join("")).toBe("abcd");
    expect(writer.pending).toBe(0);
  });

  it("runs the completion callback after the queue drains", () => {
    const writer = createTypewriter(() => undefined, 10);
    const done = vi.fn();

    writer.push("ab");
    writer.finish(done);

    expect(done).not.toHaveBeenCalled();
    vi.advanceTimersByTime(20);
    expect(done).toHaveBeenCalledTimes(1);
  });

  it("runs the completion callback immediately when idle", () => {
    const writer = createTypewriter(() => undefined);
    const done = vi.fn();

    writer.finish(done);

    expect(done).toHaveBeenCalledTimes(1);
  });

  it("flushes remaining text and completes immediately", () => {
    const seen: string[] = [];
    const writer = createTypewriter((text) => seen.push(text), 10);
    const done = vi.fn();

    writer.push("abc");
    writer.finish(done);
    writer.flush();

    expect(seen.join("")).toBe("abc");
    expect(done).toHaveBeenCalledTimes(1);
    expect(writer.pending).toBe(0);
  });

  it("cancel drops pending text and completion callback", () => {
    const seen: string[] = [];
    const writer = createTypewriter((text) => seen.push(text), 10);
    const done = vi.fn();

    writer.push("abc");
    writer.finish(done);
    writer.cancel();
    vi.advanceTimersByTime(100);

    expect(seen.join("")).toBe("a");
    expect(done).not.toHaveBeenCalled();
    expect(writer.pending).toBe(0);
  });

  it("defaults to the shared interval", () => {
    const seen: string[] = [];
    const writer = createTypewriter((text) => seen.push(text));

    writer.push("ab");
    vi.advanceTimersByTime(TYPE_INTERVAL_MS);

    expect(seen).toHaveLength(2);
  });
});
