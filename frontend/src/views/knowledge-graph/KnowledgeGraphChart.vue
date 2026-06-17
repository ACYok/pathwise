<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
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
const NODE_R = 105;
const RING_R = NODE_R + 10;
const RING_CIRCUMFERENCE = 2 * Math.PI * RING_R;
const CHAPTER_W = 1000;
const CHAPTER_H = 260;
const CHAPTER_RX = 28;
const ACCENT_W = 14;

const masteryColorMap: Record<string, string> = {
  not_started: "#b0b8c4",
  weak: "#e74c3c",
  learning: "#f0ad4e",
  mastered: "#2d8c5e",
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
  prerequisite_of: { color: "#3498db", dash: "", arrow: "blue", width: 4.2 },
  contains: { color: "#999999", dash: "12 7", arrow: "", width: 3.2 },
  related_to: { color: "#b0b8c4", dash: "7 7", arrow: "", width: 2.8 },
  applies_to: { color: "#8b5cf6", dash: "", arrow: "purple", width: 4.2 },
};

/* ---- viewport / pan / zoom ---- */
const svgEl = ref<SVGSVGElement | null>(null);
const viewportW = ref(900);
const viewportH = ref(550);

const panX = ref(0);
const panY = ref(0);
const initialPanX = ref(0);
const initialPanY = ref(0);
const zoomPercent = ref(300);

let isPanning = false;
let dragStartX = 0;
let dragStartY = 0;
let panStartX = 0;
let panStartY = 0;
let lastEmitPercent = 300;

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
    minX = Math.min(minX, p.x - NODE_R - 100);
    maxX = Math.max(maxX, p.x + NODE_R + 100);
    minY = Math.min(minY, p.y - NODE_R - 16);
    maxY = Math.max(maxY, p.y + NODE_R + 130);
  }
  if (!isFinite(minX)) return { minX: 0, maxX: 900, minY: 0, maxY: 550, w: 900, h: 550 };
  const pad = 200;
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
        color: ch.color,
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

    const s = edgePoint(sp.x, sp.y, tp.x, tp.y, RING_R + 4);
    const e = edgePoint(tp.x, tp.y, sp.x, sp.y, RING_R + 12);

    let path: string;
    let midX: number;
    let midY: number;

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
    const labelW = labelText.length * 22 + 32;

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
      labelBgH: 44,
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
    const labelY1 = cy - 24;
    const labelY2 = cy + 52;
    return {
      key: ch.chapterName,
      cx,
      cy,
      rectX: cx - CHAPTER_W / 2,
      rectY: cy - CHAPTER_H / 2,
      accentX: cx - CHAPTER_W / 2,
      accentY: cy - CHAPTER_H / 2 + 20,
      accentH: CHAPTER_H - 40,
      name: truncate(ch.chapterName, 20),
      sub: `${kpCount} 个知识点`,
      color: ch.color,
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
    let strokeColor: string;
    let ringColor: string;
    let ringTrack: string;
    let pctFill: string;
    let pctText: string;

    if (props.masteryMode) {
      const mc = masteryColorMap[node.mastery_status || "not_started"] || masteryColorMap.not_started;
      fill = "#ffffff";
      strokeColor = mc;
      ringColor = mc;
      ringTrack = "#e8e8e8";
      pctFill = mc;
      pctText = mc;
    } else {
      fill = "#ffffff";
      strokeColor = hasProgress ? "#2d8c5e" : "#b0b8c4";
      ringColor = hasProgress ? "#2d8c5e" : "#d0d5d0";
      ringTrack = "#e8e8e8";
      pctFill = hasProgress ? "#247a4f" : "#999999";
      pctText = hasProgress ? "#2d8c5e" : "#999999";
    }

    const ringDash = RING_CIRCUMFERENCE * (pct / 100);
    const ringGap = RING_CIRCUMFERENCE - ringDash;

    return {
      key: node.id,
      cx: pos.x,
      cy: pos.y,
      name: node.name,
      truncName: truncate(node.name, 20),
      pct,
      fill,
      strokeColor,
      strokeWidth: isSelected ? 6 : 3,
      ringColor,
      ringTrack,
      ringDash,
      ringGap,
      pctFill,
      pctText,
      chapter: node.chapter_name || "未分类",
      description: node.description || "",
      masteryStatus: node.mastery_status || "not_started",
    };
  }).filter(Boolean),
);

/* ---- legend items ---- */
const legendItems = computed(() => {
  if (props.masteryMode) {
    return [
      { label: "已掌握", color: "#2d8c5e" },
      { label: "学习中", color: "#f0ad4e" },
      { label: "薄弱", color: "#e74c3c" },
      { label: "未学习", color: "#b0b8c4" },
    ];
  }
  return [
    { label: "前置", color: "#3498db" },
    { label: "包含", color: "#999999" },
    { label: "相关", color: "#b0b8c4" },
    { label: "应用", color: "#8b5cf6" },
  ];
});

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
  const newPercent = Math.max(30, Math.min(800, zoomPercent.value + delta));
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

let initialPanSet = false;

function computeInitialPan() {
  if (initialPanSet) return;
  const ratio = zoomPercent.value / 100;
  const s = autoFitScale.value * ratio;
  const firstCh = props.chapters[0];
  if (firstCh) {
    initialPanSet = true;
    const screenX = baseTranslate.value.x * ratio + firstCh.anchorX * s;
    const screenY = baseTranslate.value.y * ratio + firstCh.anchorY * s;
    initialPanX.value = 60 - screenX;
    initialPanY.value = 50 - screenY;
    panX.value = initialPanX.value;
    panY.value = initialPanY.value;
  }
}

onMounted(() => {
  updateViewportSize();
  if (svgEl.value?.parentElement) {
    resizeObserver = new ResizeObserver(updateViewportSize);
    resizeObserver.observe(svgEl.value.parentElement);
  }
  if (props.chapters.length) {
    nextTick(computeInitialPan);
  }
});

watch(() => props.chapters.length, (len) => {
  if (len > 0) nextTick(computeInitialPan);
});

onBeforeUnmount(() => {
  resizeObserver?.disconnect();
  document.removeEventListener("mouseup", onMouseUp);
  document.removeEventListener("mousemove", onMouseMove);
});

defineExpose({
  zoomPercent,
  resetView() {
    panX.value = initialPanX.value;
    panY.value = initialPanY.value;
    zoomPercent.value = 300;
    emit("zoom-change", 300);
    lastEmitPercent = 300;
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
        <!-- Dot grid pattern -->
        <pattern id="dot-grid" x="0" y="0" width="28" height="28" patternUnits="userSpaceOnUse">
          <circle cx="14" cy="14" r="0.9" fill="#c8cdd0" opacity="0.45" />
        </pattern>

        <!-- Arrow markers -->
        <marker id="arrow-blue" viewBox="0 0 10 7" refX="10" refY="3.5" markerWidth="28" markerHeight="20" orient="auto">
          <polygon points="0 0.5, 10 3.5, 0 6.5" fill="#3498db" opacity="0.85" />
        </marker>
        <marker id="arrow-purple" viewBox="0 0 10 7" refX="10" refY="3.5" markerWidth="28" markerHeight="20" orient="auto">
          <polygon points="0 0.5, 10 3.5, 0 6.5" fill="#8b5cf6" opacity="0.85" />
        </marker>

        <!-- Card shadow -->
        <filter id="card-shadow" x="-20%" y="-20%" width="140%" height="150%">
          <feDropShadow dx="0" dy="3" stdDeviation="6" flood-color="#1a1a1a" flood-opacity="0.06" />
        </filter>

        <!-- Node shadow -->
        <filter id="node-shadow" x="-60%" y="-60%" width="220%" height="220%">
          <feDropShadow dx="0" dy="1.5" stdDeviation="3" flood-color="#1a1a1a" flood-opacity="0.08" />
        </filter>

        <!-- Selected node glow -->
        <filter id="node-glow" x="-80%" y="-80%" width="260%" height="260%">
          <feDropShadow dx="0" dy="0" stdDeviation="5" flood-color="#2d8c5e" flood-opacity="0.25" />
        </filter>
      </defs>

      <!-- Canvas background with dot grid -->
      <rect x="0" y="0" :width="viewportW" :height="viewportH" fill="#fafbfc" />
      <rect x="0" y="0" :width="viewportW" :height="viewportH" fill="url(#dot-grid)" />

      <g :transform="transformStyle">
        <!-- Layer 1: Chapter-to-node grouping lines -->
        <line
          v-for="line in groupingLines"
          :key="'g-' + line.key"
          :x1="line.x1" :y1="line.y1"
          :x2="line.x2" :y2="line.y2"
          :stroke="line.color"
          stroke-width="1.2"
          stroke-dasharray="4 6"
          opacity="0.12"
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
          opacity="0.5"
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
            rx="5"
            fill="rgba(255,255,255,0.92)"
            :stroke="edge.labelColor"
            stroke-width="0.5"
            stroke-opacity="0.2"
          />
          <text
            :x="edge.labelX"
            :y="edge.labelY"
            text-anchor="middle"
            dominant-baseline="central"
            :fill="edge.labelColor"
            font-size="20"
            font-weight="500"
          >{{ edge.labelText }}</text>
        </g>

        <!-- Layer 4: Chapter header cards -->
        <g
          v-for="ch in chapterHeaders"
          :key="'ch-' + ch.key"
          class="chapter-card"
        >
          <!-- Card body -->
          <rect
            :x="ch.rectX" :y="ch.rectY"
            :width="CHAPTER_W" :height="CHAPTER_H"
            :rx="CHAPTER_RX"
            fill="#ffffff"
            stroke="#e8e8e8"
            stroke-width="1"
            filter="url(#card-shadow)"
          />
          <!-- Left accent bar -->
          <rect
            :x="ch.accentX"
            :y="ch.accentY"
            :width="ACCENT_W"
            :height="ch.accentH"
            :rx="2.5"
            :fill="ch.color"
          />
          <!-- Chapter name -->
          <text
            :x="ch.cx + 6" :y="ch.labelY1"
            text-anchor="middle"
            dominant-baseline="central"
            fill="#1a1a1a"
            font-size="42"
            font-weight="600"
          >{{ ch.name }}</text>
          <!-- Node count -->
          <text
            :x="ch.cx + 6" :y="ch.labelY2"
            text-anchor="middle"
            dominant-baseline="central"
            fill="#999999"
            font-size="30"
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
          <!-- Progress ring track -->
          <circle
            :cx="node!.cx" :cy="node!.cy" :r="RING_R"
            fill="none"
            :stroke="node!.ringTrack"
            stroke-width="10"
            opacity="0.5"
          />
          <!-- Progress ring fill -->
          <circle
            :cx="node!.cx" :cy="node!.cy" :r="RING_R"
            fill="none"
            :stroke="node!.ringColor"
            stroke-width="12"
            stroke-linecap="round"
            :stroke-dasharray="`${node!.ringDash} ${node!.ringGap}`"
            :transform="`rotate(-90, ${node!.cx}, ${node!.cy})`"
            class="progress-ring"
          />
          <!-- Node circle -->
          <circle
            :cx="node!.cx" :cy="node!.cy" :r="NODE_R"
            :fill="node!.fill"
            :stroke="node!.strokeColor"
            :stroke-width="node!.strokeWidth"
            :filter="selectedNodeId === node!.key ? 'url(#node-glow)' : 'url(#node-shadow)'"
          />
          <!-- Percentage inside circle -->
          <text
            :x="node!.cx" :y="node!.cy + 2"
            text-anchor="middle"
            dominant-baseline="central"
            :fill="node!.pctText"
            font-size="30"
            font-weight="700"
          >{{ node!.pct }}%</text>
          <!-- Node name below -->
          <text
            :x="node!.cx" :y="node!.cy + RING_R + 36"
            text-anchor="middle"
            fill="#1a1a1a"
            font-size="24"
            font-weight="500"
          >{{ node!.truncName }}</text>
        </g>
      </g>

      <!-- Floating legend -->
      <g class="svg-legend" :transform="`translate(${viewportW - 160}, 16)`">
        <rect x="0" y="0" width="144" :height="28 + legendItems.length * 24" rx="8"
          fill="rgba(255,255,255,0.88)" stroke="#e8e8e8" stroke-width="0.8" />
        <text x="12" y="18" fill="#666666" font-size="11" font-weight="600">
          {{ masteryMode ? '掌握度' : '关系类型' }}
        </text>
        <g v-for="(item, i) in legendItems" :key="item.label" :transform="`translate(12, ${30 + i * 24})`">
          <circle cx="5" cy="5" r="5" :fill="item.color" />
          <text x="16" y="9" fill="#1a1a1a" font-size="11">{{ item.label }}</text>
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
  border-radius: var(--radius-lg, 12px);
}

.kg-svg-canvas {
  display: block;
  width: 100%;
  height: 100%;
  cursor: grab;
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
  transition: opacity 0.18s ease, stroke-width 0.18s ease;
}

.edge-path:hover {
  opacity: 0.85 !important;
  stroke-width: 6.5;
}

.edge-label-group {
  pointer-events: none;
}

.chapter-card text {
  pointer-events: none;
}

.chapter-card rect {
  transition: filter 0.2s ease;
}

.kp-node {
  cursor: pointer;
}

.kp-node circle {
  transition: stroke-width 0.18s ease, filter 0.18s ease;
}

.kp-node:hover circle {
  stroke-width: 6;
}

.kp-node.is-selected circle {
  stroke: #2d8c5e !important;
  stroke-width: 6;
}

.kp-node .progress-ring {
  transition: stroke-dasharray 0.5s ease;
}

.kp-node text {
  pointer-events: none;
  user-select: none;
}

.svg-legend {
  pointer-events: none;
}

.svg-legend rect,
.svg-legend text {
  pointer-events: none;
}

.kg-svg-tooltip {
  position: absolute;
  z-index: 100;
  max-width: 300px;
  padding: 10px 14px;
  border-radius: 10px;
  background: rgba(26, 26, 26, 0.88);
  backdrop-filter: blur(12px) saturate(1.2);
  -webkit-backdrop-filter: blur(12px) saturate(1.2);
  border: 1px solid rgba(255, 255, 255, 0.08);
  color: #e0e0e0;
  font-size: 12px;
  line-height: 1.6;
  pointer-events: none;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.18);
  animation: tooltip-in 0.15s ease;
}

@keyframes tooltip-in {
  from { opacity: 0; transform: translateY(4px); }
  to { opacity: 1; transform: translateY(0); }
}

.kg-svg-tooltip .tip-title {
  font-weight: 600;
  color: #ffffff;
  margin-bottom: 3px;
  font-size: 13px;
}
</style>
