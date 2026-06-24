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

function getSceneAtFrame(spec: VideoSpec, frame: number, fps: number) {
  let cursor = 0;
  for (const scene of spec.scenes) {
    const frames = Math.max(1, Math.round((scene.duration_seconds || 8) * fps));
    if (frame < cursor + frames) {
      return { scene, localFrame: frame - cursor, sceneFrames: frames };
    }
    cursor += frames;
  }
  const fallback = spec.scenes[spec.scenes.length - 1];
  return { scene: fallback, localFrame: 0, sceneFrames: Math.round((fallback?.duration_seconds || 8) * fps) };
}

const palette = ["#188052", "#2563eb", "#e08a18", "#7c3aed", "#0f766e"];

export const ResourceVideo: React.FC<{ spec: VideoSpec }> = ({ spec }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { scene, localFrame, sceneFrames } = getSceneAtFrame(spec, frame, fps);
  const sceneIndex = Math.max(0, spec.scenes.indexOf(scene));
  const accent = palette[sceneIndex % palette.length];
  const enter = spring({ frame: localFrame, fps, config: { damping: 18, stiffness: 120 } });
  const progress = interpolate(localFrame, [0, sceneFrames], [0, 100], { extrapolateRight: "clamp" });
  const cardY = interpolate(enter, [0, 1], [32, 0]);
  const opacity = interpolate(localFrame, [0, 12, sceneFrames - 10, sceneFrames], [0, 1, 1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill style={{ background: "#f3f7f4", fontFamily: "Inter, Arial, sans-serif", color: "#14231a" }}>
      <div style={{ position: "absolute", inset: 0, background: "radial-gradient(circle at 85% 10%, rgba(24,128,82,.18), transparent 30%), radial-gradient(circle at 10% 95%, rgba(37,99,235,.13), transparent 28%)" }} />
      <div style={{ position: "absolute", top: 42, left: 56, right: 56, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div>
          <div style={{ fontSize: 22, fontWeight: 800, color: accent }}>ZhiXue ? Video Resource</div>
          <div style={{ marginTop: 6, fontSize: 16, color: "#66746b" }}>{spec.node_name}</div>
        </div>
        <div style={{ width: 260, height: 8, borderRadius: 999, background: "rgba(20,35,26,.1)", overflow: "hidden" }}>
          <div style={{ width: `${progress}%`, height: "100%", background: accent }} />
        </div>
      </div>

      <div style={{ position: "absolute", left: 72, right: 72, top: 126, bottom: 70, display: "grid", gridTemplateColumns: "1.05fr .95fr", gap: 34, opacity, transform: `translateY(${cardY}px)` }}>
        <div style={{ display: "flex", flexDirection: "column", justifyContent: "center" }}>
          <div style={{ fontSize: 24, color: accent, fontWeight: 800, marginBottom: 16 }}>0{sceneIndex + 1} / {spec.scenes.length}</div>
          <h1 style={{ margin: 0, fontSize: 58, lineHeight: 1.08, letterSpacing: 0 }}>{scene.heading}</h1>
          <p style={{ margin: "22px 0 0", fontSize: 24, lineHeight: 1.55, color: "#405047" }}>{scene.narration}</p>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginTop: 28 }}>
            {(scene.bullets || []).map((item) => (
              <span key={item} style={{ padding: "8px 14px", borderRadius: 999, background: "#fff", color: "#26352c", border: "1px solid #dbe8e0", fontSize: 18, fontWeight: 700 }}>{item}</span>
            ))}
          </div>
        </div>

        <div style={{ borderRadius: 28, background: "#fff", border: "1px solid #dfe9e3", boxShadow: "0 24px 70px rgba(28, 53, 38, .12)", padding: 34, display: "flex", flexDirection: "column", justifyContent: "space-between" }}>
          <div>
            <div style={{ width: 64, height: 64, borderRadius: 20, background: accent, color: "#fff", display: "grid", placeItems: "center", fontSize: 30, fontWeight: 900 }}>?</div>
            <h2 style={{ margin: "28px 0 14px", fontSize: 34, lineHeight: 1.18 }}>{spec.title}</h2>
            <p style={{ margin: 0, fontSize: 20, lineHeight: 1.6, color: "#66746b" }}>{spec.subtitle}</p>
          </div>
          <div style={{ minHeight: 150, borderRadius: 20, background: "linear-gradient(135deg, #f8fbf9, #eef6f1)", border: "1px solid #e1eee6", padding: 22 }}>
            <div style={{ color: accent, fontSize: 18, fontWeight: 900, marginBottom: 12 }}>Visual design</div>
            <div style={{ fontSize: 23, lineHeight: 1.5, color: "#26352c" }}>{scene.visual}</div>
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};
