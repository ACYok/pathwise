export interface ResourceRegenerationInput {
  hasLegacyVideo: boolean;
  missingResourceTypes: string[];
  backendStatus?: string | null;
  staleResourceTypes?: string[];
}

export function shouldRegenerateResources(input: ResourceRegenerationInput): boolean {
  if (input.hasLegacyVideo) return true;
  if (input.missingResourceTypes.length > 0) return true;
  return input.backendStatus === "stale" && Boolean(input.staleResourceTypes?.length);
}

export function shouldCancelResourcePoll(status: string | null | undefined): boolean {
  return status === "not_started";
}

export function hasPollingExhausted(attempts: number, limit: number): boolean {
  return attempts >= limit;
}
