import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  generatePersonalizedClassroom,
  getPersonalizedClassroomStatus,
  recordClassroomEvent,
} from "./classroom";

describe("classroom api", () => {
  const originalFetch = globalThis.fetch;
  const storage = new Map<string, string>();

  beforeEach(() => {
    storage.clear();
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => storage.get(key) ?? null,
      setItem: (key: string, value: string) => storage.set(key, value),
      removeItem: (key: string) => storage.delete(key),
      clear: () => storage.clear(),
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    globalThis.fetch = originalFetch;
  });

  it("posts classroom generation payload to the backend", async () => {
    storage.set("access_token", "token-1");
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        code: 0,
        data: {
          run_id: "run-1",
          status: "running",
          resource_id: null,
          classroom_url: null,
          openmaic_job_id: "job-1",
          poll_interval_ms: 3000,
          message: "started",
          progress_percent: 0,
          progress_step: "queued",
          progress_message: "Classroom generation job queued",
          scenes_generated: 0,
          total_scenes: null,
        },
      }),
    } as Response);

    const result = await generatePersonalizedClassroom({
      course_id: 2,
      knowledge_node_id: "linear-regression",
      node_name: "线性回归",
      branch_id: 5,
      force_regenerate: true,
    });

    expect(globalThis.fetch).toHaveBeenCalledWith(
      "/api/classroom/generate",
      expect.objectContaining({
        method: "POST",
        headers: expect.objectContaining({
          Authorization: "Bearer token-1",
          "Content-Type": "application/json",
        }),
        body: JSON.stringify({
          course_id: 2,
          knowledge_node_id: "linear-regression",
          node_name: "线性回归",
          branch_id: 5,
          force_regenerate: true,
        }),
      }),
    );
    expect(result.run_id).toBe("run-1");
    expect(result.openmaic_job_id).toBe("job-1");
    expect(result.progress_step).toBe("queued");
    expect(result.progress_percent).toBe(0);
  });

  it("gets classroom generation status by run id", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        code: 0,
        data: {
          run_id: "run-1",
          status: "ready",
          resource_id: 101,
          classroom_url: "http://localhost:3000/classroom/abc",
          openmaic_job_id: "job-1",
          poll_interval_ms: 3000,
          message: "ready",
          progress_percent: 100,
          progress_step: "completed",
          progress_message: "Classroom generation completed",
          scenes_generated: 4,
          total_scenes: 4,
        },
      }),
    } as Response);

    const result = await getPersonalizedClassroomStatus("run-1");

    expect(globalThis.fetch).toHaveBeenCalledWith(
      "/api/classroom/status/run-1",
      expect.objectContaining({ method: "GET" }),
    );
    expect(result.status).toBe("ready");
    expect(result.resource_id).toBe(101);
    expect(result.progress_percent).toBe(100);
    expect(result.scenes_generated).toBe(4);
  });

  it("posts classroom learning events", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        code: 0,
        data: {
          id: 77,
          resource_id: 101,
          event_type: "viewed",
          progress_percent: 0,
        },
      }),
    } as Response);

    const result = await recordClassroomEvent({
      resource_id: 101,
      course_id: 2,
      knowledge_node_id: "linear-regression",
      event_type: "viewed",
      progress_percent: 0,
      duration_seconds: 12,
    });

    expect(globalThis.fetch).toHaveBeenCalledWith(
      "/api/classroom/events",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          resource_id: 101,
          course_id: 2,
          knowledge_node_id: "linear-regression",
          event_type: "viewed",
          progress_percent: 0,
          duration_seconds: 12,
        }),
      }),
    );
    expect(result.id).toBe(77);
  });

  it("throws when the backend responds with a non-ok status", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 500,
      json: async () => ({ code: -1, message: "server exploded", data: null }),
    } as Response);

    await expect(getPersonalizedClassroomStatus("run-1")).rejects.toThrow("server exploded");
  });

  it("throws when ApiResponse code is not zero", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ code: -1, message: "not found", data: null }),
    } as Response);

    await expect(getPersonalizedClassroomStatus("missing")).rejects.toThrow("not found");
  });
});
