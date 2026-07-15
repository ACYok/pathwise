export interface VideoScene {
  heading: string;
  narration: string;
  visual?: string;
  bullets?: string[];
  duration_seconds: number;
}

export type BoardStepKind =
  | "definition"
  | "formula"
  | "example"
  | "warning"
  | "check"
  | "step"
  | "summary";

export type VideoShotType =
  | "hook"
  | "concept"
  | "example"
  | "practice"
  | "summary"
  | "mistake";

const allowedShotTypes = new Set<VideoShotType>([
  "hook",
  "concept",
  "example",
  "practice",
  "summary",
  "mistake",
]);

const allowedBoardStepKinds = new Set<BoardStepKind>([
  "definition",
  "formula",
  "example",
  "warning",
  "check",
  "step",
  "summary",
]);

export interface BoardStep {
  label: string;
  content: string;
  note?: string;
  kind: BoardStepKind;
}

export interface VideoShot {
  type: VideoShotType;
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
  teaching_goal?: string;
  hook?: string;
  summary?: string;
  checkpoint_question?: string;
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

function firstRenderableText(...values: Array<string | undefined>): string {
  return values.find((value) => value?.trim())?.trim() || "白板要点";
}

function normalizeShotType(value: unknown): VideoShotType {
  return typeof value === "string" && allowedShotTypes.has(value as VideoShotType)
    ? (value as VideoShotType)
    : "concept";
}

function normalizeBoardStepKind(value: unknown, index: number): BoardStepKind {
  if (typeof value === "string" && allowedBoardStepKinds.has(value as BoardStepKind)) {
    return value as BoardStepKind;
  }

  return index === 0 ? "definition" : "example";
}

function normalizeDurationSeconds(value: unknown, fallback = 10): number {
  const fallbackDuration = Number.isFinite(fallback) && fallback > 0 ? fallback : 10;
  const duration = typeof value === "number" && Number.isFinite(value) && value > 0 ? value : fallbackDuration;

  return Math.min(22, Math.max(4, duration));
}

function normalizeFps(value: unknown): number {
  return typeof value === "number" && Number.isFinite(value) && value > 0 ? value : 30;
}

function fallbackBoardStep(source: {
  heading?: string;
  narration?: string;
  description?: string;
  node_name?: string;
  title?: string;
  kind?: BoardStepKind;
}): BoardStep {
  return {
    label: "核心",
    content: firstRenderableText(
      source.description,
      source.narration,
      source.heading,
      source.node_name,
      source.title,
    ),
    kind: source.kind ?? "definition",
  };
}

function normalizeBoardSteps(steps: BoardStep[] | undefined, source: Parameters<typeof fallbackBoardStep>[0]): BoardStep[] {
  const normalizedSteps = (steps ?? []).map((step, stepIndex) => ({
    ...step,
    label: firstRenderableText(step.label, `步骤 ${stepIndex + 1}`),
    content: firstRenderableText(step.content, step.label, source.heading, source.title),
    kind: normalizeBoardStepKind(step.kind, stepIndex),
  }));

  return normalizedSteps.length > 0 ? normalizedSteps : [fallbackBoardStep(source)];
}

function normalizeShot(shot: VideoShot, spec: VideoSpec): VideoShot {
  return {
    ...shot,
    type: normalizeShotType(shot.type),
    heading: firstRenderableText(shot.heading, spec.node_name, spec.title),
    narration: firstRenderableText(shot.narration, spec.description, spec.subtitle, spec.title),
    teacher_cue: firstRenderableText(shot.teacher_cue, "围绕白板内容逐步讲解。"),
    board_steps: normalizeBoardSteps(shot.board_steps, {
      heading: shot.heading,
      narration: shot.narration,
      description: spec.description,
      node_name: spec.node_name,
      title: spec.title,
    }),
    emphasis: shot.emphasis ?? [],
    duration_seconds: normalizeDurationSeconds(shot.duration_seconds),
  };
}

export function normalizeVideoShots(spec: VideoSpec): VideoShot[] {
  if (spec.shots?.length) {
    return spec.shots.map((shot) => normalizeShot(shot, spec));
  }

  if (spec.scenes?.length) {
    return spec.scenes.map((scene, sceneIndex) => {
      const bullets = scene.bullets ?? [];

      return {
        type: sceneIndex === 0 ? "concept" : "example",
        heading: scene.heading,
        narration: scene.narration,
        teacher_cue: `围绕${scene.visual || "白板内容"}逐步讲解。`,
        board_steps: normalizeBoardSteps(
          bullets.map((bullet, bulletIndex) => ({
            label: bulletIndex === 0 ? "概念" : "例子",
            content: bullet,
            kind: bulletIndex === 0 ? "definition" : "example",
          })),
          {
            heading: scene.heading,
            narration: scene.narration,
            description: spec.description,
            node_name: spec.node_name,
            title: spec.title,
          },
        ),
        emphasis: bullets.slice(0, 2),
        duration_seconds: normalizeDurationSeconds(scene.duration_seconds),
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
      duration_seconds: normalizeDurationSeconds(spec.duration_seconds),
    },
  ];
}

export function getShotAtFrame(shots: VideoShot[], frame: number, fps: number): ShotFrameSelection {
  if (shots.length === 0) {
    throw new Error("Cannot select a shot from an empty storyboard.");
  }

  const safeFrame = Math.max(0, frame);
  const safeFps = normalizeFps(fps);
  let elapsedFrames = 0;

  for (let sceneIndex = 0; sceneIndex < shots.length; sceneIndex += 1) {
    const shot = shots[sceneIndex];
    const shotFrames = Math.max(1, Math.round(normalizeDurationSeconds(shot.duration_seconds) * safeFps));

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
    localFrame: Math.max(0, Math.round(normalizeDurationSeconds(lastShot.duration_seconds) * safeFps) - 1),
  };
}

export function getActiveBoardStepIndex(shot: VideoShot, localFrame: number, fps: number): number {
  if (shot.board_steps.length <= 1) {
    return 0;
  }

  const safeFrame = Math.max(0, localFrame);
  const safeFps = normalizeFps(fps);
  const shotFrames = Math.max(1, Math.round(normalizeDurationSeconds(shot.duration_seconds) * safeFps));
  const stepFrames = Math.max(1, Math.ceil(shotFrames / shot.board_steps.length));

  return Math.min(shot.board_steps.length - 1, Math.floor(safeFrame / stepFrames));
}
