import React from "react";
import { Composition, registerRoot } from "remotion";
import { ResourceVideo, type VideoSpec } from "./VideoResource";

const defaultSpec: VideoSpec = {
  title: "Teaching video",
  subtitle: "Personalized resource",
  node_name: "Knowledge point",
  description: "",
  fps: 30,
  width: 1280,
  height: 720,
  duration_seconds: 45,
  scenes: [
    {
      heading: "Core concept",
      narration: "This video explains the key idea of the current knowledge point.",
      visual: "Concept card",
      bullets: ["??", "??", "??"],
      duration_seconds: 8,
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
