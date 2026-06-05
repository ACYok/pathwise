<script setup lang="ts">
import { ref, computed } from "vue";
import {
  EyeOutlined,
  ApartmentOutlined,
  PlayCircleOutlined,
  FileTextOutlined,
  CodeOutlined,
  LeftOutlined,
  RightOutlined,
} from "@ant-design/icons-vue";
import type { ResourceItem } from "@/api/resource";

// ── Props & Emits ──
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

// ── 页面跳转输入 ──
const jumpPage = ref("");

function doJump() {
  const n = parseInt(jumpPage.value, 10);
  if (n >= 1) {
    emit("page-change", n);
    jumpPage.value = "";
  }
}

const totalPages = computed(() => Math.max(1, Math.ceil(props.total / props.pageSize)));

// ── 常量映射 ──
const TYPE_CONFIG: Record<string, { label: string; color: string; icon: any }> = {
  doc: { label: "文档", color: "#4f6ef6", icon: FileTextOutlined },
  mindmap: { label: "思维导图", color: "#2d8c5e", icon: ApartmentOutlined },
  quiz: { label: "题库", color: "#8b5cf6", icon: FileTextOutlined },
  code: { label: "代码", color: "#f59e0b", icon: CodeOutlined },
  video: { label: "视频", color: "#06b6d4", icon: PlayCircleOutlined },
};

const AGENT_NAME_MAP: Record<string, string> = {
  doc: "文档Agent",
  mindmap: "思维导图Agent",
  quiz: "题库Agent",
  code: "代码Agent",
  video: "视频Agent",
};

const DIFFICULTY_CONFIG: Record<string, { label: string; color: string }> = {
  easy: { label: "简单", color: "green" },
  medium: { label: "中等", color: "orange" },
  hard: { label: "困难", color: "red" },
};

function getTypeConfig(type: string) {
  return TYPE_CONFIG[type] || TYPE_CONFIG.doc;
}

function getDifficulty(d: string) {
  return DIFFICULTY_CONFIG[d] || { label: d || "中等", color: "default" };
}

// ── 预览辅助 ──
function getQuizPreview(content: string): string {
  try {
    const quiz = JSON.parse(content);
    const firstQ = quiz.questions?.[0];
    if (firstQ) return `[${firstQ.type}] ${firstQ.question}`;
  } catch {
    /* ignore */
  }
  return (content || "").slice(0, 100);
}

function getDocPreview(content: string): string {
  return (content || "").replace(/[#*`>\[\]!\-|]/g, "").slice(0, 200);
}

function getCodePreview(content: string): string {
  const lines = (content || "").split("\n").slice(0, 5);
  return lines.join("\n");
}

</script>

<template>
  <div class="rcg-root">
    <!-- Loading -->
    <div v-if="loading" class="rcg-loading">
      <a-spin size="large" tip="加载资源中..." />
    </div>

    <!-- Empty -->
    <div v-else-if="!items.length" class="rcg-empty">
      <FileTextOutlined style="font-size: 48px; color: #ccc" />
      <p>暂无学习资源，请先生成学习路径并在节点学习中触发生成资源</p>
    </div>

    <!-- Grid -->
    <template v-else>
      <div class="rcg-grid">
        <div
          v-for="item in items"
          :key="item.id"
          class="rcg-card"
          :class="{ active: item.id === selectedId }"
          @click="emit('view', item)"
        >
          <!-- 类型标签 -->
          <div class="rcg-card-tag">
            <a-tag :color="getTypeConfig(item.resource_type).color" size="small">
              {{ getTypeConfig(item.resource_type).label }}
            </a-tag>
          </div>

          <!-- 预览区 -->
          <div class="rcg-card-preview" :class="'preview-' + item.resource_type">
            <!-- doc: 文字摘要 -->
            <div v-if="item.resource_type === 'doc'" class="preview-doc">
              {{ getDocPreview(item.content || '') }}
            </div>

            <!-- mindmap: 图标占位 -->
            <div v-else-if="item.resource_type === 'mindmap'" class="preview-icon">
              <ApartmentOutlined />
              <span>思维导图</span>
            </div>

            <!-- quiz: 题目片段 -->
            <div v-else-if="item.resource_type === 'quiz'" class="preview-quiz">
              {{ getQuizPreview(item.content || '') }}
            </div>

            <!-- code: 代码片段 -->
            <div v-else-if="item.resource_type === 'code'" class="preview-code">
              <pre><code>{{ getCodePreview(item.content || '') }}</code></pre>
            </div>

            <!-- video: 播放图标占位 -->
            <div v-else-if="item.resource_type === 'video'" class="preview-icon">
              <PlayCircleOutlined />
              <span>教学视频</span>
            </div>

            <!-- fallback -->
            <div v-else class="preview-icon">
              <FileTextOutlined />
              <span>{{ getTypeConfig(item.resource_type).label }}</span>
            </div>
          </div>

          <!-- 标题 -->
          <div class="rcg-card-title">{{ item.title }}</div>

          <!-- 知识点 -->
          <div class="rcg-card-kp">
            关联知识点：{{ item.knowledge_point_name }}
          </div>

          <!-- 底部行 -->
          <div class="rcg-card-bottom">
            <a-tag :color="getDifficulty(item.difficulty).color" size="small">
              {{ getDifficulty(item.difficulty).label }}
            </a-tag>
            <a-button
              type="text"
              size="small"
              @click.stop="emit('view', item)"
            >
              <EyeOutlined />
            </a-button>
          </div>

          <!-- 来源 -->
          <div class="rcg-card-source">
            由 {{ AGENT_NAME_MAP[item.resource_type] || item.source_model }} 生成
          </div>
        </div>
      </div>

      <!-- 分页 -->
      <div class="rcg-pagination">
        <span class="rcg-pag-info">
          共 {{ total }} 条 / {{ pageSize }} 条每页
        </span>
        <div class="rcg-pag-controls">
          <a-button
            size="small"
            :disabled="page <= 1"
            @click="emit('page-change', page - 1)"
          >
            <LeftOutlined /> 上一页
          </a-button>
          <span class="rcg-pag-cur">{{ page }} / {{ totalPages }}</span>
          <a-button
            size="small"
            :disabled="page >= totalPages"
            @click="emit('page-change', page + 1)"
          >
            下一页 <RightOutlined />
          </a-button>
          <span class="rcg-pag-jump">
            跳至
            <a-input
              v-model:value="jumpPage"
              size="small"
              style="width: 52px"
              @keydown.enter="doJump"
            />
            页
          </span>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.rcg-root {
  /* container */
}

/* ── Loading / Empty ── */
.rcg-loading {
  display: flex;
  justify-content: center;
  padding: 60px 0;
}
.rcg-empty {
  text-align: center;
  padding: 60px 24px;
  color: var(--color-text-muted);
}
.rcg-empty p {
  margin-top: 12px;
  font-size: var(--text-sm);
}

/* ── Grid ── */
.rcg-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
}

@media (max-width: 1100px) {
  .rcg-grid { grid-template-columns: repeat(2, 1fr); }
}
@media (max-width: 600px) {
  .rcg-grid { grid-template-columns: 1fr; }
}

/* ── Card ── */
.rcg-card {
  background: var(--color-bg-card);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  padding: 16px;
  cursor: pointer;
  transition: box-shadow 0.2s, transform 0.2s;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.rcg-card:hover {
  box-shadow: var(--shadow-md);
  transform: translateY(-2px);
}
.rcg-card.active {
  border-color: var(--color-primary-500);
  box-shadow: 0 0 0 2px rgba(45, 140, 94, 0.15);
}

.rcg-card-tag {
  /* type tag top-left */
}

.rcg-card-preview {
  height: 140px;
  border-radius: var(--radius-md);
  background: var(--color-bg-page);
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

.preview-doc {
  padding: 12px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--color-text-secondary);
  display: -webkit-box;
  -webkit-line-clamp: 6;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.preview-quiz {
  padding: 12px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--color-text-secondary);
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.preview-code {
  width: 100%;
  height: 100%;
  padding: 8px;
}
.preview-code pre {
  width: 100%;
  height: 100%;
  margin: 0;
  padding: 8px;
  background: #1e1e1e;
  color: #d4d4d4;
  font-family: Consolas, "SF Mono", monospace;
  font-size: 11px;
  line-height: 1.5;
  border-radius: 6px;
  overflow: hidden;
}
.preview-code code {
  display: -webkit-box;
  -webkit-line-clamp: 5;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.preview-icon {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  color: var(--color-text-muted);
  font-size: 12px;
}
.preview-icon :deep(.anticon) {
  font-size: 36px;
}

.rcg-card-title {
  font-weight: 600;
  font-size: var(--text-base);
  color: var(--color-text-primary);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  line-height: 1.4;
  min-height: 38px;
}

.rcg-card-kp {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.rcg-card-bottom {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.rcg-card-source {
  font-size: 11px;
  color: var(--color-text-muted);
  padding-top: 4px;
  border-top: 1px solid var(--color-border-light);
}

/* ── Pagination ── */
.rcg-pagination {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 20px;
  padding: 12px 0;
  border-top: 1px solid var(--color-border-light);
}

.rcg-pag-info {
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}

.rcg-pag-controls {
  display: flex;
  align-items: center;
  gap: 8px;
}

.rcg-pag-cur {
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  min-width: 60px;
  text-align: center;
}

.rcg-pag-jump {
  font-size: var(--text-sm);
  color: var(--color-text-muted);
  margin-left: 8px;
  display: flex;
  align-items: center;
  gap: 4px;
}
</style>
