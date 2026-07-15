<script setup lang="ts">
import { computed, ref, onMounted } from "vue";
import { useRoute, useRouter } from "vue-router";
import { message } from "ant-design-vue";
import {
  ArrowLeftOutlined,
  StarOutlined,
  PlayCircleOutlined,
  CheckCircleFilled,
} from "@ant-design/icons-vue";
import { getResourceById, recordResourceLearningEvent, type ResourceItem } from "@/api/resource";
import { renderMarkdown } from "@/utils/markdown";
import { getResourceVideoUrl } from "@/utils/resourceMedia";
import { getOpenmaicClassroomUrl } from "@/lib/openmaicResourceBundle";
import { buildResourceQualitySummary } from "@/lib/resourceQuality";
import MindMapViewer from "@/components/resource/MindMapViewer.vue";
import QuizViewer from "@/components/resource/QuizViewer.vue";

const route = useRoute();
const router = useRouter();

const resource = ref<ResourceItem | null>(null);
const loading = ref(false);
const markingComplete = ref(false);
const viewedResourceId = ref<number | null>(null);
const isCompleted = computed(() => resource.value?.learning_state?.completed ?? false);
const qualitySummary = computed(() => resource.value ? buildResourceQualitySummary(resource.value) : null);

const TYPE_CONFIG: Record<string, { label: string; color: string }> = {
  doc:      { label: "文档",     color: "#4a6fa5" },
  mindmap:  { label: "思维导图", color: "#3d8c6e" },
  quiz:     { label: "题库",     color: "#7c5cbf" },
  code:     { label: "代码",     color: "#e07b39" },
  video:    { label: "视频",     color: "#2e9e9e" },
  openmaic_classroom: { label: "智径互动课堂", color: "#168653" },
};

const DIFFICULTY_CONFIG: Record<string, { label: string; color: string }> = {
  easy:   { label: "简单", color: "#3d8c6e" },
  medium: { label: "中等", color: "#e07b39" },
  hard:   { label: "困难", color: "#c4625a" },
};

const AGENT_NAME_MAP: Record<string, string> = {
  doc: "文档Agent", mindmap: "思维导图Agent",
  quiz: "题库Agent", code: "代码Agent", video: "视频Agent",
  openmaic_classroom: "OpenMAIC",
};

function getTypeConfig(type: string) {
  return TYPE_CONFIG[type] || TYPE_CONFIG.doc;
}
function getDiffInfo(d: string) {
  return DIFFICULTY_CONFIG[d] || { label: d || "中等", color: "#9b8c78" };
}

async function fetchResource() {
  const id = Number(route.params.resourceId);
  if (!id) return;
  loading.value = true;
  try {
    const { data } = await getResourceById(id);
    if (data.code === 0 && data.data) {
      resource.value = data.data;
      void recordViewEvent(data.data.id);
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

async function recordViewEvent(resourceId: number) {
  if (viewedResourceId.value === resourceId) return;
  viewedResourceId.value = resourceId;
  try {
    await recordResourceLearningEvent(resourceId, {
      event_type: "viewed",
      progress_percent: resource.value?.learning_state?.progress_percent ?? null,
    });
  } catch {
    viewedResourceId.value = null;
  }
}

async function handleMarkComplete() {
  if (!resource.value || isCompleted.value || markingComplete.value) return;
  markingComplete.value = true;
  try {
    await recordResourceLearningEvent(resource.value.id, {
      event_type: "completed",
      progress_percent: 100,
    });
    resource.value = {
      ...resource.value,
      learning_state: {
        completed: true,
        latest_event_type: "completed",
        progress_percent: 100,
        duration_seconds: resource.value.learning_state?.duration_seconds ?? null,
        rating: resource.value.learning_state?.rating ?? null,
        note: resource.value.learning_state?.note ?? null,
        updated_at: new Date().toISOString(),
      },
    };
    message.success("\u5df2\u8bb0\u5f55\u5b66\u4e60\u5b8c\u6210");
  } catch {
    message.error("\u8bb0\u5f55\u5b8c\u6210\u72b6\u6001\u5931\u8d25");
  } finally {
    markingComplete.value = false;
  }
}

function goBack() {
  router.push("/knowledge");
}

onMounted(() => fetchResource());
</script>

<template>
  <div class="rdr-root">
    <!-- 顶部导航 — 面包屑式 -->
    <div class="rdr-topbar">
      <a-button type="text" class="rdr-back" @click="goBack">
        <ArrowLeftOutlined /> 知识库
      </a-button>
      <span class="rdr-breadcrumb">/ 资源详情</span>
      <span v-if="resource" class="rdr-type-badge" :style="{ color: getTypeConfig(resource.resource_type).color }">
        {{ getTypeConfig(resource.resource_type).label }}
      </span>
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
            <video v-if="getResourceVideoUrl(resource)" :src="getResourceVideoUrl(resource)" controls preload="metadata"></video>
            <template v-else>
              <PlayCircleOutlined style="font-size: 56px; color: #4a8c8c; margin-bottom: 16px;" />
              <p>视频正在生成中</p>
            </template>
          </div>
          <div v-else-if="resource.resource_type === 'openmaic_classroom'" class="rdr-classroom">
            <iframe
              v-if="getOpenmaicClassroomUrl(resource)"
              :src="getOpenmaicClassroomUrl(resource)"
              title="智径互动课堂"
              allow="microphone; camera"
              allowfullscreen
            />
            <div v-else class="rdr-classroom-empty">
              <PlayCircleOutlined style="font-size: 56px; color: #168653; margin-bottom: 16px;" />
              <p>智径互动课堂链接不可用</p>
            </div>
          </div>
          <div v-else class="rdr-markdown" v-html="renderMarkdown(resource.content || '')" />
        </div>

        <!-- 元信息 -->
        <div class="rdr-meta">
          <h1 class="rdr-title">{{ resource.title }}</h1>
          <div class="rdr-meta-row">
            <span class="rdr-kp">关联知识点：{{ resource.knowledge_point_name }}</span>
          </div>
          <div class="rdr-meta-row">
            <span class="rdr-diff-dot" :style="{ background: getDiffInfo(resource.difficulty).color }" />
            <span class="rdr-diff-label">{{ getDiffInfo(resource.difficulty).label }}</span>
            <span class="rdr-sep">·</span>
            <span class="rdr-source">由 {{ AGENT_NAME_MAP[resource.resource_type] || resource.source_model }} 生成</span>
            <span class="rdr-sep">·</span>
            <span class="rdr-time">{{ resource.created_at
              ? new Date(resource.created_at).toLocaleString("zh-CN")
              : "未知" }}</span>
          </div>
          <div v-if="qualitySummary" class="rdr-quality">
            <div>
              <strong>{{ qualitySummary.scoreText }}</strong>
              <span>{{ qualitySummary.levelText }}</span>
              <em>{{ qualitySummary.riskText }}</em>
            </div>
            <p v-if="qualitySummary.summary">{{ qualitySummary.summary }}</p>
            <div v-if="qualitySummary.dimensions.length" class="rdr-quality-dims">
              <i v-for="dimension in qualitySummary.dimensions" :key="dimension.key">
                {{ dimension.label }} {{ dimension.score }}分
              </i>
            </div>
          </div>
        </div>

        <!-- 操作 -->
        <div class="rdr-actions">
          <button class="rdr-btn-outline" :disabled="markingComplete || isCompleted" @click="handleMarkComplete">
            <CheckCircleFilled v-if="isCompleted" />
            <StarOutlined v-else />
            {{ isCompleted ? "\u5df2\u5b8c\u6210\u5b66\u4e60" : markingComplete ? "\u8bb0\u5f55\u4e2d..." : "\u6807\u8bb0\u5b8c\u6210" }}
          </button>
        </div>
      </template>
    </a-spin>
  </div>
</template>

<style scoped>
.rdr-root { max-width:920px; margin:0 auto; padding:32px 24px; }

.rdr-topbar { display:flex; align-items:center; gap:8px; margin-bottom:28px; }
.rdr-back { font-size:14px; color:#6b5e4a; padding:4px 8px; }
.rdr-back:hover { color:#4a6fa5; }
.rdr-breadcrumb { font-size:13px; color:#b8a890; }
.rdr-type-badge { margin-left:auto; font-size:11px; font-weight:600; letter-spacing:1.2px; }

.rdr-preview {
  background:#fff; border:1px solid #e8e0d5; border-radius:16px;
  padding:36px; min-height:500px; box-shadow:0 2px 20px rgba(44,36,22,.05);
}
.rdr-code {
  background:#2c2416; color:#d4c8b0; border-radius:10px;
  padding:28px; overflow:auto; font-family:"SF Mono",Consolas,monospace;
  font-size:14px; line-height:1.7;
}
.rdr-code pre { margin:0; white-space:pre-wrap; word-break:break-word; }
.rdr-video { text-align:center; padding:18px; }
.rdr-video video { width:100%; max-height:520px; border-radius:12px; background:#0f1c16; }
.rdr-video p { color:#6b5e4a; font-size:16px; margin:0 0 20px; font-weight:600; }
.rdr-classroom { min-height:560px; overflow:hidden; border:1px solid #dce5e0; border-radius:12px; background:#f8fbf9; }
.rdr-classroom iframe { width:100%; height:560px; border:0; display:block; }
.rdr-classroom-empty { min-height:560px; display:flex; flex-direction:column; align-items:center; justify-content:center; color:#168653; text-align:center; }

.rdr-markdown { line-height:1.95; font-size:15.5px; color:#2c2416; }
.rdr-markdown :deep(h1),.rdr-markdown :deep(h2),.rdr-markdown :deep(h3) { margin-top:28px; margin-bottom:14px; color:#2c2416; }
.rdr-markdown :deep(pre) { background:#2c2416; color:#d4c8b0; border-radius:10px; padding:22px 26px; overflow:auto; font-size:13.5px; line-height:1.65; }
.rdr-markdown :deep(code) { font-family:"SF Mono",Consolas,monospace; font-size:13px; background:#f0ebe0; padding:2px 6px; border-radius:4px; color:#5b4a3a; }
.rdr-markdown :deep(pre code) { background:transparent; padding:0; color:#d4c8b0; }

.rdr-meta {
  margin-top:32px; padding:32px 36px;
  background:#fff; border:1px solid #e8e0d5; border-radius:16px;
  box-shadow:0 2px 16px rgba(44,36,22,.04);
}
.rdr-title { font-size:28px; font-weight:700; color:#2c2416; margin:0 0 16px; line-height:1.3; letter-spacing:-.4px; }
.rdr-meta-row { display:flex; align-items:center; gap:8px; margin-bottom:4px; flex-wrap:wrap; }
.rdr-kp { font-size:13px; color:#9b8c78; }
.rdr-diff-dot { width:8px; height:8px; border-radius:50%; flex-shrink:0; }
.rdr-diff-label { font-size:13px; color:#6b5e4a; }
.rdr-sep { color:#d9d0c0; margin:0 2px; }
.rdr-source { font-size:13px; color:#9b8c78; }
.rdr-time { font-size:13px; color:#b8a890; }
.rdr-quality { margin-top:18px; padding:14px 16px; border:1px solid #d9ebe2; border-radius:10px; background:#f8fcfa; }
.rdr-quality > div:first-child { display:flex; align-items:center; flex-wrap:wrap; gap:9px; }
.rdr-quality strong { color:#2c2416; font-size:15px; }
.rdr-quality span { padding:2px 8px; color:#3d8c6e; background:#e8f6ee; border-radius:999px; font-size:12px; font-weight:700; }
.rdr-quality em { color:#6b5e4a; font-size:12px; font-style:normal; }
.rdr-quality p { margin:9px 0 0; color:#6b5e4a; font-size:13px; line-height:1.6; }
.rdr-quality-dims { display:flex; flex-wrap:wrap; gap:7px; margin-top:10px; }
.rdr-quality-dims i { padding:3px 9px; color:#5b4a3a; background:#fff; border:1px solid #e8e0d5; border-radius:999px; font-size:12px; font-style:normal; }

.rdr-actions { margin-top:28px; }
.rdr-btn-outline {
  padding:12px 36px; border:1px solid #d9d0c0; border-radius:10px;
  background:#fff; color:#6b5e4a; font-size:14px; cursor:pointer;
  display:inline-flex; align-items:center; justify-content:center; gap:6px; transition:all .2s;
}
.rdr-btn-outline:hover { border-color:#4a6fa5; color:#4a6fa5; background:#faf7f2; }
.rdr-btn-outline:disabled { cursor:default; border-color:#d8e4dc; color:#3d8c6e; background:#f5faf7; }
</style>
