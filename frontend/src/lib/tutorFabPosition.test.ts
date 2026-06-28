import { describe, expect, it } from "vitest";
import { clampFabPosition, getDefaultFabPosition, getDragPosition } from "./tutorFabPosition";

describe("tutorFabPosition", () => {
  const viewport = { width: 1200, height: 800 };
  const fab = { width: 128, height: 48 };

  it("places the initial button near the bottom-right with a safe margin", () => {
    expect(getDefaultFabPosition(viewport, fab, 28)).toEqual({ x: 1044, y: 724 });
  });

  it("keeps a dragged button inside the visible viewport", () => {
    expect(clampFabPosition({ x: 1190, y: 790 }, viewport, fab, 16)).toEqual({ x: 1056, y: 736 });
    expect(clampFabPosition({ x: -40, y: -20 }, viewport, fab, 16)).toEqual({ x: 16, y: 16 });
  });

  it("uses the original pointer offset while dragging", () => {
    const position = getDragPosition(
      { x: 500, y: 300 },
      { x: 40, y: 20 },
      viewport,
      fab,
      16,
    );

    expect(position).toEqual({ x: 460, y: 280 });
  });
});
