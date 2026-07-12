import React from "react";
import { Composition, registerRoot } from "remotion";
import { ResourceVideo, type VideoSpec } from "./VideoResource";

const defaultSpec: VideoSpec = {
  title: "智径课堂：学习节点导学视频",
  subtitle: "用一段短视频梳理目标、概念、例题和自测方向",
  node_name: "当前知识点",
  description: "智径课堂根据知识图谱与学习路径生成的个性化教学视频。",
  fps: 30,
  width: 1280,
  height: 720,
  duration_seconds: 40,
  scenes: [
    {
      heading: "先看学习目标",
      narration: "这一节我们先明确要解决的问题，再把关键概念放进学习路径里理解。",
      visual: "智径课堂目标卡片，显示本节任务、前置知识和完成标准",
      bullets: ["明确目标", "连接前置", "锁定重点"],
      duration_seconds: 10,
    },
    {
      heading: "拆开核心概念",
      narration: "把概念拆成定义、条件和常见误区，先建立稳定的理解框架。",
      visual: "三栏知识卡，从左到右展示定义、条件、误区",
      bullets: ["定义", "条件", "误区"],
      duration_seconds: 10,
    },
    {
      heading: "跟着例子走一遍",
      narration: "通过一个小例题把抽象概念落到具体步骤，帮助你判断自己是否真正会用。",
      visual: "例题演算面板，步骤按时间线逐步点亮",
      bullets: ["读题", "建模", "验证"],
      duration_seconds: 10,
    },
    {
      heading: "收束到下一步",
      narration: "最后回到本节目标，确认要记住的结论，并进入练习或自测。",
      visual: "智径课堂总结面板，勾选本节要点和后续行动",
      bullets: ["记住结论", "完成练习", "更新掌握度"],
      duration_seconds: 10,
    },
  ],
};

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
        const durationSeconds = Math.max(12, Math.min(spec.duration_seconds || 45, 120));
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
