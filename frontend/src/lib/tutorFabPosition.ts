export interface FabPoint {
  x: number;
  y: number;
}

export interface FabSize {
  width: number;
  height: number;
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
