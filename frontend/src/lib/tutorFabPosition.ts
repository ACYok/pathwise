export interface FabPoint {
  x: number;
  y: number;
}

export interface FabSize {
  width: number;
  height: number;
}

export type PanelPlacement = "left" | "right";

export interface AnchoredPanelPosition extends FabPoint {
  placement: PanelPlacement;
}

export function clampFabPosition(
  position: FabPoint,
  viewport: FabSize,
  element: FabSize,
  margin: number,
): FabPoint {
  const maxX = Math.max(margin, viewport.width - element.width - margin);
  const maxY = Math.max(margin, viewport.height - element.height - margin);

  return {
    x: Math.min(Math.max(position.x, margin), maxX),
    y: Math.min(Math.max(position.y, margin), maxY),
  };
}

export function getDefaultFabPosition(
  viewport: FabSize,
  element: FabSize,
  margin: number,
): FabPoint {
  return clampFabPosition(
    {
      x: viewport.width - element.width - margin,
      y: viewport.height - element.height - margin,
    },
    viewport,
    element,
    margin,
  );
}

export function getDragPosition(
  pointer: FabPoint,
  pointerOffset: FabPoint,
  viewport: FabSize,
  element: FabSize,
  margin: number,
): FabPoint {
  return clampFabPosition(
    {
      x: pointer.x - pointerOffset.x,
      y: pointer.y - pointerOffset.y,
    },
    viewport,
    element,
    margin,
  );
}

function clampPanelAxis(value: number, viewportLength: number, elementLength: number, margin: number) {
  const max = Math.max(margin, viewportLength - elementLength - margin);
  return Math.min(Math.max(value, margin), max);
}

export function getAnchoredPanelPosition(
  anchor: FabPoint,
  anchorSize: FabSize,
  viewport: FabSize,
  panel: FabSize,
  gap: number,
  margin: number,
): AnchoredPanelPosition {
  const leftX = anchor.x - panel.width - gap;
  const rightX = anchor.x + anchorSize.width + gap;
  const hasLeftRoom = leftX >= margin;
  const hasRightRoom = rightX + panel.width <= viewport.width - margin;
  const placement: PanelPlacement = hasLeftRoom || !hasRightRoom ? "left" : "right";
  const preferredX = placement === "left" ? leftX : rightX;
  const preferredY = anchor.y + anchorSize.height - panel.height;

  return {
    x: clampPanelAxis(preferredX, viewport.width, panel.width, margin),
    y: clampPanelAxis(preferredY, viewport.height, panel.height, margin),
    placement,
  };
}
