import { ref } from "vue";
import { defineStore } from "pinia";
import type { AssessmentTutoringEvent } from "@/lib/assessmentTutoring";
import type { ActiveTutorNodeContext } from "@/lib/tutorContext";

export const useTutorContextStore = defineStore("tutorContext", () => {
  const activeNodeContext = ref<ActiveTutorNodeContext | null>(null);
  const assessmentTutoringEvent = ref<AssessmentTutoringEvent | null>(null);

  function setActiveNodeContext(context: ActiveTutorNodeContext) {
    activeNodeContext.value = context;
  }

  function clearActiveNodeContext(courseId?: number, nodeId?: number) {
    if (!activeNodeContext.value) return;
    if (courseId && activeNodeContext.value.courseId !== courseId) return;
    if (nodeId && activeNodeContext.value.nodeId !== nodeId) return;
    activeNodeContext.value = null;
  }

  function triggerAssessmentTutoring(event: AssessmentTutoringEvent) {
    assessmentTutoringEvent.value = event;
  }

  function clearAssessmentTutoringEvent(eventId?: string) {
    if (!assessmentTutoringEvent.value) return;
    if (eventId && assessmentTutoringEvent.value.id !== eventId) return;
    assessmentTutoringEvent.value = null;
  }

  return {
    activeNodeContext,
    assessmentTutoringEvent,
    setActiveNodeContext,
    clearActiveNodeContext,
    triggerAssessmentTutoring,
    clearAssessmentTutoringEvent,
  };
});
