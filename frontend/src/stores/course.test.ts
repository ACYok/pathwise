import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createPinia, setActivePinia } from "pinia";
import type { CourseItem } from "@/api/courses";
import { useCourseStore } from "./course";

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

const sampleCourse: CourseItem = {
  id: 3,
  name: "机器学习",
  description: null,
  status: "published",
  created_at: null,
};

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
