export type TutorMode = "node" | "course" | "global";

export interface ActiveTutorNodeContext {
  courseId: number;
  nodeId: number;
  nodeName: string;
}

export interface TutorRouteLike {
  name?: unknown;
  path: string;
  params: Record<string, unknown>;
}

export interface ResolvedTutorContext {
  courseId?: number;
  nodeId: number | null;
  nodeName: string;
  label: string;
  mode: TutorMode;
}

function toPositiveNumber(value: unknown): number | null {
  const raw = Array.isArray(value) ? value[0] : value;
  const parsed = Number(raw);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}

function isNodeStudyRoute(route: TutorRouteLike) {
  return route.name === "node-study" || /\/learning\/\d+\/node\/\d+/.test(route.path);
}

export function resolveTutorContext(
  route: TutorRouteLike,
  activeCourseId: number,
  activeCourseName: string,
  activeNodeContext: ActiveTutorNodeContext | null,
): ResolvedTutorContext {
  const routeCourseId = toPositiveNumber(route.params.courseId);
  const routeNodeId = toPositiveNumber(route.params.nodeId);

  if (
    isNodeStudyRoute(route)
    && routeCourseId
    && routeNodeId
    && activeNodeContext?.courseId === routeCourseId
    && activeNodeContext.nodeId === routeNodeId
  ) {
    return {
      courseId: routeCourseId,
      nodeId: routeNodeId,
      nodeName: activeNodeContext.nodeName,
      label: `正在学习：${activeNodeContext.nodeName}`,
      mode: "node",
    };
  }

  const courseId = routeCourseId || (activeCourseId > 0 ? activeCourseId : null);
  if (courseId) {
    const nodeName = activeCourseName || `课程 #${courseId}`;
    return {
      courseId,
      nodeId: null,
      nodeName,
      label: `当前课程：${nodeName}`,
      mode: "course",
    };
  }

  return {
    courseId: undefined,
    nodeId: null,
    nodeName: "",
    label: "全局学习助手",
    mode: "global",
  };
}
