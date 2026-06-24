export interface ResourceGenerationStatusLike {
  status?: string;
  tasks?: Record<string, string>;
  task_errors?: Record<string, string | null | undefined>;
  stale_tasks?: string[];
}

export interface VideoGenerationFeedback {
  kind: "idle" | "generating" | "stale" | "error";
  title: string;
  description: string;
  canRetry: boolean;
}

const DEFAULT_ERROR = "视频生成任务失败，可能是渲染服务或素材准备异常。";

export function getVideoGenerationFeedback(
  status?: ResourceGenerationStatusLike | null,
): VideoGenerationFeedback {
  const videoTaskStatus = status?.tasks?.video;
  const videoError = status?.task_errors?.video?.trim();
  const isVideoStale = status?.stale_tasks?.includes("video") || (
    status?.status === "stale" && videoTaskStatus !== "completed"
  );
  const isVideoError = videoTaskStatus === "error" || (
    status?.status === "error" && videoTaskStatus !== "completed"
  );

  if (isVideoError) {
    return {
      kind: "error",
      title: "视频生成失败",
      description: videoError ? `${DEFAULT_ERROR}错误信息：${videoError}` : DEFAULT_ERROR,
      canRetry: true,
    };
  }

  if (isVideoStale) {
    return {
      kind: "stale",
      title: "视频生成超时",
      description: "视频任务长时间没有更新，可能已经中断。你可以重新生成视频资源。",
      canRetry: true,
    };
  }

  if (videoTaskStatus === "pending" || videoTaskStatus === "running" || status?.status === "generating") {
    return {
      kind: "generating",
      title: "视频正在生成中",
      description: "系统正在使用 Remotion 生成可播放教学视频。",
      canRetry: false,
    };
  }

  return {
    kind: "idle",
    title: "",
    description: "",
    canRetry: false,
  };
}
