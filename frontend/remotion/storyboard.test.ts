import { describe, expect, it } from "vitest";
import {
  getActiveBoardStepIndex,
  getShotAtFrame,
  normalizeVideoShots,
  type VideoSpec,
} from "./storyboard";

describe("teacher-led storyboard helpers", () => {
  it("accepts a teacher-led default spec with shots", () => {
    const spec: VideoSpec = {
      title: "智径课堂：进程调度",
      subtitle: "像老师讲课一样理解调度策略",
      node_name: "进程调度",
      description: "操作系统中的 CPU 分配策略",
      teaching_goal: "理解调度为什么需要权衡等待时间和响应时间",
      hook: "为什么有的程序会一直等不到 CPU？",
      summary: "调度算法是在公平、效率和响应之间做权衡。",
      checkpoint_question: "短作业优先可能造成什么问题？",
      fps: 30,
      width: 1280,
      height: 720,
      duration_seconds: 48,
      shots: [
        {
          type: "hook",
          heading: "先看一个排队问题",
          narration: "把 CPU 想象成一个只能服务一个人的窗口。",
          teacher_cue: "在白板左侧画出等待队列。",
          board_steps: [
            { label: "场景", content: "多个进程同时等待 CPU", kind: "definition" },
            { label: "问题", content: "先服务谁会影响整体体验", kind: "warning" },
          ],
          emphasis: ["等待", "先服务谁"],
          duration_seconds: 12,
        },
        {
          type: "concept",
          heading: "调度不是只追求快",
          narration: "调度策略要同时考虑公平、效率和响应速度。",
          teacher_cue: "把公平、效率、响应写成三列。",
          board_steps: [
            { label: "效率", content: "让 CPU 尽量少空闲", kind: "definition" },
            { label: "公平", content: "不能让某些进程长期等待", kind: "warning" },
          ],
          emphasis: ["公平", "效率", "响应"],
          duration_seconds: 12,
        },
        {
          type: "example",
          heading: "用短作业优先走一遍",
          narration: "先处理预计运行时间短的进程，平均等待时间可能下降。",
          teacher_cue: "写出 P1、P2、P3 的运行时间并排序。",
          board_steps: [
            { label: "输入", content: "P1=8 分钟，P2=2 分钟，P3=1 分钟", kind: "example" },
            { label: "排序", content: "短作业优先：P3 → P2 → P1", kind: "step" },
          ],
          emphasis: ["短作业优先", "平均等待"],
          duration_seconds: 12,
        },
        {
          type: "summary",
          heading: "收束到一个判断",
          narration: "选择调度算法时，要说明目标，也要说明牺牲了什么。",
          teacher_cue: "把三条结论勾选出来，最后留出自测问题。",
          board_steps: [
            { label: "结论", content: "调度算法是在不同指标之间做取舍", kind: "summary" },
            { label: "自测", content: "短作业优先为什么可能不公平？", kind: "check" },
          ],
          emphasis: ["取舍", "自测"],
          duration_seconds: 12,
        },
      ],
    };

    expect(spec.teaching_goal).toContain("权衡");
    expect(spec.hook).toContain("CPU");
    expect(spec.summary).toContain("公平");
    expect(spec.checkpoint_question).toContain("短作业优先");

    const shots = normalizeVideoShots(spec);

    expect(shots.map((shot) => shot.type)).toEqual(["hook", "concept", "example", "summary"]);
    expect(shots.every((shot) => shot.board_steps.length > 0)).toBe(true);
    expect(shots[0].teacher_cue).toContain("白板");
  });

  it("converts legacy scenes into teacher-led shots", () => {
    const spec: VideoSpec = {
      title: "旧格式",
      subtitle: "旧格式也可渲染",
      node_name: "进程调度",
      description: "操作系统调度策略",
      fps: 30,
      width: 1280,
      height: 720,
      duration_seconds: 10,
      scenes: [
        {
          heading: "拆开核心概念",
          narration: "先看定义，再看条件。",
          visual: "三栏结构图",
          bullets: ["定义", "条件"],
          duration_seconds: 10,
        },
      ],
    };

    const shots = normalizeVideoShots(spec);

    expect(shots).toHaveLength(1);
    expect(shots[0].heading).toBe("拆开核心概念");
    expect(shots[0].teacher_cue).toBe("围绕三栏结构图逐步讲解。");
    expect(shots[0].board_steps.map((step) => step.content)).toEqual(["定义", "条件"]);
  });

  it("selects the active shot and board step by frame", () => {
    const shots = [
      {
        type: "hook" as const,
        heading: "开场",
        narration: "先提出问题。",
        teacher_cue: "写下问题。",
        board_steps: [
          { label: "问题", content: "为什么要学它？", kind: "definition" as const },
          { label: "目标", content: "找到学习目标", kind: "check" as const },
        ],
        emphasis: ["问题"],
        duration_seconds: 10,
      },
      {
        type: "summary" as const,
        heading: "总结",
        narration: "收束本节。",
        teacher_cue: "勾选总结。",
        board_steps: [{ label: "结论", content: "记住关键步骤", kind: "check" as const }],
        emphasis: ["结论"],
        duration_seconds: 8,
      },
    ];

    expect(getShotAtFrame(shots, 0, 30).sceneIndex).toBe(0);
    expect(getShotAtFrame(shots, 330, 30).sceneIndex).toBe(1);
    expect(getActiveBoardStepIndex(shots[0], 0, 30)).toBe(0);
    expect(getActiveBoardStepIndex(shots[0], 180, 30)).toBe(1);
  });

  it("normalizes empty board steps into a renderable fallback step", () => {
    const spec: VideoSpec = {
      title: "空板书",
      subtitle: "仍要可渲染",
      node_name: "空板书节点",
      description: "没有 bullets 或 board_steps",
      fps: 30,
      width: 1280,
      height: 720,
      duration_seconds: 10,
      shots: [
        {
          type: "concept",
          heading: "没有板书",
          narration: "这条分镜缺少板书步骤。",
          teacher_cue: "补一条安全板书。",
          board_steps: [],
          emphasis: [],
          duration_seconds: 10,
        },
      ],
      scenes: [
        {
          heading: "旧格式空 bullet",
          narration: "旧格式也要安全。",
          visual: "白板",
          bullets: [],
          duration_seconds: 10,
        },
      ],
    };

    const shots = normalizeVideoShots(spec);

    expect(shots[0].board_steps.length).toBeGreaterThan(0);
    expect(shots[0].board_steps[0].content).toBeTruthy();
  });

  it("adds a fallback board step for legacy scenes without bullets", () => {
    const shots = normalizeVideoShots({
      title: "旧格式空 bullet",
      node_name: "旧节点",
      fps: 30,
      width: 1280,
      height: 720,
      duration_seconds: 10,
      scenes: [
        {
          heading: "旧格式空 bullet",
          narration: "没有 bullet 也能渲染。",
          visual: "白板",
          bullets: [],
          duration_seconds: 10,
        },
      ],
    });

    expect(shots[0].board_steps).toHaveLength(1);
    expect(shots[0].board_steps[0].kind).toBe("definition");
  });

  it("accepts backend fallback step kinds and practice shots", () => {
    const spec: VideoSpec = {
      title: "后端样本",
      fps: 30,
      width: 1280,
      height: 720,
      duration_seconds: 12,
      shots: [
        {
          type: "practice",
          heading: "练习",
          narration: "做一道题。",
          teacher_cue: "写下步骤。",
          board_steps: [
            { label: "步骤", content: "先读题", kind: "step" },
            { label: "结论", content: "总结答案", kind: "summary" },
          ],
          emphasis: ["步骤"],
          duration_seconds: 12,
        },
      ],
    };

    const shots = normalizeVideoShots(spec);

    expect(shots[0].type).toBe("practice");
    expect(shots[0].board_steps.map((step) => step.kind)).toEqual(["step", "summary"]);
  });

  it("normalizes invalid shot and board step fields into safe values", () => {
    const shots = normalizeVideoShots({
      title: "异常字段",
      fps: 30,
      width: 1280,
      height: 720,
      duration_seconds: 10,
      shots: [
        {
          type: "unknown" as never,
          heading: "异常分镜",
          narration: "异常字段也要可渲染。",
          teacher_cue: "修正字段。",
          board_steps: [
            { label: "缺 kind", content: "补默认 kind" } as never,
            { label: "坏 kind", content: "替换非法 kind", kind: "bad" as never },
          ],
          emphasis: [],
          duration_seconds: Number.NaN,
        },
      ],
    });

    expect(shots[0].type).toBe("concept");
    expect(shots[0].duration_seconds).toBe(10);
    expect(shots[0].board_steps.map((step) => step.kind)).toEqual(["definition", "example"]);
    expect(getShotAtFrame(shots, 0, 30).localFrame).toBe(0);
  });
});
