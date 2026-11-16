export interface PlannedResourceTab {
  key: string;
}

export interface PlannedResourceItem {
  resource_type: string;
}

export interface ResourceFilterResult {
  recommended_resource_types?: string[];
  preferred_resource_types?: string[];
  weakened_resource_types?: string[];
  skipped_resource_types?: string[];
  displayed_resource_types?: string[];
  type_reasons?: Record<string, string>;
  rationale?: string;
}

export type ResourcePreferenceStatus = "recommended" | "weakened" | "skipped";

export interface ResourcePreferenceRow {
  type: string;
  label: string;
  status: ResourcePreferenceStatus;
  reason: string;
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

export function buildNodeResourceTabs<T extends PlannedResourceTab>(
  tabs: T[],
  resourcePlan?: string[] | null,
  reinforcementTab?: T | null,
): T[] {
  const plannedTabs = buildPlannedResourceTabs(tabs, resourcePlan);
  if (!reinforcementTab) return plannedTabs;
  return [
    reinforcementTab,
    ...plannedTabs.filter((tab) => tab.key !== reinforcementTab.key),
  ];
}

export function findMissingResourceTypes<T extends PlannedResourceTab>(
  tabs: T[],
  availableTypes: string[],
  ignoredTypes: string[] = [],
): string[] {
  const available = new Set(availableTypes);
  return tabs
    .map((tab) => tab.key)
    .filter((key) => !ignoredTypes.includes(key) && !available.has(key));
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

export function firstNodeResourceTab(
  tabs: PlannedResourceTab[],
  resourcePlan?: string[] | null,
  reinforcementTab?: PlannedResourceTab | null,
): string {
  return buildNodeResourceTabs(tabs, resourcePlan, reinforcementTab)[0]?.key || "doc";
}

function appendResourceRows(
  rows: ResourcePreferenceRow[],
  resourceTypes: string[] | undefined,
  status: ResourcePreferenceStatus,
  labels: Record<string, string>,
  reasons: Record<string, string>,
) {
  for (const type of normalizedPlan(resourceTypes)) {
    if (rows.some((row) => row.type === type)) continue;
    rows.push({
      type,
      label: labels[type] || type,
      status,
      reason: reasons[type] || "",
    });
  }
}

export function buildResourcePreferenceRows(
  resourcePlan?: string[] | null,
  resourceFilter?: ResourceFilterResult | null,
  labels: Record<string, string> = {},
): ResourcePreferenceRow[] {
  const recommended = normalizedPlan(resourceFilter?.recommended_resource_types?.length
    ? resourceFilter.recommended_resource_types
    : resourcePlan);
  const reasons = resourceFilter?.type_reasons || {};
  const rows: ResourcePreferenceRow[] = [];

  appendResourceRows(rows, recommended, "recommended", labels, reasons);
  appendResourceRows(rows, resourceFilter?.weakened_resource_types, "weakened", labels, reasons);
  appendResourceRows(rows, resourceFilter?.skipped_resource_types, "skipped", labels, reasons);

  return rows;
}
