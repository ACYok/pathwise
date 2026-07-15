export interface VideoScene {
  heading: string;
  narration: string;
  visual?: string;
  bullets?: string[];
  duration_seconds: number;
}

export interface BoardStep {
  label: string;
  content: string;
  note?: string;
  kind: "definition" | "formula" | "example" | "warning" | "check";
}

export interface VideoShot {
  type: "hook" | "concept" | "example" | "mistake" | "summary";
  heading: string;
  narration: string;
  teacher_cue: string;
  board_steps: BoardStep[];
  emphasis: string[];
  duration_seconds: number;
}

export interface VideoSpec {
  title: string;
  subtitle?: string;
  node_name?: string;
  description?: string;
  fps: number;
  width: number;
  height: number;
  duration_seconds: number;
  shots?: VideoShot[];
  scenes?: VideoScene[];
}

export interface ShotFrameSelection {
  shot: VideoShot;
  sceneIndex: number;
  localFrame: number;
}

export function normalizeVideoShots(spec: VideoSpec): VideoShot[] {
  if (spec.shots?.length) {
    return spec.shots;
  }

  if (spec.scenes?.length) {
    return spec.scenes.map((scene, sceneIndex) => {
      const bullets = scene.bullets ?? [];

      return {
        type: sceneIndex === 0 ? "concept" : "example",
        heading: scene.heading,
        narration: scene.narration,
        teacher_cue: `围绕${scene.visual || "白板内容"}逐步讲解。`,
        board_steps: bullets.map((bullet, bulletIndex) => ({
          label: bulletIndex === 0 ? "概念" : "例子",
          content: bullet,
          kind: bulletIndex === 0 ? "definition" : "example",
        })),
        emphasis: bullets.slice(0, 2),
        duration_seconds: scene.duration_seconds,
      };
    });
  }

  return [
    {
      type: "concept",
      heading: spec.node_name || spec.title,
      narration: spec.description || spec.subtitle || spec.title,
      teacher_cue: "围绕白板内容逐步讲解。",
      board_steps: [
        {
          label: "核心",
          content: spec.description || spec.node_name || spec.title,
          kind: "definition",
        },
      ],
      emphasis: [spec.node_name || spec.title].filter(Boolean),
      duration_seconds: spec.duration_seconds,
    },
  ];
}

export function getShotAtFrame(shots: VideoShot[], frame: number, fps: number): ShotFrameSelection {
  if (shots.length === 0) {
    throw new Error("Cannot select a shot from an empty storyboard.");
  }

  const safeFrame = Math.max(0, frame);
  const safeFps = Math.max(1, fps);
  let elapsedFrames = 0;

  for (let sceneIndex = 0; sceneIndex < shots.length; sceneIndex += 1) {
    const shot = shots[sceneIndex];
    const shotFrames = Math.max(1, Math.round(shot.duration_seconds * safeFps));

    if (safeFrame < elapsedFrames + shotFrames) {
      return {
        shot,
        sceneIndex,
        localFrame: safeFrame - elapsedFrames,
      };
    }

    elapsedFrames += shotFrames;
  }

  const lastIndex = shots.length - 1;
  const lastShot = shots[lastIndex];

  return {
    shot: lastShot,
    sceneIndex: lastIndex,
    localFrame: Math.max(0, Math.round(lastShot.duration_seconds * safeFps) - 1),
  };
}

export function getActiveBoardStepIndex(shot: VideoShot, localFrame: number, fps: number): number {
  if (shot.board_steps.length <= 1) {
    return 0;
  }

  const safeFrame = Math.max(0, localFrame);
  const safeFps = Math.max(1, fps);
  const shotFrames = Math.max(1, Math.round(shot.duration_seconds * safeFps));
  const stepFrames = Math.max(1, Math.ceil(shotFrames / shot.board_steps.length));

  return Math.min(shot.board_steps.length - 1, Math.floor(safeFrame / stepFrames));
}
