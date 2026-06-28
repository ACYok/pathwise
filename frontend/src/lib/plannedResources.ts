export interface PlannedResourceTab {
  key: string;
}

export interface PlannedResourceItem {
  resource_type: string;
}

function normalizedPlan(resourcePlan?: string[] | null): string[] {
  const selected: string[] = [];
  for (const item of resourcePlan || []) {
    const value = String(item || "").trim();
    if (value && !selected.includes(value)) selected.push(value);
  }
  return selected;
}

export function buildPlannedResourceTabs<T extends PlannedResourceTab>(tabs: T[], resourcePlan?: string[] | null): T[] {
  const plan = normalizedPlan(resourcePlan);
  if (!plan.length) return tabs;
  const tabByKey = new Map(tabs.map((tab) => [tab.key, tab]));
  const plannedTabs = plan.map((key) => tabByKey.get(key)).filter((tab): tab is T => Boolean(tab));
  return plannedTabs.length ? plannedTabs : tabs;
}

export function orderResourcesByPlan<T extends PlannedResourceItem>(items: T[], resourcePlan?: string[] | null): T[] {
  const plan = normalizedPlan(resourcePlan);
  if (!plan.length) return items;
  const order = new Map(plan.map((resourceType, index) => [resourceType, index]));
  return [...items].sort((left, right) => {
    const leftOrder = order.get(left.resource_type) ?? Number.MAX_SAFE_INTEGER;
    const rightOrder = order.get(right.resource_type) ?? Number.MAX_SAFE_INTEGER;
    return leftOrder - rightOrder;
  });
}

export function firstPlannedResourceType(tabs: PlannedResourceTab[], resourcePlan?: string[] | null): string {
  return buildPlannedResourceTabs(tabs, resourcePlan)[0]?.key || "doc";
}
