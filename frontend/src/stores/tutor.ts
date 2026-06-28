import { ref } from "vue";
import { defineStore } from "pinia";
import type { ActiveTutorNodeContext } from "@/lib/tutorContext";

export const useTutorContextStore = defineStore("tutorContext", () => {
  const activeNodeContext = ref<ActiveTutorNodeContext | null>(null);

  function setActiveNodeContext(context: ActiveTutorNodeContext) {
    activeNodeContext.value = context;
  }

  function clearActiveNodeContext(courseId?: number, nodeId?: number) {
    if (!activeNodeContext.value) return;
    if (courseId && activeNodeContext.value.courseId !== courseId) return;
    if (nodeId && activeNodeContext.value.nodeId !== nodeId) return;
    activeNodeContext.value = null;
  }

  return {
    activeNodeContext,
    setActiveNodeContext,
    clearActiveNodeContext,
  };
});
