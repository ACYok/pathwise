import { describe, expect, it } from "vitest";
import { resolveTutorContext, type ActiveTutorNodeContext } from "./tutorContext";

const nodeContext: ActiveTutorNodeContext = {
  courseId: 3,
  nodeId: 91,
  nodeName: "McDiarmid不等式",
};

describe("resolveTutorContext", () => {
  it("uses active learning node context on the matching node study route", () => {
    const context = resolveTutorContext(
      {
        name: "node-study",
        path: "/learning/3/node/91",
        params: { courseId: "3", nodeId: "91" },
      },
      3,
      "机器学习",
      nodeContext,
    );

    expect(context).toEqual({
      courseId: 3,
      nodeId: 91,
      nodeName: "McDiarmid不等式",
      label: "正在学习：McDiarmid不等式",
      mode: "node",
    });
  });

  it("falls back to the active course outside learning pages without inventing a node", () => {
    const context = resolveTutorContext(
      {
        name: "dashboard",
        path: "/dashboard",
        params: {},
      },
      5,
      "深度学习",
      nodeContext,
    );

    expect(context).toEqual({
      courseId: 5,
      nodeId: null,
      nodeName: "深度学习",
      label: "当前课程：深度学习",
      mode: "course",
    });
  });

  it("can still open globally when no course is selected", () => {
    const context = resolveTutorContext(
      {
        name: "profile-card",
        path: "/profile/card",
        params: {},
      },
      0,
      "",
      null,
    );

    expect(context).toEqual({
      courseId: undefined,
      nodeId: null,
      nodeName: "",
      label: "全局学习助手",
      mode: "global",
    });
  });
});
