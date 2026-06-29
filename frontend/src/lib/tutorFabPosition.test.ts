import { describe, expect, it } from "vitest";
import {
  clampFabPosition,
  getAnchoredPanelPosition,
  getDefaultFabPosition,
  getDragPosition,
} from "./tutorFabPosition";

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

  it("opens a tutor panel beside a bottom-right entrance", () => {
    const position = getAnchoredPanelPosition(
      { x: 1080, y: 690 },
      { width: 72, height: 76 },
      viewport,
      { width: 620, height: 520 },
      16,
      16,
    );

    expect(position).toEqual({ x: 444, y: 246, placement: "left" });
  });

  it("opens the panel to the right when the entrance is near the left edge", () => {
    const position = getAnchoredPanelPosition(
      { x: 24, y: 360 },
      { width: 72, height: 76 },
      viewport,
      { width: 520, height: 480 },
      16,
      16,
    );

    expect(position).toEqual({ x: 112, y: 16, placement: "right" });
  });

  it("clamps the anchored panel on compact screens", () => {
    const position = getAnchoredPanelPosition(
      { x: 284, y: 540 },
      { width: 72, height: 76 },
      { width: 390, height: 720 },
      { width: 620, height: 560 },
      12,
      12,
    );

    expect(position).toEqual({ x: 12, y: 56, placement: "left" });
  });
});
