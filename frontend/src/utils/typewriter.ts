export const TYPE_INTERVAL_MS = 18;

export interface Typewriter {
  /** 队列中尚未显示的字符数 */
  readonly pending: number;
  /** 待显示的文本入队，立即开始按节奏出字 */
  push(text: string): void;
  /** 队列出完后执行回调；队列为空且空闲时立即执行 */
  finish(cb: () => void): void;
  /** 立即显示剩余字符并执行完成回调 */
  flush(): void;
  /** 丢弃剩余字符和完成回调 */
  cancel(): void;
}

/** 逐字打字机：把一次性到达的文本拆成固定节奏的逐字更新 */
export function createTypewriter(onText: (text: string) => void, intervalMs = TYPE_INTERVAL_MS): Typewriter {
  let queue = "";
  let timer: ReturnType<typeof setTimeout> | null = null;
  let onComplete: (() => void) | null = null;

  const tick = () => {
    timer = null;
    if (queue) {
      onText(queue.charAt(0));
      queue = queue.slice(1);
      timer = setTimeout(tick, intervalMs);
      return;
    }
    const cb = onComplete;
    onComplete = null;
    cb?.();
  };

  return {
    get pending() {
      return queue.length;
    },
    push(text: string) {
      queue += text;
      if (timer === null) tick();
    },
    finish(cb: () => void) {
      onComplete = cb;
      if (timer === null && !queue) tick();
    },
    flush() {
      if (timer !== null) clearTimeout(timer);
      timer = null;
      if (queue) {
        onText(queue);
        queue = "";
      }
      const cb = onComplete;
      onComplete = null;
      cb?.();
    },
    cancel() {
      if (timer !== null) clearTimeout(timer);
      timer = null;
      queue = "";
      onComplete = null;
    },
  };
}
