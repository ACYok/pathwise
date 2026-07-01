import { describe, expect, it } from "vitest";
import { buildLearningPathGraph, buildLearningPathRoute } from "./learningPathGraph";
import type { LearningPath, PathNode } from "@/api/path";
import type { GraphData } from "@/api/knowledgeGraph";

function pathNode(overrides: Partial<PathNode>): PathNode {
  return {
    id: 1,
    knowledge_node_id: "node-1",
    knowledge_node_name: "知识节点",
    category: "concept",
    description: "",
    chapter_name: "第二章",
    order_index: 0,
    status: "locked",
    suggested_duration_minutes: 30,
    node_source: "initial",
    depth: "standard",
    adjustment_reason: null,
    personalization_strategy: "standard",
    resource_plan: [],
    task_profile: {},
    skip_recommended: false,
    priority_score: 50,
    personalization_reason: "",
    success_criteria: "",
    remediation_strategy: "",
    unlocked_at: null,
    completed_at: null,
    branch_id: null,
    ...overrides,
  };
}

describe("buildLearningPathGraph", () => {
  it("keeps completed nodes in the path as reviewable history", () => {
    const path = {
      id: 1,
      user_id: 1,
      course_id: 1,
      status: "active",
      nodes: [
        pathNode({
          id: 1,
          knowledge_node_id: "done",
          knowledge_node_name: "已完成",
          chapter_name: "第一章",
          status: "passed",
        }),
        pathNode({
          id: 2,
          knowledge_node_id: "active",
          knowledge_node_name: "当前节点",
          category: "algorithm",
          status: "active",
          personalization_strategy: "practice_heavy",
          resource_plan: ["doc", "code"],
          priority_score: 80,
        }),
        pathNode({
          id: 3,
          knowledge_node_id: "locked",
          knowledge_node_name: "下一节点",
          category: "tool",
          order_index: 2,
        }),
      ],
      chapters: [],
      candidate_nodes: [
        {
          knowledge_node_id: "candidate",
          name: "候选节点",
          category: "theory",
          order_index: 3,
          suggested_duration_minutes: 40,
          reason: "",
        },
      ],
      path_version: 1,
      summary: "",
      created_at: null,
    } as LearningPath;
    const graph = {
      nodes: [
        { id: "done", name: "已完成", category: "concept", description: "", course_id: 1, chapter_name: "第一章" },
        { id: "active", name: "当前节点", category: "algorithm", description: "", course_id: 1, chapter_name: "第二章" },
        { id: "locked", name: "下一节点", category: "tool", description: "", course_id: 1, chapter_name: "第二章" },
        { id: "candidate", name: "候选节点", category: "theory", description: "", course_id: 1, chapter_name: "第三章" },
        { id: "outside", name: "不在路径中", category: "concept", description: "", course_id: 1, chapter_name: "第三章" },
      ],
      edges: [],
    } as GraphData;

    const result = buildLearningPathGraph({ path, graph, currentNodeId: "active", limit: 6, courseId: 1 });

    expect(result.nodes.map((node) => node.id)).toEqual(["done", "active", "locked", "candidate"]);
    expect(result.edges.map((edge) => `${edge.source}->${edge.target}`)).toEqual([
      "done->active",
      "active->locked",
      "locked->candidate",
    ]);
    expect(result.nodes[0].mastery_status).toBe("mastered");
    expect(result.nodes[1].mastery_status).toBe("learning");
    expect(result.nodes[2].mastery_status).toBe("not_started");
  });

  it("does not create pseudo chapter names for path-only nodes", () => {
    const path = {
      id: 1,
      user_id: 1,
      course_id: 1,
      status: "active",
      nodes: [pathNode({ knowledge_node_id: "active", chapter_name: "", status: "active" })],
      chapters: [],
      candidate_nodes: [
        {
          knowledge_node_id: "candidate",
          name: "候选节点",
          category: "concept",
          order_index: 2,
          suggested_duration_minutes: 20,
          reason: "",
        },
      ],
      path_version: 1,
      summary: "",
      created_at: null,
    } as LearningPath;

    const result = buildLearningPathGraph({ path, graph: { nodes: [], edges: [] }, currentNodeId: "active" });

    expect(result.nodes.map((node) => node.chapter_name)).toEqual(["", ""]);
  });
});

describe("buildLearningPathRoute", () => {
  it("renders every planned path node and excludes optional candidates", () => {
    const nodes = [
      pathNode({ id: 1, knowledge_node_id: "node-1", knowledge_node_name: "已学 1", status: "passed", order_index: 0 }),
      pathNode({ id: 2, knowledge_node_id: "node-2", knowledge_node_name: "已学 2", status: "completed", order_index: 1 }),
      pathNode({ id: 3, knowledge_node_id: "node-3", knowledge_node_name: "已学 3", status: "branch_passed", order_index: 2 }),
      pathNode({ id: 4, knowledge_node_id: "node-4", knowledge_node_name: "已学 4", status: "passed", order_index: 3 }),
      pathNode({ id: 5, knowledge_node_id: "node-5", knowledge_node_name: "已学 5", status: "completed", order_index: 4 }),
      pathNode({ id: 6, knowledge_node_id: "node-6", knowledge_node_name: "已学 6", status: "passed", order_index: 5 }),
      pathNode({ id: 7, knowledge_node_id: "node-7", knowledge_node_name: "当前 7", status: "active", order_index: 6 }),
      pathNode({ id: 8, knowledge_node_id: "node-8", knowledge_node_name: "后续 8", order_index: 7 }),
      pathNode({ id: 9, knowledge_node_id: "node-9", knowledge_node_name: "后续 9", order_index: 8 }),
      pathNode({ id: 10, knowledge_node_id: "node-10", knowledge_node_name: "后续 10", order_index: 9 }),
    ];
    const path = {
      id: 1,
      user_id: 1,
      course_id: 1,
      status: "active",
      nodes,
      chapters: [],
      candidate_nodes: [
        {
          knowledge_node_id: "optional-1",
          name: "可选补充 1",
          category: "practice",
          order_index: 10,
          suggested_duration_minutes: 30,
          reason: "optional",
        },
      ],
      path_version: 1,
      summary: "",
      created_at: null,
    } as LearningPath;

    const route = buildLearningPathRoute({ path, graph: { nodes: [], edges: [] }, currentNodeId: "node-7", limit: 8 });

    expect(route.nodes.map((node) => node.sequence)).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]);
    expect(route.nodes.slice(0, 6).map((node) => node.status)).toEqual([
      "review",
      "review",
      "review",
      "review",
      "review",
      "review",
    ]);
    expect(route.nodes[6].status).toBe("learning");
    expect(route.nodes.map((node) => node.id)).not.toContain("optional-1");
  });
  it("renders completed path nodes as review nodes before the current node", () => {
    const path = {
      id: 1,
      user_id: 1,
      course_id: 1,
      status: "active",
      nodes: [
        pathNode({ id: 1, knowledge_node_id: "linear-regression", knowledge_node_name: "过参数线性回归", status: "passed" }),
        pathNode({ id: 2, knowledge_node_id: "training-set", knowledge_node_name: "训练集", status: "completed", order_index: 1 }),
        pathNode({ id: 3, knowledge_node_id: "loss-function", knowledge_node_name: "损失函数", status: "branch_passed", order_index: 2 }),
        pathNode({ id: 4, knowledge_node_id: "mcdiarmid", knowledge_node_name: "McDiarmid 不等式", status: "active", order_index: 3 }),
      ],
      chapters: [],
      candidate_nodes: [],
      path_version: 1,
      summary: "",
      created_at: null,
    } as LearningPath;

    const route = buildLearningPathRoute({ path, graph: { nodes: [], edges: [] }, currentNodeId: "mcdiarmid", limit: 8 });

    expect(route.nodes.map((node) => node.fullLabel)).toEqual(["过参数线性回归", "训练集", "损失函数", "McDiarmid 不等式"]);
    expect(route.nodes.map((node) => node.sequence)).toEqual([1, 2, 3, 4]);
    expect(route.nodes.map((node) => node.status)).toEqual(["review", "review", "review", "learning"]);
    expect(route.edges.map((edge) => `${edge.source}->${edge.target}`)).toEqual([
      "linear-regression->training-set",
      "training-set->loss-function",
      "loss-function->mcdiarmid",
    ]);
  });
  it("uses personalized Chinese titles and hides raw technical ids", () => {
    const path = {
      id: 1,
      user_id: 1,
      course_id: 1,
      status: "active",
      nodes: [
        pathNode({
          id: 2,
          knowledge_node_id: "linear-programming",
          knowledge_node_name: "linear-programming",
          status: "active",
          task_profile: { task_title: "线性规划入门任务" },
        }),
        pathNode({
          id: 3,
          knowledge_node_id: "mean-squared-error-loss",
          knowledge_node_name: "mean-squared-error-loss",
          order_index: 2,
        }),
      ],
      chapters: [],
      candidate_nodes: [],
      path_version: 1,
      summary: "",
      created_at: null,
    } as LearningPath;

    const route = buildLearningPathRoute({ path, graph: { nodes: [], edges: [] }, currentNodeId: "linear-programming" });

    expect(route.nodes.map((node) => node.fullLabel)).toEqual(["线性规划入门任务", "知识点 2"]);
    expect(route.nodes[0].status).toBe("learning");
    expect(route.nodes[1].status).toBe("locked");
  });


  it("skips technical-id nodes that are missing from the course graph", () => {
    const path = {
      id: 1,
      user_id: 1,
      course_id: 1,
      status: "active",
      nodes: [
        pathNode({ id: 2, knowledge_node_id: "known", knowledge_node_name: "已知节点", status: "active" }),
        pathNode({ id: 3, knowledge_node_id: "linear-programming", knowledge_node_name: "linear-programming", order_index: 2 }),
        pathNode({ id: 4, knowledge_node_id: "next", knowledge_node_name: "后续节点", order_index: 3 }),
      ],
      chapters: [],
      candidate_nodes: [],
      path_version: 1,
      summary: "",
      created_at: null,
    } as LearningPath;
    const graph = {
      nodes: [
        { id: "known", name: "已知节点", category: "concept", description: "", course_id: 1, chapter_name: "第一章" },
        { id: "next", name: "后续节点", category: "concept", description: "", course_id: 1, chapter_name: "第一章" },
      ],
      edges: [],
    } as GraphData;

    const route = buildLearningPathRoute({ path, graph, currentNodeId: "known" });

    expect(route.nodes.map((node) => node.id)).toEqual(["known", "next"]);
    expect(route.nodes.map((node) => node.fullLabel)).toEqual(["已知节点", "后续节点"]);
  });


  it("marks branching nodes as reinforcement tasks", () => {
    const path = {
      id: 1,
      user_id: 1,
      course_id: 1,
      status: "active",
      nodes: [
        pathNode({
          id: 2,
          knowledge_node_id: "linear-regression",
          knowledge_node_name: "线性回归",
          status: "branching",
          branch_id: 9,
          remediation_strategy: "先完成错题巩固",
        }),
        pathNode({ id: 3, knowledge_node_id: "next", knowledge_node_name: "后续节点", order_index: 2 }),
      ],
      chapters: [],
      candidate_nodes: [],
      path_version: 1,
      summary: "",
      created_at: null,
    } as LearningPath;

    const route = buildLearningPathRoute({ path, graph: { nodes: [], edges: [] }, currentNodeId: "linear-regression" });

    expect(route.nodes[0]).toMatchObject({
      id: "linear-regression",
      pathNodeId: 2,
      branchId: 9,
      status: "reinforcement",
      strategy: "reinforce",
      reason: "先完成错题巩固",
    });
    expect(route.nodes[0].fullLabel).toBe("补强练习：线性回归");
    expect(route.nodes[0].label).toContain("补强");
  });
  it("staggers nodes and creates curved route edges", () => {
    const path = {
      id: 1,
      user_id: 1,
      course_id: 1,
      status: "active",
      nodes: [
        pathNode({ id: 2, knowledge_node_id: "a", knowledge_node_name: "节点一", status: "active" }),
        pathNode({ id: 3, knowledge_node_id: "b", knowledge_node_name: "节点二", order_index: 2 }),
        pathNode({ id: 4, knowledge_node_id: "c", knowledge_node_name: "节点三", order_index: 3 }),
      ],
      chapters: [],
      candidate_nodes: [],
      path_version: 1,
      summary: "",
      created_at: null,
    } as LearningPath;

    const route = buildLearningPathRoute({ path, graph: { nodes: [], edges: [] }, currentNodeId: "a" });

    expect(new Set(route.nodes.map((node) => node.y)).size).toBeGreaterThan(1);
    expect(route.edges).toHaveLength(2);
    expect(route.edges.every((edge) => edge.path.includes(" C "))).toBe(true);
  });
});