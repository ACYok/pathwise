<script setup lang="ts">
import { ref, computed } from "vue";
import {
  EyeOutlined,
  ApartmentOutlined,
  PlayCircleOutlined,
  FileTextOutlined,
} from "@ant-design/icons-vue";
import type { ResourceItem } from "@/api/resource";
import { buildResourceQualityBadge } from "@/lib/resourceQuality";

const props = defineProps<{
  items: ResourceItem[];
  loading: boolean;
  total: number;
  page: number;
  pageSize: number;
  selectedId: number | null;
}>();

const emit = defineEmits<{
  view: [item: ResourceItem];
  "page-change": [page: number];
}>();

// ── 筛选 ──
const activeFilter = ref("all");

const TYPE_CONFIG: Record<string, { label: string; color: string }> = {
  doc:      { label: "文档",     color: "#4a6fa5" },
  mindmap:  { label: "思维导图", color: "#3d8c6e" },
  quiz:     { label: "题库",     color: "#7c5cbf" },
  code:     { label: "代码",     color: "#e07b39" },
  video:    { label: "视频",     color: "#2e9e9e" },
  openmaic_classroom: { label: "智径互动课堂", color: "#168653" },
};

const TYPE_ORDER = ["doc", "mindmap", "quiz", "code", "video", "openmaic_classroom"];

const filterTabs = computed(() => {
  const counts: Record<string, number> = {};
  let all = 0;
  for (const t of TYPE_ORDER) {
    counts[t] = props.items.filter(i => i.resource_type === t).length;
    all += counts[t];
  }
  return { all, counts };
});

const grouped = computed(() => {
  if (activeFilter.value === "all") {
    // 全部：不分类型，扁平展示
    return props.items.length
      ? [{ type: "all", label: "", color: "", items: props.items }]
      : [];
  }

  // 筛选单个类型：按类型分组（兼容扩展）
  const filtered = props.items.filter(i => i.resource_type === activeFilter.value);
  if (!filtered.length) return [];
  const cfg = TYPE_CONFIG[activeFilter.value] || TYPE_CONFIG.doc;
  return [{ type: activeFilter.value, label: cfg.label, color: cfg.color, items: filtered }];
});

// ── 分页 ──
const jumpPage = ref("");
function doJump() {
  const n = parseInt(jumpPage.value, 10);
  if (n >= 1) { emit("page-change", n); jumpPage.value = ""; }
}
const totalPages = computed(() => Math.max(1, Math.ceil(props.total / props.pageSize)));

// ── 映射 ──
const AGENT_NAME_MAP: Record<string, string> = {
  doc: "文档Agent", mindmap: "思维导图Agent",
  quiz: "题库Agent", code: "代码Agent", video: "视频Agent",
  openmaic_classroom: "OpenMAIC",
};
const DIFFICULTY_CONFIG: Record<string, { label: string; color: string }> = {
  easy: { label: "简单", color: "#3d8c6e" },
  medium: { label: "中等", color: "#e07b39" },
  hard: { label: "困难", color: "#c4625a" },
};

function getDiff(d: string) {
  return DIFFICULTY_CONFIG[d] || { label: d || "中等", color: "#9b8c78" };
}
function itemColor(item: ResourceItem): string {
  return (TYPE_CONFIG[item.resource_type] || TYPE_CONFIG.doc).color;
}
function itemLabel(item: ResourceItem): string {
  return (TYPE_CONFIG[item.resource_type] || TYPE_CONFIG.doc).label;
}
function qualityBadge(item: ResourceItem) {
  return buildResourceQualityBadge(item);
}
function hexToRgba(hex: string, a: number): string {
  const r = parseInt(hex.slice(1,3),16), g = parseInt(hex.slice(3,5),16), b = parseInt(hex.slice(5,7),16);
  return `rgba(${r},${g},${b},${a})`;
}

// ── 预览 ──
function getDocPreview(c: string): string { return (c||"").replace(/[#*`>\[\]!\-|]/g,"").slice(0,200); }
function getQuizPreview(c: string): string {
  try { const q=JSON.parse(c).questions?.[0]; if(q) return `[${q.type}] ${q.question}`; } catch {}
  return (c||"").slice(0,100);
}
function getCodePreview(c: string): string { return (c||"").split("\n").slice(0,5).join("\n"); }
</script>

<template>
  <div class="rcg-root">
    <div v-if="loading" class="rcg-loading"><a-spin size="large" /></div>

    <div v-else-if="!items.length" class="rcg-empty">
      <FileTextOutlined class="rcg-empty-icon" />
      <p>暂无学习资源</p>
      <span>请先生成学习路径并在节点学习中触发生成资源</span>
    </div>

    <template v-else>
      <!-- ═══ 筛选 tabs ═══ -->
      <div class="rcg-filters">
        <button
          class="rcg-filter-pill"
          :class="{ on: activeFilter === 'all' }"
          @click="activeFilter = 'all'"
        >全部 {{ filterTabs.all }}</button>
        <button
          v-for="t in TYPE_ORDER"
          :key="t"
          class="rcg-filter-pill"
          :class="{ on: activeFilter === t }"
          :style="activeFilter === t ? { '--fcolor': TYPE_CONFIG[t].color } : {}"
          @click="activeFilter = t"
        >
          {{ TYPE_CONFIG[t].label }} {{ filterTabs.counts[t] }}
        </button>
      </div>

      <!-- ═══ 分组列表 ═══ -->
      <div v-for="grp in grouped" :key="grp.type" class="rcg-group">
        <div v-if="grp.type !== 'all'" class="rcg-group-hd" :style="{ '--gcolor': grp.color }">
          <span class="rcg-group-bar" />
          <span class="rcg-group-name">{{ grp.label }}</span>
          <span class="rcg-group-cnt">{{ grp.items.length }} 个资源</span>
        </div>

        <div class="rcg-grid">
          <div
            v-for="(item, idx) in grp.items"
            :key="item.id"
            class="rcg-card"
            :class="{ active: item.id === selectedId }"
            :style="{
              '--tcolor': itemColor(item),
              '--tbg': hexToRgba(itemColor(item), 0.12),
              animationDelay: `${idx * 50}ms`,
            }"
            @click="emit('view', item)"
          >
            <!-- 类型标签 -->
            <div class="rcg-topline">
              <span class="rcg-tag" :style="{ color: itemColor(item) }">{{ itemLabel(item) }}</span>
              <span v-if="qualityBadge(item)" :class="['rcg-quality', qualityBadge(item)?.tone]">
                {{ qualityBadge(item)?.text }}
              </span>
            </div>

            <!-- 预览 -->
            <div class="rcg-preview">
              <div v-if="item.resource_type==='doc'" class="pv-text">{{ getDocPreview(item.content||'') }}</div>
              <div v-else-if="item.resource_type==='mindmap'" class="pv-icon" :style="{ color: itemColor(item) }">
                <ApartmentOutlined /><span>思维导图</span>
              </div>
              <div v-else-if="item.resource_type==='quiz'" class="pv-text pv-quiz">{{ getQuizPreview(item.content||'') }}</div>
              <div v-else-if="item.resource_type==='code'" class="pv-code">
                <pre><code>{{ getCodePreview(item.content||'') }}</code></pre>
              </div>
              <div v-else-if="item.resource_type==='video'" class="pv-icon" :style="{ color: itemColor(item) }">
                <PlayCircleOutlined /><span>教学视频</span>
              </div>
              <div v-else-if="item.resource_type==='openmaic_classroom'" class="pv-icon" :style="{ color: itemColor(item) }">
                <PlayCircleOutlined /><span>智径互动课堂</span>
              </div>
              <div v-else class="pv-icon" :style="{ color: itemColor(item) }">
                <FileTextOutlined /><span>{{ itemLabel(item) }}</span>
              </div>
            </div>

            <!-- 标题 -->
            <div class="rcg-title">{{ item.title }}</div>

            <!-- 知识点 -->
            <div class="rcg-kp">关联知识点：{{ item.knowledge_point_name }}</div>

            <!-- 底部 -->
            <div class="rcg-bottom">
              <span class="rcg-diff">
                <i class="rcg-dot" :style="{ background: getDiff(item.difficulty).color }" />
                {{ getDiff(item.difficulty).label }}
              </span>
              <span class="rcg-view" @click.stop="emit('view', item)"><EyeOutlined /> 查看</span>
            </div>

            <!-- 来源 -->
            <div class="rcg-source">由 {{ AGENT_NAME_MAP[item.resource_type] || item.source_model }} 生成</div>
          </div>
        </div>
      </div>

      <!-- ═══ 分页 ═══ -->
      <div class="rcg-pagination">
        <span class="rcg-pag-info">共 {{ total }} 条 / {{ pageSize }} 条每页</span>
        <div class="rcg-pag-ctl">
          <button class="rcg-pag-btn" :disabled="page<=1" @click="emit('page-change',page-1)">上一页</button>
          <span class="rcg-pag-cur">{{ page }} / {{ totalPages }}</span>
          <button class="rcg-pag-btn" :disabled="page>=totalPages" @click="emit('page-change',page+1)">下一页</button>
          <span class="rcg-pag-jump">跳至<input v-model="jumpPage" class="rcg-jump-inp" @keydown.enter="doJump" />页</span>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.rcg-root {}
.rcg-loading { display:flex; justify-content:center; padding:80px 0; }
.rcg-empty { text-align:center; padding:80px 24px; color:#9b8c78; }
.rcg-empty-icon { font-size:48px; color:#d9d0c0; margin-bottom:12px; }
.rcg-empty p { font-size:15px; font-weight:600; color:#6b5e4a; margin:0 0 4px; }
.rcg-empty span { font-size:13px; }

/* ── 筛选 tabs ── */
.rcg-filters {
  display:flex; gap:8px; margin-bottom:22px; flex-wrap:wrap;
}
.rcg-filter-pill {
  padding:6px 16px; border:1px solid #e8e0d5; border-radius:20px;
  background:#fffdf9; color:#6b5e4a; font-size:13px; cursor:pointer;
  transition: all .2s; letter-spacing:.3px;
}
.rcg-filter-pill:hover { border-color:#b8a890; }
.rcg-filter-pill.on {
  background:var(--fcolor, #4a6fa5); border-color:var(--fcolor, #4a6fa5);
  color:#fff; font-weight:600;
}

/* ── 分组标题 ── */
.rcg-group { margin-bottom:24px; }
.rcg-group-hd {
  display:flex; align-items:center; gap:8px; margin-bottom:14px;
}
.rcg-group-bar {
  width:5px; height:18px; border-radius:3px; background:var(--gcolor); flex-shrink:0;
}
.rcg-group-name { font-size:15px; font-weight:700; color:#2c2416; }
.rcg-group-cnt { font-size:12px; color:#b8a890; }

/* ── Grid ── */
.rcg-grid { display:grid; grid-template-columns:repeat(4,1fr); gap:20px; }
@media(max-width:1100px){.rcg-grid{grid-template-columns:repeat(2,1fr)}}
@media(max-width:600px){.rcg-grid{grid-template-columns:1fr}}

/* ── Card ── */
.rcg-card {
  --tcolor:#4a6fa5; --tbg:rgba(74,111,165,0.12);
  position:relative; background:#fff; border:1px solid #e8e0d5; border-radius:14px;
  padding:20px 18px 16px 20px; cursor:pointer;
  display:flex; flex-direction:column; gap:10px;
  transition: transform .3s cubic-bezier(.34,1.56,.64,1), box-shadow .3s;
  animation:cardIn .55s ease both; overflow:hidden;
}
.rcg-card::before {
  content:""; position:absolute; left:0; top:12px; bottom:12px;
  width:6px; border-radius:0 4px 4px 0; background:var(--tcolor);
  transition:width .3s;
}
.rcg-card:hover { transform:translateY(-4px); box-shadow:0 12px 36px rgba(44,36,22,.08); }
.rcg-card.active {
  border-color:var(--tcolor);
  box-shadow:0 0 0 3px rgba(74,111,165,.1), 0 4px 20px rgba(44,36,22,.05);
  transform:scale(1.015);
}
@keyframes cardIn { from{opacity:0;transform:translateY(20px)} to{opacity:1;transform:translateY(0)} }

/* 类型标签 */
.rcg-topline { display:flex; align-items:center; justify-content:space-between; gap:8px; min-width:0; }
.rcg-tag { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:10.5px; font-weight:600; letter-spacing:1.2px; text-transform:uppercase; }
.rcg-quality { flex:0 0 auto; padding:2px 7px; border-radius:999px; color:#3d8c6e; background:#edf8f1; font-size:11px; font-weight:700; line-height:1.35; letter-spacing:0; }
.rcg-quality.excellent { color:#0f6f45; background:#dff5e9; }
.rcg-quality.good { color:#3d8c6e; background:#edf8f1; }
.rcg-quality.warning { color:#b56a12; background:#fff4df; }
.rcg-quality.danger { color:#b42318; background:#ffe8e4; }
.rcg-quality.neutral { color:#6b5e4a; background:#f3eee6; }

/* 预览 */
.rcg-preview {
  height:148px; border-radius:10px; background:var(--tbg);
  display:flex; align-items:center; justify-content:center; overflow:hidden;
}
.pv-text { padding:14px; font-size:12px; line-height:1.7; color:#6b5e4a; display:-webkit-box; -webkit-box-orient:vertical; overflow:hidden; }
.pv-text { -webkit-line-clamp:6; }
.pv-quiz { -webkit-line-clamp:3; }
.pv-icon { display:flex; flex-direction:column; align-items:center; gap:8px; font-size:12px; }
.pv-icon :deep(.anticon) { font-size:40px; opacity:.75; }
.pv-code { width:100%; height:100%; padding:6px; }
.pv-code pre {
  width:100%; height:100%; margin:0; padding:12px;
  background:#2c2416; color:#d4c8b0; font-family:"SF Mono",Consolas,monospace;
  font-size:11px; line-height:1.6; border-radius:8px; overflow:hidden;
}
.pv-code code { display:-webkit-box; -webkit-line-clamp:5; -webkit-box-orient:vertical; overflow:hidden; }

/* 标题 */
.rcg-title { font-weight:700; font-size:15px; color:#2c2416; line-height:1.5; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; min-height:44px; }

/* 知识点 */
.rcg-kp { font-size:11.5px; color:#9b8c78; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }

/* 底部 */
.rcg-bottom { display:flex; justify-content:space-between; align-items:center; }
.rcg-diff { display:inline-flex; align-items:center; gap:5px; font-size:12px; color:#6b5e4a; }
.rcg-dot { width:7px; height:7px; border-radius:50%; flex-shrink:0; }
.rcg-view { font-size:12px; color:#9b8c78; display:inline-flex; align-items:center; gap:4px; cursor:pointer; transition:color .2s; }
.rcg-view:hover { color:var(--tcolor); }

/* 来源 */
.rcg-source { font-size:10.5px; color:#b8a890; }

/* ── Pagination ── */
.rcg-pagination { display:flex; justify-content:space-between; align-items:center; margin-top:28px; padding-top:18px; border-top:1px solid #e8e0d5; }
.rcg-pag-info { font-size:13px; color:#9b8c78; }
.rcg-pag-ctl { display:flex; align-items:center; gap:8px; }
.rcg-pag-btn {
  padding:5px 14px; border:1px solid #d9d0c0; border-radius:6px;
  background:#fff; color:#6b5e4a; font-size:12px; cursor:pointer; transition:all .2s;
}
.rcg-pag-btn:hover:not(:disabled) { border-color:#4a6fa5; color:#4a6fa5; }
.rcg-pag-btn:disabled { opacity:.4; cursor:not-allowed; }
.rcg-pag-cur { font-size:13px; color:#6b5e4a; min-width:50px; text-align:center; }
.rcg-pag-jump { font-size:13px; color:#9b8c78; margin-left:6px; display:flex; align-items:center; gap:4px; }
.rcg-jump-inp { width:44px; padding:4px 6px; border:1px solid #d9d0c0; border-radius:5px; text-align:center; font-size:13px; color:#2c2416; background:#fff; outline:none; }
.rcg-jump-inp:focus { border-color:#4a6fa5; }
</style>
