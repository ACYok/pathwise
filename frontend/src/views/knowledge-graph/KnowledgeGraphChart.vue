<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import type { ChapterGroup, GraphPoint } from "@/lib/graphLayout";
import type { GraphEdge, GraphNode } from "@/api/knowledgeGraph";

const props = defineProps<{
  chapters: ChapterGroup[];
  nodes: GraphNode[];
  edges: GraphEdge[];
  positions: Record<string, GraphPoint>;
  masteryMode: boolean;
  selectedNodeId: string | null;
}>();

const emit = defineEmits<{
  (e: "node-click", nodeId: string): void;
  (e: "zoom-change", percent: number): void;
}>();

/* ---- constants ---- */
const NODE_R = 22;
const CHAPTER_W = 180;
const CHAPTER_H = 52;
const CHAPTER_RX = 10;

const masteryColorMap: Record<string, string> = {
  not_started: "#9ca3af",
  weak: "#ef4444",
  learning: "#f59e0b",
  mastered: "#22c55e",
};

const masteryLabelMap: Record<string, string> = {
  not_started: "未学习",
  weak: "薄弱",
  learning: "学习中",
  mastered: "已掌握",
};

const relationLabelMap: Record<string, string> = {
  prerequisite_of: "前置",
  contains: "包含",
  related_to: "相关",
  applies_to: "应用",
};

const edgeStyleMap: Record<
  string,
  { color: string; dash: string; arrow: string; width: number }
> = {
  prerequisite_of: { color: "#3b82f6", dash: "", arrow: "blue", width: 1.6 },
  contains: { color: "#94a3b8", dash: "6 3", arrow: "", width: 1.2 },
  related_to: { color: "#b0b8c4", dash: "2 3", arrow: "", width: 1.0 },
  applies_to: { color: "#8b5cf6", dash: "", arrow: "purple", width: 1.6 },
};

/* ---- viewport / pan / zoom ---- */
const svgEl = ref<SVGSVGElement | null>(null);
const viewportW = ref(900);
const viewportH = ref(550);

const panX = ref(0);
const panY = ref(0);
const zoomPercent = ref(100);

let isPanning = false;
let dragStartX = 0;
let dragStartY = 0;
let panStartX = 0;
let panStartY = 0;
let lastEmitPercent = 100;

/* ---- tooltip ---- */
const tooltip = ref({
  show: false,
  x: 0,
  y: 0,
  lines: [] as string[],
});

/* ---- helpers ---- */
function truncate(text: string, maxChars: number): string {
  if (text.length <= maxChars) return text;
  return text.slice(0, maxChars - 1) + "\u2026";
}

function edgePoint(
  cx: number,
  cy: number,
  tx: number,
  ty: number,
  r: number,
): { x: number; y: number } {
  const dx = tx - cx;
  const dy = ty - cy;
  const d = Math.sqrt(dx * dx + dy * dy) || 1;
  return { x: cx + (dx / d) * r, y: cy + (dy / d) * r };
}

/* ---- auto-fit bounds ---- */
const graphBounds = computed(() => {
  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  for (const ch of props.chapters) {
    minX = Math.min(minX, ch.anchorX - CHAPTER_W / 2);
    maxX = Math.max(maxX, ch.anchorX + CHAPTER_W / 2);
    minY = Math.min(minY, ch.anchorY - CHAPTER_H / 2);
    maxY = Math.max(maxY, ch.anchorY + CHAPTER_H / 2);
  }
  for (const p of Object.values(props.positions)) {
    minX = Math.min(minX, p.x - NODE_R - 30);
    maxX = Math.max(maxX, p.x + NODE_R + 30);
    minY = Math.min(minY, p.y - NODE_R - 10);
    maxY = Math.max(maxY, p.y + NODE_R + 55);
  }
  if (!isFinite(minX)) return { minX: 0, maxX: 900, minY: 0, maxY: 550, w: 900, h: 550 };
  const pad = 80;
  const bMinX = minX - pad;
  const bMaxX = maxX + pad;
  const bMinY = minY - pad;
  const bMaxY = maxY + pad;
  return { minX: bMinX, maxX: bMaxX, minY: bMinY, maxY: bMaxY, w: bMaxX - bMinX, h: bMaxY - bMinY };
});

const autoFitScale = computed(() => {
  const b = graphBounds.value;
  if (b.w <= 0 || b.h <= 0) return 1;
  return Math.min(viewportW.value / b.w, viewportH.value / b.h);
});

const currentScale = computed(() => autoFitScale.value * (zoomPercent.value / 100));

const graphCenter = computed(() => {
  const b = graphBounds.value;
  return { x: (b.minX + b.maxX) / 2, y: (b.minY + b.maxY) / 2 };
});

const baseTranslate = computed(() => ({
  x: viewportW.value / 2 - graphCenter.value.x * autoFitScale.value,
  y: viewportH.value / 2 - graphCenter.value.y * autoFitScale.value,
}));

const transformStyle = computed(() => {
  const s = currentScale.value;
  const ratio = zoomPercent.value / 100;
  const tx = baseTranslate.value.x * ratio + panX.value;
  const ty = baseTranslate.value.y * ratio + panY.value;
  return `translate(${tx}, ${ty}) scale(${s})`;
});

/* ---- render data ---- */
const groupingLines = computed(() =>
  props.chapters.flatMap((ch) =>
    ch.nodeIds
      .filter((id) => props.positions[id])
      .map((id) => ({
        key: `${ch.chapterName}-${id}`,
        x1: ch.anchorX,
        y1: ch.anchorY + CHAPTER_H / 2,
        x2: props.positions[id].x,
        y2: props.positions[id].y,
      })),
  ),
);

const renderedEdges = computed(() => {
  const pos = props.positions;
  const result: Array<{
    key: string;
    path: string;
    color: string;
    dash: string;
    width: number;
    markerEnd: string;
    labelX: number;
    labelY: number;
    labelText: string;
    labelColor: string;
    labelBgW: number;
    labelBgH: number;
    relation: string;
    sourceName: string;
    targetName: string;
  }> = [];

  const nodeMap = new Map(props.nodes.map((n) => [n.id, n]));

  for (const edge of props.edges) {
    const sp = pos[edge.source];
    const tp = pos[edge.target];
    if (!sp || !tp) continue;

    const dx = tp.x - sp.x;
    const dy = tp.y - sp.y;
    const dist = Math.sqrt(dx * dx + dy * dy);
    if (dist < 1) continue;

    const style = edgeStyleMap[edge.relation] || edgeStyleMap.related_to;

    const s = edgePoint(sp.x, sp.y, tp.x, tp.y, NODE_R + 2);
    const e = edgePoint(tp.x, tp.y, sp.x, sp.y, NODE_R + 10);

    let path: string;
    let midX: number;
    let midY: number;

    // Use quadratic Bezier for prerequisite_of and applies_to
    if (edge.relation === "prerequisite_of" || edge.relation === "applies_to") {
      const px = -(tp.y - sp.y) / dist;
      const py = (tp.x - sp.x) / dist;
      const curveOffset = Math.min(dist * 0.12, 35);
      const cpx = (sp.x + tp.x) / 2 + px * curveOffset;
      const cpy = (sp.y + tp.y) / 2 + py * curveOffset;
      path = `M ${s.x} ${s.y} Q ${cpx} ${cpy} ${e.x} ${e.y}`;
      midX = (s.x + 2 * cpx + e.x) / 4;
      midY = (s.y + 2 * cpy + e.y) / 4;
    } else {
      path = `M ${s.x} ${s.y} L ${e.x} ${e.y}`;
      midX = (s.x + e.x) / 2;
      midY = (s.y + e.y) / 2;
    }

    const markerEnd = style.arrow ? `url(#arrow-${style.arrow})` : "";
    const labelText = relationLabelMap[edge.relation] || edge.relation;
    const labelW = labelText.length * 10 + 12;

    const sn = nodeMap.get(edge.source);
    const tn = nodeMap.get(edge.target);

    result.push({
      key: `${edge.source}-${edge.target}-${edge.relation}`,
      path,
      color: style.color,
      dash: style.dash,
      width: style.width,
      markerEnd,
      labelX: midX,
      labelY: midY,
      labelText,
      labelColor: style.color,
      labelBgW: labelW,
      labelBgH: 18,
      relation: edge.relation,
      sourceName: sn?.name || edge.source,
      targetName: tn?.name || edge.target,
    });
  }
  return result;
});

const chapterHeaders = computed(() =>
  props.chapters.map((ch) => {
    const kpCount = ch.nodeIds.length;
    const cx = ch.anchorX;
    const cy = ch.anchorY;
    const labelY1 = cy - 4;
    const labelY2 = cy + 14;
    return {
      key: ch.chapterName,
      cx,
      cy,
      rectX: cx - CHAPTER_W / 2,
      rectY: cy - CHAPTER_H / 2,
      name: truncate(ch.chapterName, 12),
      sub: `${kpCount} 个知识点`,
      labelY1,
      labelY2,
    };
  }),
);

const kpNodes = computed(() =>
  props.nodes.map((node) => {
    const pos = props.positions[node.id];
    if (!pos) return null;

    const score = node.mastery_score || 0;
    const pct = Math.round(score * 100);
    const hasProgress = pct > 0;
    const isSelected = props.selectedNodeId === node.id;

    let fill: string;
    let stroke: string;
    let pctColor: string;
    let shadow: string;

    if (props.masteryMode) {
      const mc = masteryColorMap[node.mastery_status || "not_started"] || masteryColorMap.not_started;
      fill = mc;
      stroke = mc;
      pctColor = mc;
      shadow = "rgba(0,0,0,0.08)";
    } else {
      fill = hasProgress ? "#4ade80" : "#cbd5e1";
      stroke = hasProgress ? "#22c55e" : "#94a3b8";
      pctColor = hasProgress ? "#16a34a" : "#94a3b8";
      shadow = hasProgress ? "rgba(34,197,94,0.15)" : "rgba(0,0,0,0.04)";
    }

    return {
      key: node.id,
      cx: pos.x,
      cy: pos.y,
      name: node.name,
      truncName: truncate(node.name, 10),
      pct,
      fill,
      stroke,
      strokeWidth: isSelected ? 3 : 2,
      pctColor,
      shadow,
      chapter: node.chapter_name || "未分类",
      description: node.description || "",
      masteryStatus: node.mastery_status || "not_started",
    };
  }).filter(Boolean),
);

/* ---- SVG event handlers ---- */
function onMouseDown(e: MouseEvent) {
  const target = e.target as Element;
  if (target.closest?.(".kp-node")) return;
  isPanning = true;
  dragStartX = e.clientX;
  dragStartY = e.clientY;
  panStartX = panX.value;
  panStartY = panY.value;
}

function onMouseMove(e: MouseEvent) {
  if (!isPanning) return;
  panX.value = panStartX + (e.clientX - dragStartX);
  panY.value = panStartY + (e.clientY - dragStartY);
}

function onMouseUp() {
  isPanning = false;
}

function onWheel(e: WheelEvent) {
  e.preventDefault();
  const delta = e.deltaY > 0 ? -8 : 8;
  const newPercent = Math.max(30, Math.min(300, zoomPercent.value + delta));
  if (newPercent !== zoomPercent.value) {
    zoomPercent.value = newPercent;
    if (Math.abs(newPercent - lastEmitPercent) >= 8) {
      emit("zoom-change", newPercent);
      lastEmitPercent = newPercent;
    }
  }
}

function handleNodeClick(nodeId: string) {
  emit("node-click", nodeId);
}

function showNodeTooltip(node: NonNullable<(typeof kpNodes.value)[number]>, e: MouseEvent) {
  const svgRect = svgEl.value?.getBoundingClientRect();
  if (!svgRect) return;
  const lines = [node.name, `章节: ${node.chapter}`];
  if (props.masteryMode) {
    lines.push(`掌握度: ${masteryLabelMap[node.masteryStatus] || node.masteryStatus} ${node.pct}%`);
  } else {
    lines.push(`进度: ${node.pct}%`);
  }
  if (node.description) lines.push(node.description);
  tooltip.value = { show: true, x: e.clientX - svgRect.left + 16, y: e.clientY - svgRect.top - 12, lines };
}

function showEdgeTooltip(edge: (typeof renderedEdges.value)[number], e: MouseEvent) {
  const svgRect = svgEl.value?.getBoundingClientRect();
  if (!svgRect) return;
  const rel = relationLabelMap[edge.relation] || edge.relation;
  tooltip.value = {
    show: true,
    x: e.clientX - svgRect.left + 16,
    y: e.clientY - svgRect.top - 12,
    lines: [`${edge.sourceName} → ${edge.targetName}`, rel],
  };
}

function hideTooltip() {
  tooltip.value.show = false;
}

function updateViewportSize() {
  if (!svgEl.value) return;
  const parent = svgEl.value.parentElement;
  if (parent) {
    viewportW.value = parent.clientWidth || 900;
    viewportH.value = parent.clientHeight || 550;
  }
}

let resizeObserver: ResizeObserver | null = null;

onMounted(() => {
  updateViewportSize();
  if (svgEl.value?.parentElement) {
    resizeObserver = new ResizeObserver(updateViewportSize);
    resizeObserver.observe(svgEl.value.parentElement);
  }
});

onBeforeUnmount(() => {
  resizeObserver?.disconnect();
  document.removeEventListener("mouseup", onMouseUp);
  document.removeEventListener("mousemove", onMouseMove);
});

defineExpose({
  zoomPercent,
  resetView() {
    panX.value = 0;
    panY.value = 0;
    zoomPercent.value = 100;
    emit("zoom-change", 100);
    lastEmitPercent = 100;
  },
});
</script>

<template>
  <div class="kg-svg-wrapper">
    <svg
      ref="svgEl"
      class="kg-svg-canvas"
      :viewBox="`0 0 ${viewportW} ${viewportH}`"
      :class="{ 'is-panning': isPanning }"
      @mousedown="onMouseDown"
      @mousemove="onMouseMove"
      @mouseup="onMouseUp"
      @mouseleave="onMouseUp"
      @wheel.prevent="onWheel"
    >
      <defs>
        <marker id="arrow-blue" viewBox="0 0 10 7" refX="10" refY="3.5" markerWidth="10" markerHeight="7" orient="auto">
          <polygon points="0 0, 10 3.5, 0 7" fill="#3b82f6" opacity="0.7" />
        </marker>
        <marker id="arrow-purple" viewBox="0 0 10 7" refX="10" refY="3.5" markerWidth="10" markerHeight="7" orient="auto">
          <polygon points="0 0, 10 3.5, 0 7" fill="#8b5cf6" opacity="0.7" />
        </marker>
        <marker id="arrow-gray" viewBox="0 0 10 7" refX="10" refY="3.5" markerWidth="10" markerHeight="7" orient="auto">
          <polygon points="0 0, 10 3.5, 0 7" fill="#94a3b8" opacity="0.7" />
        </marker>
        <filter id="card-shadow" x="-20%" y="-20%" width="140%" height="140%">
          <feDropShadow dx="0" dy="2" stdDeviation="4" flood-color="#475569" flood-opacity="0.08" />
        </filter>
        <filter id="node-shadow" x="-50%" y="-50%" width="200%" height="200%">
          <feDropShadow dx="0" dy="1" stdDeviation="2.5" flood-color="#334155" flood-opacity="0.10" />
        </filter>
      </defs>

      <g :transform="transformStyle">
        <!-- Layer 1: Chapter-to-node grouping lines -->
        <line
          v-for="line in groupingLines"
          :key="'g-' + line.key"
          :x1="line.x1" :y1="line.y1"
          :x2="line.x2" :y2="line.y2"
          stroke="#cbd5e1" stroke-width="0.8" opacity="0.15"
          class="grouping-line"
        />

        <!-- Layer 2: Relationship edges -->
        <path
          v-for="edge in renderedEdges"
          :key="'e-' + edge.key"
          :d="edge.path"
          :stroke="edge.color"
          :stroke-width="edge.width"
          :stroke-dasharray="edge.dash || undefined"
          :marker-end="edge.markerEnd || undefined"
          fill="none"
          opacity="0.55"
          class="edge-path"
          @mouseenter="showEdgeTooltip(edge, $event)"
          @mouseleave="hideTooltip"
        />

        <!-- Layer 3: Edge labels -->
        <g
          v-for="edge in renderedEdges"
          :key="'el-' + edge.key"
          class="edge-label-group"
        >
          <rect
            :x="edge.labelX - edge.labelBgW / 2"
            :y="edge.labelY - edge.labelBgH / 2"
            :width="edge.labelBgW"
            :height="edge.labelBgH"
            rx="4"
            fill="rgba(255,255,255,0.94)"
            :stroke="edge.labelColor"
            stroke-width="0.6"
            stroke-opacity="0.25"
          />
          <text
            :x="edge.labelX"
            :y="edge.labelY"
            text-anchor="middle"
            dominant-baseline="central"
            :fill="edge.labelColor"
            font-size="9"
            font-weight="500"
          >{{ edge.labelText }}</text>
        </g>

        <!-- Layer 4: Chapter header cards -->
        <g
          v-for="ch in chapterHeaders"
          :key="'ch-' + ch.key"
          class="chapter-card"
        >
          <rect
            :x="ch.rectX" :y="ch.rectY"
            :width="CHAPTER_W" :height="CHAPTER_H"
            :rx="CHAPTER_RX"
            fill="#eef2f8"
            stroke="#c8d3e5"
            stroke-width="1.5"
            filter="url(#card-shadow)"
          />
          <text
            :x="ch.cx" :y="ch.labelY1"
            text-anchor="middle"
            dominant-baseline="central"
            fill="#1e293b"
            font-size="13"
            font-weight="700"
          >{{ ch.name }}</text>
          <text
            :x="ch.cx" :y="ch.labelY2"
            text-anchor="middle"
            dominant-baseline="central"
            fill="#64748b"
            font-size="10"
          >{{ ch.sub }}</text>
        </g>

        <!-- Layer 5: Knowledge point nodes -->
        <g
          v-for="node in kpNodes"
          :key="'n-' + node!.key"
          class="kp-node"
          :class="{ 'is-selected': selectedNodeId === node!.key }"
          @click.stop="handleNodeClick(node!.key)"
          @mouseenter="showNodeTooltip(node!, $event)"
          @mouseleave="hideTooltip"
        >
          <circle
            :cx="node!.cx" :cy="node!.cy" :r="NODE_R"
            :fill="node!.fill"
            :stroke="node!.stroke"
            :stroke-width="node!.strokeWidth"
            filter="url(#node-shadow)"
          />
          <text
            :x="node!.cx" :y="node!.cy + NODE_R + 16"
            text-anchor="middle"
            fill="#374151"
            font-size="10"
          >{{ node!.truncName }}</text>
          <text
            :x="node!.cx" :y="node!.cy + NODE_R + 32"
            text-anchor="middle"
            :fill="node!.pctColor"
            font-size="10"
            font-weight="700"
          >{{ node!.pct }}%</text>
        </g>
      </g>
    </svg>

    <!-- Tooltip overlay -->
    <div
      v-if="tooltip.show"
      class="kg-svg-tooltip"
      :style="{ left: tooltip.x + 'px', top: tooltip.y + 'px' }"
    >
      <div v-for="(line, i) in tooltip.lines" :key="i" :class="{ 'tip-title': i === 0 }">
        {{ line }}
      </div>
    </div>
  </div>
</template>

<style scoped>
.kg-svg-wrapper {
  position: relative;
  width: 100%;
  height: 100%;
  overflow: hidden;
}

.kg-svg-canvas {
  display: block;
  width: 100%;
  height: 100%;
  cursor: grab;
  background: #f8fafc;
  user-select: none;
}

.kg-svg-canvas.is-panning {
  cursor: grabbing;
}

.grouping-line {
  pointer-events: none;
}

.edge-path {
  cursor: pointer;
  transition: opacity 0.15s ease;
}

.edge-path:hover {
  opacity: 0.9 !important;
  stroke-width: 2.5;
}

.edge-label-group {
  pointer-events: none;
}

.chapter-card text {
  pointer-events: none;
}

.kp-node {
  cursor: pointer;
}

.kp-node circle {
  transition: stroke-width 0.15s ease, filter 0.15s ease;
}

.kp-node:hover circle {
  stroke-width: 3.5;
  filter: url(#node-shadow) brightness(1.06);
}

.kp-node.is-selected circle {
  stroke: #2563eb !important;
  stroke-width: 3.5;
}

.kp-node text {
  pointer-events: none;
  user-select: none;
}

.kg-svg-tooltip {
  position: absolute;
  z-index: 100;
  max-width: 280px;
  padding: 8px 12px;
  border-radius: 6px;
  background: rgba(15, 23, 42, 0.9);
  color: #e2e8f0;
  font-size: 12px;
  line-height: 1.55;
  pointer-events: none;
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.22);
}

.kg-svg-tooltip .tip-title {
  font-weight: 600;
  color: #fff;
  margin-bottom: 2px;
}
</style>
