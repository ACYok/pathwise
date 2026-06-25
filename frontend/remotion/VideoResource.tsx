import React from "react";
import {
  AbsoluteFill,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

export interface VideoScene {
  heading: string;
  narration: string;
  visual: string;
  bullets: string[];
  duration_seconds: number;
}

export interface VideoSpec {
  title: string;
  subtitle: string;
  node_name: string;
  description: string;
  fps: number;
  width: number;
  height: number;
  duration_seconds: number;
  scenes: VideoScene[];
}

const fallbackScene: VideoScene = {
  heading: "先看学习目标",
  narration: "智学学习中心会把当前知识点拆成目标、概念、例题和练习方向。",
  visual: "学习中心知识卡片，突出本节目标与关键路径",
  bullets: ["明确目标", "理解概念", "完成自测"],
  duration_seconds: 10,
};

function getSceneAtFrame(scenes: VideoScene[], frame: number, fps: number) {
  let cursor = 0;
  for (const scene of scenes) {
    const frames = Math.max(1, Math.round((scene.duration_seconds || 8) * fps));
    if (frame < cursor + frames) {
      return { scene, localFrame: frame - cursor, sceneFrames: frames };
    }
    cursor += frames;
  }
  const fallback = scenes[scenes.length - 1] || fallbackScene;
  return { scene: fallback, localFrame: 0, sceneFrames: Math.round((fallback.duration_seconds || 8) * fps) };
}

const palette = ["#17663f", "#2f6f9f", "#b56a14", "#5b6b2f", "#0f766e"];

export const ResourceVideo: React.FC<{ spec: VideoSpec }> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const scenes = spec.scenes?.length ? spec.scenes : [fallbackScene];
  const { scene, localFrame, sceneFrames } = getSceneAtFrame(scenes, frame, fps);
  const sceneIndex = Math.max(0, scenes.indexOf(scene));
  const accent = palette[sceneIndex % palette.length];
  const enter = spring({ frame: localFrame, fps, config: { damping: 20, stiffness: 110 } });
  const progress = interpolate(localFrame, [0, sceneFrames], [0, 100], { extrapolateRight: "clamp" });
  const cardY = interpolate(enter, [0, 1], [24, 0]);
  const opacity = interpolate(localFrame, [0, 12, sceneFrames - 10, sceneFrames], [0, 1, 1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill style={{ background: "#f4f7f2", fontFamily: "Microsoft YaHei, Noto Sans SC, sans-serif", color: "#17231c" }}>
      <div style={{ position: "absolute", inset: 0, background: "linear-gradient(90deg, rgba(23,102,63,.08) 0 1px, transparent 1px 120px), linear-gradient(0deg, rgba(23,102,63,.06) 0 1px, transparent 1px 96px)" }} />
      <div style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: 18, background: accent }} />
      <div style={{ position: "absolute", left: 18, top: 0, right: 0, height: 86, background: "#10261b" }} />

      <div style={{ position: "absolute", top: 22, left: 56, right: 56, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          <div style={{ width: 42, height: 42, borderRadius: 8, background: "#e4f2e9", color: "#17663f", display: "grid", placeItems: "center", fontSize: 22, fontWeight: 900 }}>学</div>
          <div>
            <div style={{ fontSize: 22, fontWeight: 800, color: "#f6fbf8" }}>智学 · 学习中心</div>
            <div style={{ marginTop: 4, fontSize: 15, color: "#b8c9be" }}>{spec.node_name || "当前知识点"}</div>
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
          <div style={{ color: "#cbd9d0", fontSize: 16, fontWeight: 700 }}>第 {String(sceneIndex + 1).padStart(2, "0")} 幕</div>
          <div style={{ width: 250, height: 7, borderRadius: 4, background: "rgba(255,255,255,.16)", overflow: "hidden" }}>
            <div style={{ width: `${progress}%`, height: "100%", background: "#e4f2e9" }} />
          </div>
        </div>
      </div>

      <div style={{ position: "absolute", left: 62, right: 54, top: 124, bottom: 54, display: "grid", gridTemplateColumns: "1.08fr .92fr", gap: 26, opacity, transform: `translateY(${cardY}px)` }}>
        <section style={{ display: "flex", flexDirection: "column", justifyContent: "center", padding: "8px 20px 8px 0" }}>
          <div style={{ width: 96, height: 6, borderRadius: 3, background: accent, marginBottom: 24 }} />
          <h1 style={{ margin: 0, fontSize: 54, lineHeight: 1.12, letterSpacing: 0, maxWidth: 650 }}>{scene.heading}</h1>
          <p style={{ margin: "24px 0 0", fontSize: 24, lineHeight: 1.58, color: "#405047", maxWidth: 700 }}>{scene.narration}</p>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginTop: 30 }}>
            {(scene.bullets || []).map((item) => (
              <span key={item} style={{ padding: "8px 13px", borderRadius: 8, background: "#fff", color: "#26352c", border: "1px solid #dbe8e0", fontSize: 18, fontWeight: 700 }}>{item}</span>
            ))}
          </div>
        </section>

        <aside style={{ borderRadius: 8, background: "#fff", border: "1px solid #dfe9e3", boxShadow: "0 18px 42px rgba(28, 53, 38, .12)", padding: 30, display: "flex", flexDirection: "column", justifyContent: "space-between" }}>
          <div>
            <div style={{ width: 62, height: 62, borderRadius: 8, background: accent, color: "#fff", display: "grid", placeItems: "center", fontSize: 28, fontWeight: 900 }}>智</div>
            <h2 style={{ margin: "26px 0 12px", fontSize: 32, lineHeight: 1.22, letterSpacing: 0 }}>{spec.title || "智学学习中心教学视频"}</h2>
            <p style={{ margin: 0, fontSize: 19, lineHeight: 1.6, color: "#66746b" }}>{spec.subtitle || "围绕当前知识点生成的个性化学习资源"}</p>
          </div>
          <div style={{ minHeight: 146, borderRadius: 8, background: "#f7faf8", border: "1px solid #e1eee6", padding: 22 }}>
            <div style={{ color: accent, fontSize: 18, fontWeight: 900, marginBottom: 12 }}>画面设计</div>
            <div style={{ fontSize: 22, lineHeight: 1.5, color: "#26352c" }}>{scene.visual}</div>
          </div>
        </aside>
      </div>
    </AbsoluteFill>
  );
};
