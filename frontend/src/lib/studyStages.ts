export function canEnterStudyStage(
  stages: string[],
  completedStages: Iterable<string>,
  target: string,
): boolean {
  const targetIndex = stages.indexOf(target);
  if (targetIndex < 0) return false;
  const completedCount = new Set(completedStages).size;
  return targetIndex <= completedCount;
}

export function nextStudyStage(stages: string[], current: string): string | null {
  const currentIndex = stages.indexOf(current);
  if (currentIndex < 0) return null;
  return stages[currentIndex + 1] ?? null;
}
