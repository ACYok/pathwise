export interface PathResponseLike {
  data?: {
    code?: number;
  };
}

export function isPathRequestFailure(response: PathResponseLike | null | undefined): boolean {
  return !response || response.data?.code !== 0;
}
