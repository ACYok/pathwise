import React from "react";
import {
  AbsoluteFill,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import {
  getActiveBoardStepIndex,
  getShotAtFrame,
  normalizeVideoShots,
  type BoardStep,
  type VideoSpec,
} from "./storyboard";

type TeacherLedVideoSpec = VideoSpec & {
  teaching_goal?: string;
  hook?: string;
  summary?: string;
  checkpoint_question?: string;
};

const shotTypeLabels: Record<string, string> = {
  hook: "引入",
  concept: "概念",
  example: "例题",
  practice: "练习",
  summary: "总结",
  mistake: "易错",
};

const stepKindColors: Record<BoardStep["kind"], { border: string; bg: string; text: string }> = {
  definition: { border: "#2f6f9f", bg: "#edf7fb", text: "#12445d" },
  formula: { border: "#6f5fa8", bg: "#f1eefb", text: "#382c65" },
  example: { border: "#b56a14", bg: "#fff5e6", text: "#714006" },
  warning: { border: "#b43b35", bg: "#fff0ee", text: "#7b211e" },
  check: { border: "#17663f", bg: "#edf7f0", text: "#13452f" },
  step: { border: "#4f6787", bg: "#eef4fb", text: "#253c5a" },
  summary: { border: "#0f766e", bg: "#ecf8f7", text: "#064d49" },
};

function getStepKindLabel(kind: BoardStep["kind"]) {
  const labels: Record<BoardStep["kind"], string> = {
    definition: "定义",
    formula: "公式",
    example: "例子",
    warning: "注意",
    check: "检查",
    step: "步骤",
    summary: "归纳",
  };

  return labels[kind];
}

function getShotFrames(durationSeconds: number, fps: number) {
  return Math.max(1, Math.round((durationSeconds || 10) * fps));
}

function compactText(value: string, fallback: string) {
  return value?.trim() || fallback;
}

const BoardLine: React.FC<{
  step: BoardStep;
  index: number;
  active: boolean;
  frame: number;
  fps: number;
}> = ({ step, index, active, frame, fps }) => {
  const colors = stepKindColors[step.kind];
  const appear = spring({
    frame: frame - index * 7,
    fps,
    config: { damping: 18, stiffness: 120, mass: 0.75 },
  });
  const opacity = interpolate(appear, [0, 1], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const y = interpolate(appear, [0, 1], [16, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <div
      style={{
        opacity,
        transform: `translateY(${y}px)`,
        display: "grid",
        gridTemplateColumns: "112px 1fr",
        gap: 18,
        alignItems: "start",
        padding: "13px 14px",
        borderRadius: 8,
        border: `2px solid ${active ? colors.border : "rgba(29, 55, 47, .14)"}`,
        background: active ? colors.bg : "rgba(255, 255, 255, .68)",
        boxShadow: active ? "0 10px 22px rgba(35, 58, 48, .12)" : "none",
      }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 8,
          color: colors.text,
          fontSize: 17,
          fontWeight: 900,
          whiteSpace: "nowrap",
        }}
      >
        <span
          style={{
            width: 26,
            height: 26,
            borderRadius: 6,
            display: "grid",
            placeItems: "center",
            background: active ? colors.border : "rgba(29, 55, 47, .1)",
            color: active ? "#fff" : colors.text,
            fontSize: 15,
            fontWeight: 900,
          }}
        >
          {index + 1}
        </span>
        {step.label}
      </div>
      <div>
        <div
          style={{
            color: active ? colors.text : "#20352d",
            fontSize: 25,
            lineHeight: 1.34,
            fontWeight: active ? 900 : 760,
            letterSpacing: 0,
          }}
        >
          {step.content}
        </div>
        {step.note ? (
          <div style={{ marginTop: 7, color: "#66746b", fontSize: 17, lineHeight: 1.42 }}>
            {step.note}
          </div>
        ) : null}
      </div>
    </div>
  );
};

export const ResourceVideo: React.FC<{ spec: TeacherLedVideoSpec }> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const shots = normalizeVideoShots(spec);
  const { shot, localFrame, sceneIndex } = getShotAtFrame(shots, frame, fps);
  const activeStepIndex = getActiveBoardStepIndex(shot, localFrame, fps);
  const visibleSteps = shot.board_steps.slice(0, activeStepIndex + 1);
  const shotFrames = getShotFrames(shot.duration_seconds, fps);
  const totalShots = shots.length;
  const progress = interpolate(localFrame, [0, shotFrames], [0, 100], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const boardEnter = spring({
    frame: localFrame,
    fps,
    config: { damping: 22, stiffness: 105 },
  });
  const boardY = interpolate(boardEnter, [0, 1], [18, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const fade = interpolate(localFrame, [0, 10, Math.max(12, shotFrames - 12), shotFrames], [0, 1, 1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const currentStep = shot.board_steps[Math.min(activeStepIndex, shot.board_steps.length - 1)];
  const progressText = `${String(sceneIndex + 1).padStart(2, "0")} / ${String(totalShots).padStart(2, "0")}`;

  return (
    <AbsoluteFill
      style={{
        background: "#eef2ed",
        fontFamily: "Microsoft YaHei, Noto Sans SC, sans-serif",
        color: "#15231d",
      }}
    >
      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "linear-gradient(90deg, rgba(23, 102, 63, .055) 0 1px, transparent 1px 84px), linear-gradient(0deg, rgba(47, 111, 159, .045) 0 1px, transparent 1px 72px)",
        }}
      />

      <header
        style={{
          position: "absolute",
          left: 0,
          top: 0,
          right: 0,
          height: 78,
          background: "#13241d",
          color: "#f7fbf8",
          display: "grid",
          gridTemplateColumns: "300px 1fr 340px",
          alignItems: "center",
          padding: "0 36px",
          gap: 24,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
          <div
            style={{
              width: 42,
              height: 42,
              borderRadius: 8,
              background: "#f0c85a",
              color: "#16221d",
              display: "grid",
              placeItems: "center",
              fontSize: 21,
              fontWeight: 900,
            }}
          >
            智
          </div>
          <div>
            <div style={{ fontSize: 22, lineHeight: 1.1, fontWeight: 900 }}>智径课堂</div>
            <div style={{ marginTop: 5, color: "#b9c8bf", fontSize: 14, lineHeight: 1.1 }}>
              老师讲解型微课
            </div>
          </div>
        </div>
        <div style={{ minWidth: 0 }}>
          <div style={{ color: "#b9c8bf", fontSize: 15, lineHeight: 1.2 }}>当前知识点</div>
          <div
            style={{
              marginTop: 3,
              overflow: "hidden",
              textOverflow: "ellipsis",
              whiteSpace: "nowrap",
              fontSize: 24,
              lineHeight: 1.15,
              fontWeight: 860,
            }}
          >
            {compactText(spec.node_name || "", spec.title)}
          </div>
        </div>
        <div style={{ justifySelf: "stretch" }}>
          <div style={{ display: "flex", justifyContent: "space-between", color: "#dbe7df", fontSize: 16, fontWeight: 800 }}>
            <span>{shotTypeLabels[shot.type] || "分镜"}</span>
            <span>{progressText}</span>
          </div>
          <div style={{ marginTop: 9, height: 8, borderRadius: 4, background: "rgba(255, 255, 255, .14)", overflow: "hidden" }}>
            <div style={{ width: `${progress}%`, height: "100%", background: "#f0c85a" }} />
          </div>
        </div>
      </header>

      <div
        style={{
          position: "absolute",
          left: 34,
          right: 34,
          top: 100,
          bottom: 88,
          display: "grid",
          gridTemplateColumns: "276px 1fr",
          gap: 22,
          opacity: fade,
          transform: `translateY(${boardY}px)`,
        }}
      >
        <aside
          style={{
            borderRadius: 8,
            border: "1px solid #d5dfd8",
            background: "#fbfcfa",
            padding: 18,
            display: "grid",
            gridTemplateRows: "auto auto 1fr",
            gap: 15,
            boxShadow: "0 14px 28px rgba(28, 53, 38, .1)",
          }}
        >
          <section>
            <div style={{ color: "#17663f", fontSize: 15, fontWeight: 900 }}>教学目标</div>
            <div style={{ marginTop: 8, fontSize: 18, lineHeight: 1.45, color: "#21352d", fontWeight: 760 }}>
              {compactText(spec.teaching_goal || "", spec.subtitle || "理解本节知识点的核心结构")}
            </div>
          </section>

          <section
            style={{
              borderRadius: 8,
              background: "#f7f0db",
              border: "1px solid #ead79c",
              padding: 13,
            }}
          >
            <div style={{ color: "#7c5312", fontSize: 15, fontWeight: 900 }}>讲师提示</div>
            <div style={{ marginTop: 7, color: "#4a3513", fontSize: 17, lineHeight: 1.42, fontWeight: 720 }}>
              {shot.teacher_cue}
            </div>
          </section>

          <section style={{ minHeight: 0 }}>
            <div style={{ color: "#4f6787", fontSize: 15, fontWeight: 900, marginBottom: 10 }}>分镜目录</div>
            <div style={{ display: "grid", gap: 8 }}>
              {shots.map((item, index) => {
                const active = index === sceneIndex;

                return (
                  <div
                    key={`${item.type}-${item.heading}-${index}`}
                    style={{
                      display: "grid",
                      gridTemplateColumns: "28px 1fr",
                      gap: 9,
                      alignItems: "center",
                      borderRadius: 8,
                      padding: "9px 10px",
                      background: active ? "#e9f3ed" : "transparent",
                      border: active ? "1px solid #9dc5ad" : "1px solid transparent",
                    }}
                  >
                    <div
                      style={{
                        width: 25,
                        height: 25,
                        borderRadius: 6,
                        display: "grid",
                        placeItems: "center",
                        background: active ? "#17663f" : "#dfe8e2",
                        color: active ? "#fff" : "#5c6c62",
                        fontSize: 13,
                        fontWeight: 900,
                      }}
                    >
                      {index + 1}
                    </div>
                    <div style={{ minWidth: 0 }}>
                      <div
                        style={{
                          color: active ? "#123b27" : "#4c5d52",
                          fontSize: 15,
                          lineHeight: 1.25,
                          fontWeight: active ? 900 : 760,
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                          whiteSpace: "nowrap",
                        }}
                      >
                        {item.heading}
                      </div>
                      <div style={{ marginTop: 2, color: "#738177", fontSize: 12, lineHeight: 1.2 }}>
                        {shotTypeLabels[item.type] || item.type}
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        </aside>

        <main
          style={{
            borderRadius: 8,
            background: "#fdfefb",
            border: "1px solid #ccd9d0",
            display: "grid",
            gridTemplateRows: "auto 1fr auto",
            overflow: "hidden",
            boxShadow: "0 18px 34px rgba(28, 53, 38, .12)",
          }}
        >
          <div
            style={{
              padding: "21px 28px 15px",
              borderBottom: "1px solid #dce6df",
              display: "grid",
              gridTemplateColumns: "1fr auto",
              alignItems: "end",
              gap: 18,
            }}
          >
            <div>
              <div style={{ color: "#17663f", fontSize: 16, lineHeight: 1.1, fontWeight: 900 }}>
                {compactText(spec.hook || "", spec.description || "课堂板书")}
              </div>
              <h1
                style={{
                  margin: "7px 0 0",
                  color: "#14241d",
                  fontSize: 34,
                  lineHeight: 1.16,
                  letterSpacing: 0,
                  fontWeight: 920,
                }}
              >
                {shot.heading}
              </h1>
            </div>
            <div
              style={{
                borderRadius: 8,
                background: "#eef4fb",
                color: "#253c5a",
                border: "1px solid #cad9e9",
                padding: "9px 12px",
                fontSize: 15,
                lineHeight: 1.2,
                fontWeight: 900,
              }}
            >
              当前：{currentStep ? getStepKindLabel(currentStep.kind) : "板书"}
            </div>
          </div>

          <div
            style={{
              margin: 24,
              borderRadius: 8,
              border: "2px solid #bdd0c3",
              background:
                "linear-gradient(90deg, rgba(23, 102, 63, .035) 0 1px, transparent 1px 42px), linear-gradient(0deg, rgba(47, 111, 159, .032) 0 1px, transparent 1px 36px), #fffef8",
              padding: 23,
              minHeight: 0,
              display: "grid",
              gridTemplateRows: "1fr auto",
              gap: 16,
            }}
          >
            <div style={{ display: "grid", alignContent: "start", gap: 12 }}>
              {visibleSteps.map((step, index) => (
                <BoardLine
                  key={`${step.label}-${step.content}-${index}`}
                  step={step}
                  index={index}
                  active={index === activeStepIndex}
                  frame={localFrame}
                  fps={fps}
                />
              ))}
            </div>

            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 16 }}>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                {shot.emphasis.slice(0, 4).map((item) => (
                  <span
                    key={item}
                    style={{
                      borderRadius: 8,
                      background: "#13241d",
                      color: "#f7fbf8",
                      padding: "7px 11px",
                      fontSize: 15,
                      lineHeight: 1.1,
                      fontWeight: 850,
                    }}
                  >
                    {item}
                  </span>
                ))}
              </div>
              {shot.type === "summary" ? (
                <div
                  style={{
                    maxWidth: 430,
                    borderRadius: 8,
                    background: "#fff5e6",
                    color: "#714006",
                    border: "1px solid #ebc178",
                    padding: "11px 13px",
                    fontSize: 18,
                    lineHeight: 1.35,
                    fontWeight: 820,
                  }}
                >
                  自测问题：{compactText(spec.checkpoint_question || "", "你能复述本节的核心判断吗？")}
                </div>
              ) : null}
            </div>
          </div>

          {shot.type === "summary" ? (
            <div
              style={{
                padding: "0 28px 20px",
                color: "#405047",
                fontSize: 18,
                lineHeight: 1.4,
                fontWeight: 760,
              }}
            >
              {compactText(spec.summary || "", "回到学习目标，确认本节结论并准备自测。")}
            </div>
          ) : null}
        </main>
      </div>

      <footer
        style={{
          position: "absolute",
          left: 34,
          right: 34,
          bottom: 22,
          minHeight: 48,
          borderRadius: 8,
          background: "rgba(19, 36, 29, .94)",
          color: "#f7fbf8",
          display: "grid",
          gridTemplateColumns: "84px 1fr",
          alignItems: "center",
          gap: 16,
          padding: "10px 20px",
          boxShadow: "0 14px 28px rgba(19, 36, 29, .2)",
        }}
      >
        <div style={{ color: "#f0c85a", fontSize: 18, fontWeight: 900 }}>同步字幕</div>
        <div style={{ fontSize: 23, lineHeight: 1.35, fontWeight: 760 }}>{shot.narration}</div>
      </footer>
    </AbsoluteFill>
  );
};

export type { TeacherLedVideoSpec as VideoSpec };
