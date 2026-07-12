import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const viewSource = readFileSync(resolve(__dirname, "NodeStudyView.vue"), "utf8");

describe("NodeStudyView resource panel layout", () => {
  it("lets the concept content area own the only vertical scroll region", () => {
    expect(viewSource).toContain(".stage-panel { display: flex;");
    expect(viewSource).toContain(".concept-content { flex: 1 1 auto;");
    expect(viewSource).not.toContain(".concept-content { height: calc(100% - 122px);");
    expect(viewSource).toContain(".markdown-content { min-height: 100%;");
    expect(viewSource).not.toContain(".markdown-content { height: 100%; max-height: none; overflow: auto;");
  });
});
