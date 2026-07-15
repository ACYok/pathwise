import { describe, expect, it } from "vitest";
import {
  getActiveBoardStepIndex,
  getShotAtFrame,
  normalizeVideoShots,
  type VideoSpec,
} from "./storyboard";

describe("teacher-led storyboard helpers", () => {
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
});
