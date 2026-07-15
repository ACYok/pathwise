import React from "react";
import { Composition, registerRoot } from "remotion";
import { ResourceVideo } from "./VideoResource";
import type { VideoSpec } from "./storyboard";

type TeacherLedDefaultSpec = VideoSpec & {
  teaching_goal: string;
  hook: string;
  summary: string;
  checkpoint_question: string;
};

const defaultSpec: TeacherLedDefaultSpec = {
  title: "智径课堂：学习节点导学视频",
  subtitle: "像老师讲课一样拆解目标、概念、例题和自测方向",
  node_name: "进程调度",
  description: "操作系统根据调度策略把 CPU 时间分配给不同进程。",
  teaching_goal: "理解调度为什么需要在公平、效率和响应速度之间做权衡。",
  hook: "为什么有的程序会一直等不到 CPU？",
  summary: "调度算法的核心，是根据不同目标在公平、效率和响应之间做选择。",
  checkpoint_question: "短作业优先可能造成什么问题？",
  fps: 30,
  width: 1280,
  height: 720,
  duration_seconds: 48,
  shots: [
    {
      type: "hook",
      heading: "先看一个排队问题",
      narration: "把 CPU 想象成一个只能服务一个人的窗口，多个进程会同时在队列里等待。",
      teacher_cue: "在白板左侧画出等待队列，先圈出等待时间。",
      board_steps: [
        { label: "场景", content: "多个进程同时等待 CPU", kind: "definition" },
        { label: "问题", content: "先服务谁，会改变每个进程的体验", kind: "warning" },
        { label: "目标", content: "找到一种可解释、可比较的调度规则", kind: "check" },
      ],
      emphasis: ["等待队列", "先服务谁", "调度规则"],
      duration_seconds: 12,
    },
    {
      type: "concept",
      heading: "调度不是只追求快",
      narration: "调度策略要同时考虑平均等待时间、响应速度，以及有没有进程被长期忽略。",
      teacher_cue: "把公平、效率、响应写成三列，逐列解释它们为什么会冲突。",
      board_steps: [
        { label: "效率", content: "让 CPU 尽量少空闲，整体完成得更快", kind: "definition" },
        { label: "响应", content: "交互任务希望尽快得到第一次反馈", kind: "example" },
        { label: "公平", content: "不能让某些进程长期拿不到 CPU", kind: "warning" },
      ],
      emphasis: ["效率", "响应", "公平"],
      duration_seconds: 12,
    },
    {
      type: "example",
      heading: "用短作业优先走一遍",
      narration: "如果我们总是先处理预计运行时间短的进程，平均等待时间可能降低，但长任务会面临风险。",
      teacher_cue: "在白板中间写 P1、P2、P3 的运行时间，再按短作业优先排序。",
      board_steps: [
        { label: "输入", content: "P1=8 分钟，P2=2 分钟，P3=1 分钟", kind: "example" },
        { label: "排序", content: "短作业优先：P3 → P2 → P1", kind: "step" },
        { label: "代价", content: "新的短任务不断到来时，长任务可能一直等待", kind: "warning" },
      ],
      emphasis: ["短作业优先", "平均等待", "长任务"],
      duration_seconds: 12,
    },
    {
      type: "summary",
      heading: "收束到一个判断",
      narration: "选择调度算法时，要先说明目标，再解释它牺牲了什么。",
      teacher_cue: "把三条结论勾选出来，最后留出自测问题。",
      board_steps: [
        { label: "结论一", content: "调度规则决定 CPU 先给谁", kind: "summary" },
        { label: "结论二", content: "不同规则会优化不同指标", kind: "summary" },
        { label: "自测", content: "短作业优先为什么可能不公平？", kind: "check" },
      ],
      emphasis: ["目标", "指标", "取舍"],
      duration_seconds: 12,
    },
  ],
};

function getDurationSeconds(spec: VideoSpec) {
  if (spec.shots?.length) {
    return spec.shots.reduce((total, shot) => total + Math.max(4, Math.min(22, shot.duration_seconds || 10)), 0);
  }

  return spec.duration_seconds || 45;
}

const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="ResourceVideo"
      component={ResourceVideo}
      durationInFrames={defaultSpec.duration_seconds * defaultSpec.fps}
      fps={defaultSpec.fps}
      width={defaultSpec.width}
      height={defaultSpec.height}
      defaultProps={{ spec: defaultSpec }}
      calculateMetadata={({ props }) => {
        const spec = props.spec as VideoSpec;
        const fps = spec.fps || 30;
        const durationSeconds = Math.max(12, Math.min(getDurationSeconds(spec), 120));
        return {
          durationInFrames: Math.ceil(durationSeconds * fps),
          fps,
          width: spec.width || 1280,
          height: spec.height || 720,
        };
      }}
    />
  );
};

registerRoot(RemotionRoot);
