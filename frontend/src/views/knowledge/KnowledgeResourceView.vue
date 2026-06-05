<script setup lang="ts">
import { ref, onMounted } from "vue";
import { useRoute, useRouter } from "vue-router";
import { message } from "ant-design-vue";
import {
  ArrowLeftOutlined,
  ApartmentOutlined,
  StarOutlined,
  PlayCircleOutlined,
} from "@ant-design/icons-vue";
import { getResourceById, type ResourceItem } from "@/api/resource";
import { renderMarkdown } from "@/utils/markdown";
import MindMapViewer from "@/components/resource/MindMapViewer.vue";
import QuizViewer from "@/components/resource/QuizViewer.vue";

const route = useRoute();
const router = useRouter();

const resource = ref<ResourceItem | null>(null);
const loading = ref(false);

const TYPE_CONFIG: Record<string, { label: string; color: string }> = {
  doc: { label: "文档", color: "#4f6ef6" },
  mindmap: { label: "思维导图", color: "#2d8c5e" },
  quiz: { label: "题库", color: "#8b5cf6" },
  code: { label: "代码", color: "#f59e0b" },
  video: { label: "视频", color: "#06b6d4" },
};

const DIFFICULTY_CONFIG: Record<string, { label: string; color: string }> = {
  easy: { label: "简单", color: "green" },
  medium: { label: "中等", color: "orange" },
  hard: { label: "困难", color: "red" },
};

const AGENT_NAME_MAP: Record<string, string> = {
  doc: "文档Agent",
  mindmap: "思维导图Agent",
  quiz: "题库Agent",
  code: "代码Agent",
  video: "视频Agent",
};

function getTypeConfig(type: string) {
  return TYPE_CONFIG[type] || TYPE_CONFIG.doc;
}

function getDiffInfo(d: string) {
  return DIFFICULTY_CONFIG[d] || { label: d || "中等", color: "default" };
}

async function fetchResource() {
  const id = Number(route.params.resourceId);
  if (!id) return;
  loading.value = true;
  try {
    const { data } = await getResourceById(id);
    if (data.code === 0 && data.data) {
      resource.value = data.data;
    } else {
      message.error("资源不存在");
      router.replace("/knowledge");
    }
  } catch {
    message.error("加载失败");
  } finally {
    loading.value = false;
  }
}

function goBack() {
  router.push("/knowledge");
}

onMounted(() => fetchResource());
</script>

<template>
  <div class="rdr-root">
    <!-- 顶部导航 -->
    <div class="rdr-topbar">
      <a-button type="text" size="large" @click="goBack">
        <ArrowLeftOutlined /> 返回知识库
      </a-button>
      <a-tag v-if="resource" :color="getTypeConfig(resource.resource_type).color">
        {{ getTypeConfig(resource.resource_type).label }}
      </a-tag>
    </div>

    <a-spin :spinning="loading">
      <template v-if="resource">
        <!-- 预览区 -->
        <div class="rdr-preview">
          <MindMapViewer
            v-if="resource.resource_type === 'mindmap'"
            :content="resource.content || ''"
          />
          <QuizViewer
            v-else-if="resource.resource_type === 'quiz'"
            :content="resource.content || ''"
          />
          <div v-else-if="resource.resource_type === 'code'" class="rdr-code">
            <pre><code>{{ resource.content }}</code></pre>
          </div>
          <div v-else-if="resource.resource_type === 'video'" class="rdr-video">
            <PlayCircleOutlined style="font-size: 64px; color: #06b6d4; margin-bottom: 16px;" />
            <p>教学视频脚本</p>
            <div class="rdr-video-text">{{ resource.content }}</div>
          </div>
          <div v-else class="rdr-markdown markdown-body" v-html="renderMarkdown(resource.content || '')" />
        </div>

        <!-- 元信息 -->
        <div class="rdr-meta">
          <h2 class="rdr-title">{{ resource.title }}</h2>
          <div class="rdr-meta-row">
            <span class="rdr-kp">
              <ApartmentOutlined /> 关联知识点：{{ resource.knowledge_point_name }}
            </span>
          </div>
          <div class="rdr-meta-row">
            <a-tag :color="getDiffInfo(resource.difficulty).color" size="small">
              {{ getDiffInfo(resource.difficulty).label }}
            </a-tag>
            <span class="rdr-source">
              由 {{ AGENT_NAME_MAP[resource.resource_type] || resource.source_model }} 生成
            </span>
            <span class="rdr-time">
              生成时间：{{ resource.created_at
                ? new Date(resource.created_at).toLocaleString("zh-CN")
                : "未知" }}
            </span>
          </div>
        </div>

        <!-- 操作 -->
        <div class="rdr-actions">
          <a-button size="large">
            <StarOutlined /> 标记完成
          </a-button>
        </div>
      </template>
    </a-spin>
  </div>
</template>

<style scoped>
.rdr-root {
  max-width: 960px;
  margin: 0 auto;
  padding: 20px 24px;
}

/* 顶部导航 */
.rdr-topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 20px;
}

/* 预览区 */
.rdr-preview {
  background: var(--color-bg-card);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  padding: 24px;
  min-height: 400px;
}

.rdr-code {
  background: #1e1e1e;
  color: #d4d4d4;
  border-radius: 8px;
  padding: 20px;
  overflow: auto;
  font-family: Consolas, "SF Mono", monospace;
  font-size: 14px;
  line-height: 1.6;
}

.rdr-code pre {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
}

.rdr-video {
  text-align: center;
  padding: 40px 20px;
}

.rdr-video p {
  color: var(--color-text-muted);
  font-size: var(--text-lg);
  margin: 0 0 20px;
}

.rdr-video-text {
  text-align: left;
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  line-height: 1.8;
  white-space: pre-wrap;
  max-height: 400px;
  overflow-y: auto;
}

.rdr-markdown {
  line-height: 1.9;
  font-size: var(--text-base);
}

.rdr-markdown :deep(h1),
.rdr-markdown :deep(h2),
.rdr-markdown :deep(h3) {
  margin-top: 20px;
  margin-bottom: 10px;
}

.rdr-markdown :deep(pre) {
  background: #1e1e1e;
  color: #d4d4d4;
  border-radius: 8px;
  padding: 16px 20px;
  overflow: auto;
  font-size: 13px;
  line-height: 1.5;
}

.rdr-markdown :deep(code) {
  font-family: Consolas, "SF Mono", monospace;
  font-size: 13px;
  background: #f0f0f0;
  padding: 2px 6px;
  border-radius: 4px;
}

.rdr-markdown :deep(pre code) {
  background: transparent;
  padding: 0;
}

/* 元信息 */
.rdr-meta {
  margin-top: 24px;
  padding: 20px 24px;
  background: var(--color-bg-card);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
}

.rdr-title {
  font-size: var(--text-2xl);
  font-weight: 700;
  color: var(--color-text-primary);
  margin: 0 0 12px;
  line-height: 1.3;
}

.rdr-meta-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 6px;
  flex-wrap: wrap;
}

.rdr-kp {
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}

.rdr-source {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

.rdr-time {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

/* 操作 */
.rdr-actions {
  display: flex;
  gap: 16px;
  margin-top: 24px;
  padding-bottom: 40px;
}
</style>
