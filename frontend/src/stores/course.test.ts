import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createPinia, setActivePinia } from "pinia";
import type { CourseItem, DiscoverCoursesResult } from "@/api/courses";
import type { ApiResponse } from "@/types/auth";
import { useCourseStore } from "./course";

const apiMocks = vi.hoisted(() => ({
  listMyCourses: vi.fn<() => Promise<{ data: ApiResponse<CourseItem[]> }>>(),
  listDiscoverCourses: vi.fn<() => Promise<{ data: ApiResponse<DiscoverCoursesResult> }>>(),
}));

vi.mock("@/api/courses", () => apiMocks);

function createLocalStorageMock() {
  const data = new Map<string, string>();
  return {
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => {
      data.set(key, value);
    },
    removeItem: (key: string) => {
      data.delete(key);
    },
    clear: () => {
      data.clear();
    },
  };
}

/** 手动控制 resolve 时机的 Promise，用于模拟"在途请求" */
function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

/** 等待微任务队列排空（宏任务），让 await 链完成 */
function flushPromises() {
  return new Promise<void>((resolve) => setTimeout(resolve, 0));
}

const sampleCourse: CourseItem = {
  id: 3,
  name: "机器学习",
  description: null,
  status: "published",
  created_at: null,
};

function myCoursesResponse(courses: CourseItem[]) {
  return { data: { code: 0, message: "ok", data: courses } };
}

function discoverResponse(items: CourseItem[], total = items.length) {
  return {
    data: {
      code: 0,
      message: "ok",
      data: { items, total, page: 1, page_size: 12 },
    },
  };
}

describe("course store reset", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    vi.stubGlobal("window", { localStorage: createLocalStorageMock() });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("clears courses, active course and localStorage on reset", () => {
    const store = useCourseStore();
    store.courses = [sampleCourse];
    store.discoverCourses = [sampleCourse];
    store.discoverTotal = 1;
    store.setActiveCourse(3);
    expect(window.localStorage.getItem("activeCourseId")).toBe("3");

    store.reset();

    expect(store.courses).toEqual([]);
    expect(store.discoverCourses).toEqual([]);
    expect(store.discoverTotal).toBe(0);
    expect(store.activeCourseId).toBe(0);
    expect(window.localStorage.getItem("activeCourseId")).toBeNull();
  });

  it("resets loading flags on reset", () => {
    const store = useCourseStore();
    store.loading = true;
    store.discoverLoading = true;

    store.reset();

    expect(store.loading).toBe(false);
    expect(store.discoverLoading).toBe(false);
  });
});

describe("course store load status", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    vi.stubGlobal("window", { localStorage: createLocalStorageMock() });
    apiMocks.listMyCourses.mockReset();
    apiMocks.listDiscoverCourses.mockReset();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("marks courses as loaded after a successful fetch", async () => {
    const store = useCourseStore();
    apiMocks.listMyCourses.mockResolvedValue(myCoursesResponse([sampleCourse]));

    await store.fetchCourses();

    expect(store.coursesLoaded).toBe(true);
    expect(store.coursesError).toBe(false);
  });

  it("records a load error without marking courses as loaded", async () => {
    const store = useCourseStore();
    apiMocks.listMyCourses.mockRejectedValue(new Error("network"));

    await store.fetchCourses();

    expect(store.coursesLoaded).toBe(false);
    expect(store.coursesError).toBe(true);
  });

  it("clears load status on reset", () => {
    const store = useCourseStore();
    store.coursesLoaded = true;
    store.coursesError = true;

    store.reset();

    expect(store.coursesLoaded).toBe(false);
    expect(store.coursesError).toBe(false);
  });
});

describe("course store in-flight request race", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    vi.stubGlobal("window", { localStorage: createLocalStorageMock() });
    apiMocks.listMyCourses.mockReset();
    apiMocks.listDiscoverCourses.mockReset();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("discards stale fetchCourses response after reset (cross-account)", async () => {
    const stale = deferred<{ data: ApiResponse<CourseItem[]> }>();
    apiMocks.listMyCourses.mockReturnValue(stale.promise);

    const store = useCourseStore();
    const inFlight = store.fetchCourses(); // 账号 A 的请求在途
    expect(store.loading).toBe(true);

    store.reset(); // 切换到账号 B，清空课程上下文

    stale.resolve(myCoursesResponse([sampleCourse])); // A 的旧响应此刻才回来
    await inFlight;
    await flushPromises();

    expect(store.courses).toEqual([]); // 旧账号课程不得写回
    expect(store.loading).toBe(false);
    expect(store.activeCourseId).toBe(0);
  });

  it("discards stale fetchDiscoverCourses response after reset", async () => {
    const stale = deferred<{ data: ApiResponse<DiscoverCoursesResult> }>();
    apiMocks.listDiscoverCourses.mockReturnValue(stale.promise);

    const store = useCourseStore();
    const inFlight = store.fetchDiscoverCourses();
    expect(store.discoverLoading).toBe(true);

    store.reset();

    stale.resolve(discoverResponse([sampleCourse]));
    await inFlight;
    await flushPromises();

    expect(store.discoverCourses).toEqual([]);
    expect(store.discoverTotal).toBe(0);
    expect(store.discoverLoading).toBe(false);
  });

  it("still applies a response when no reset happened", async () => {
    apiMocks.listMyCourses.mockResolvedValue(myCoursesResponse([sampleCourse]));

    const store = useCourseStore();
    await store.fetchCourses();

    expect(store.courses).toEqual([sampleCourse]);
    expect(store.activeCourseId).toBe(sampleCourse.id);
    expect(store.loading).toBe(false);
  });

  it("keeps the newest discover response when same-account requests resolve out of order", async () => {
    const otherCourse: CourseItem = { ...sampleCourse, id: 4, name: "深度学习" };
    const first = deferred<{ data: ApiResponse<DiscoverCoursesResult> }>();
    const second = deferred<{ data: ApiResponse<DiscoverCoursesResult> }>();
    apiMocks.listDiscoverCourses
      .mockReturnValueOnce(first.promise)
      .mockReturnValueOnce(second.promise);

    const store = useCourseStore();
    const firstRequest = store.fetchDiscoverCourses({ page: 1 });
    const secondRequest = store.fetchDiscoverCourses({ page: 2 });

    second.resolve(discoverResponse([otherCourse], 20));
    await secondRequest;
    await flushPromises();

    first.resolve(discoverResponse([sampleCourse], 12));
    await firstRequest;
    await flushPromises();

    expect(store.discoverCourses).toEqual([otherCourse]);
    expect(store.discoverTotal).toBe(20);
  });
});
