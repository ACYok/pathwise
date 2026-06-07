<script setup lang="ts">
import { ref, onMounted, watch } from "vue";
import { useRouter } from "vue-router";
import { message, Modal } from "ant-design-vue";
import {
  BookOutlined,
  FileTextOutlined,
  PlusOutlined,
  DeleteOutlined,
  SearchOutlined,
  InboxOutlined,
  ApartmentOutlined,
  ReloadOutlined,
  ExperimentOutlined,
  StarOutlined,
  PlayCircleOutlined,
} from "@ant-design/icons-vue";
import { getToken } from "@/utils/token";
import { listCourses, createCourse, deleteCourse, type CourseItem } from "@/api/courses";
import {
  uploadMaterial, listMaterials, searchKnowledge,
  listKnowledgePoints, getKnowledgePoint, deleteMaterial,
  type MaterialItem, type ChunkResult,
  type KnowledgeChapter, type KnowledgePoint, type KnowledgePointDetail,
} from "@/api/knowledge";
import { listResources, type ResourceItem } from "@/api/resource";
import { renderMarkdown } from "@/utils/markdown";
import ResourceCardGrid from "@/components/resource/ResourceCardGrid.vue";
import MindMapViewer from "@/components/resource/MindMapViewer.vue";
import QuizViewer from "@/components/resource/QuizViewer.vue";

const router = useRouter();

// ── 课程 ──
const courses = ref<CourseItem[]>([]);
const selectedCourseId = ref<number | null>(null);
const coursesLoading = ref(false);

watch(selectedCourseId, (id) => {
  if (id) fetchMaterials();
});

const selectedCourse = ref<CourseItem | null>(null);
watch(selectedCourseId, (id) => {
  selectedCourse.value = courses.value.find((c) => c.id === id) ?? null;
});

async function fetchCourses() {
  coursesLoading.value = true;
  try {
    const { data } = await listCourses();
    if (data.code === 0 && data.data) {
      courses.value = data.data;
      if (!selectedCourseId.value && courses.value.length > 0) {
        selectedCourseId.value = courses.value[0].id;
      }
    }
  } catch { /* ignore */ } finally { coursesLoading.value = false; }
}

async function handleCreateCourse() {
  const name = window.prompt("请输入课程名称：");
  if (!name?.trim()) return;
  const desc = window.prompt("请输入课程描述（可选）：") || "";
  try {
    const { data } = await createCourse(name.trim(), desc);
    if (data.code === 0) {
      message.success("课程创建成功");
      await fetchCourses();
      if (data.data) selectedCourseId.value = data.data.id;
    }
  } catch { message.error("创建失败"); }
}

async function handleDeleteCourse() {
  if (!selectedCourseId.value) return;
  Modal.confirm({
    title: "确认删除",
    content: `确定要删除课程「${selectedCourse.value?.name}」吗？所有教材将被清除。`,
    okText: "删除",
    okType: "danger",
    cancelText: "取消",
    onOk: async () => {
      try {
        await deleteCourse(selectedCourseId.value!);
        message.success("已删除");
        selectedCourseId.value = null;
        await fetchCourses();
      } catch { message.error("删除失败"); }
    },
  });
}

// ── 上传 ──
const fileList = ref<any[]>([]);
const uploading = ref(false);

function getUploadHeaders() {
  return { Authorization: `Bearer ${getToken()}` };
}

function handleUploadChange(info: any) {
  if (info.file.status === "uploading") {
    uploading.value = true;
  } else if (info.file.status === "done") {
    uploading.value = false;
    fileList.value = [];
    const resp = info.file.response;
    if (resp?.code === 0) {
      message.success(`${info.file.name} 上传成功，正在解析...`);
      setTimeout(() => fetchMaterials(), 3000);
      setTimeout(() => fetchMaterials(), 8000);
    } else {
      message.error(resp?.message || "上传失败");
    }
  } else if (info.file.status === "error") {
    uploading.value = false;
    message.error("上传失败");
  }
}

function beforeUpload(file: File) {
  if (!selectedCourseId.value) {
    message.warning("请先创建或选择课程");
    return false;
  }
  const ext = file.name.split(".").pop()?.toLowerCase() || "";
  if (!["pdf", "ppt", "pptx", "docx"].includes(ext)) {
    message.error("仅支持 PDF、PPT、DOCX 文件");
    return false;
  }
  return true;
}

// ── 教材 ──
const materials = ref<MaterialItem[]>([]);
const materialsLoading = ref(false);

async function fetchMaterials() {
  if (!selectedCourseId.value) return;
  materialsLoading.value = true;
  try {
    const { data } = await listMaterials(selectedCourseId.value ?? undefined);
    if (data.code === 0 && data.data) {
      materials.value = data.data;
    }
  } catch { /* ignore */ } finally { materialsLoading.value = false; }
}

// ── 搜索 ──
const searchQuery = ref("");
const searching = ref(false);
const searchResults = ref<ChunkResult[]>([]);

async function handleSearch() {
  if (!searchQuery.value.trim()) return;
  searching.value = true;
  try {
    const { data } = await searchKnowledge(searchQuery.value.trim(), selectedCourseId.value ?? undefined);
    if (data.code === 0 && data.data) {
      searchResults.value = data.data;
    }
  } catch { /* ignore */ } finally { searching.value = false; }
}

// ── 知识点 ──
const knowledgeChapters = ref<KnowledgeChapter[]>([]);
const selectedPoint = ref<KnowledgePointDetail | null>(null);
const pointsLoading = ref(false);

watch(selectedCourseId, (id) => {
  if (id) fetchKnowledgePoints();
  else knowledgeChapters.value = [];
});

async function fetchKnowledgePoints() {
  if (!selectedCourseId.value) return;
  pointsLoading.value = true;
  try {
    const { data } = await listKnowledgePoints(selectedCourseId.value);
    if (data.code === 0 && data.data) {
      knowledgeChapters.value = data.data;
    }
  } catch { /* ignore */ } finally { pointsLoading.value = false; }
}

async function selectPoint(pointId: number) {
  try {
    const { data } = await getKnowledgePoint(pointId);
    if (data.code === 0 && data.data) {
      selectedPoint.value = data.data;
    }
  } catch { /* ignore */ }
}

async function handleExtractPoints() {
  if (!selectedCourseId.value) return;
  pointsLoading.value = true;
  try {
    const { default: client } = await import("@/api/client");
    const { data } = await client.post("/api/knowledge/points/extract", null, {
      params: { course_id: selectedCourseId.value },
    });
    if (data.code === 0) {
      message.success(data.data?.message || "提取完成");
      await fetchKnowledgePoints();
    }
  } catch { message.error("提取失败"); }
  finally { pointsLoading.value = false; }
}

async function handleDeleteMaterial(m: MaterialItem) {
  Modal.confirm({
    title: "确认删除",
    content: `确定删除「${m.file_name}」吗？该操作不可撤销。`,
    okText: "删除",
    okType: "danger",
    cancelText: "取消",
    onOk: async () => {
      try {
        await deleteMaterial(m.id);
        message.success("已删除");
        await fetchMaterials();
        await fetchKnowledgePoints();
      } catch { message.error("删除失败"); }
    },
  });
}

onMounted(() => fetchCourses());

// ── 学习资源 ──
const resources = ref<ResourceItem[]>([]);
const resourcesTotal = ref(0);
const resourcesPage = ref(1);
const resourcesPageSize = ref(20);
const resourcesLoading = ref(false);
const selectedResource = ref<ResourceItem | null>(null);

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

function getDifficultyInfo(d: string) {
  return DIFFICULTY_CONFIG[d] || { label: d || "中等", color: "default" };
}

function getContentExcerpt(content: string | null): string {
  if (!content) return "暂无描述";
  const plain = content.replace(/[#*`>\[\]!\-|]/g, "").slice(0, 500);
  return plain || "暂无描述";
}

watch(selectedCourseId, (id) => {
  if (id) {
    resourcesPage.value = 1;
    fetchResources();
  } else {
    resources.value = [];
    resourcesTotal.value = 0;
  }
});

async function fetchResources() {
  if (!selectedCourseId.value) return;
  resourcesLoading.value = true;
  try {
    const { data } = await listResources(
      selectedCourseId.value,
      resourcesPage.value,
      resourcesPageSize.value,
    );
    if (data.code === 0 && data.data) {
      resources.value = data.data.items;
      resourcesTotal.value = data.data.total;
    }
  } catch {
    /* ignore */
  } finally {
    resourcesLoading.value = false;
  }
}

function viewResource(resource: ResourceItem) {
  selectedResource.value = resource;
}

function handleResourcePageChange(page: number) {
  resourcesPage.value = page;
  fetchResources();
}

function handleStartStudy(resource: ResourceItem) {
  router.push(`/knowledge/resource/${resource.id}`);
}
</script>

<template>
  <div class="knowledge-root">
    <!-- ═══════ 课程选择栏 ═══════ -->
    <div class="course-bar">
      <div class="course-left">
        <a-select
          v-model:value="selectedCourseId"
          placeholder="选择课程"
          style="width: 240px;"
          :loading="coursesLoading"
          size="large"
        >
          <a-select-option v-for="c in courses" :key="c.id" :value="c.id">
            <BookOutlined style="margin-right: 8px;" /> {{ c.name }}
          </a-select-option>
        </a-select>
        <a-button @click="handleCreateCourse">
          <PlusOutlined /> 新建课程
        </a-button>
        <a-button v-if="selectedCourseId" danger @click="handleDeleteCourse">
          <DeleteOutlined />
        </a-button>
      </div>
      <div v-if="selectedCourse" class="course-stats">
        <span><FileTextOutlined /> {{ materials.length }} 本教材</span>
      </div>
    </div>

    <!-- 无课程 -->
    <div v-if="!selectedCourseId && !coursesLoading" class="empty-state">
      <BookOutlined style="font-size: 56px; color: #d9d9d9; margin-bottom: 16px;" />
      <h3>尚未创建课程</h3>
      <p>创建课程后即可上传教材、管理知识点</p>
      <a-button type="primary" @click="handleCreateCourse">
        <PlusOutlined /> 创建课程
      </a-button>
    </div>

    <template v-if="selectedCourseId">
      <!-- ═══════ 上传 ═══════ -->
      <a-upload-dragger
        :action="`/api/knowledge/upload?course_id=${selectedCourseId}`"
        :file-list="fileList"
        :show-upload-list="false"
        :before-upload="beforeUpload"
        :headers="getUploadHeaders()"
        name="file"
        @change="handleUploadChange"
        class="upload-dragger"
      >
        <p class="upload-icon"><InboxOutlined style="font-size: 44px; color: #4f6ef6;" /></p>
        <p class="upload-text">拖拽文件到此处，或 <strong>点击选择</strong></p>
        <p class="upload-hint">支持 PDF、PPT、DOCX 格式</p>
      </a-upload-dragger>

      <!-- ═══════ 搜索 + 刷新 ═══════ -->
      <div class="toolbar">
        <a-input-search
          v-model:value="searchQuery"
          placeholder="搜索课程内容..."
          :loading="searching"
          @search="handleSearch"
          style="max-width: 400px;"
        />
        <a-button @click="fetchMaterials" :loading="materialsLoading">
          <ReloadOutlined /> 刷新
        </a-button>
        <a-button v-if="selectedCourseId" @click="handleExtractPoints" :loading="pointsLoading">
          <ApartmentOutlined /> 提取知识点
        </a-button>
      </div>

      <!-- 搜索结果 -->
      <div v-if="searchResults.length > 0" class="search-results">
        <h4>搜索结果（{{ searchResults.length }} 条）</h4>
        <div v-for="r in searchResults" :key="r.chunk_id" class="search-item">
          <div class="search-meta">
            <FileTextOutlined /> {{ r.material_name }}
            <span v-if="r.page_range">· 第{{ r.page_range }}页</span>
            <a-tag size="small" color="blue" style="margin-left: 8px;">相似度 {{ (r.score * 100).toFixed(0) }}%</a-tag>
          </div>
          <div class="search-content" v-html="r.content" />
        </div>
      </div>

      <!-- 教材列表 -->
      <div class="materials-section">
        <h4>教材列表</h4>
        <div v-if="materials.length === 0 && !materialsLoading" class="materials-empty">
          <InboxOutlined style="font-size: 36px; color: #d9d9d9; margin-bottom: 8px;" />
          <span>暂无教材，请上传文件</span>
        </div>
        <div class="materials-grid">
          <div v-for="m in materials" :key="m.id" class="material-card">
            <div class="material-icon">
              <FileTextOutlined />
            </div>
            <div class="material-info">
              <span class="material-name">{{ m.file_name }}</span>
              <span class="material-meta">
                {{ (m.file_size / 1024).toFixed(0) }} KB · {{ m.uploaded_at ? new Date(m.uploaded_at).toLocaleDateString() : '' }}
              </span>
            </div>
            <a-tag
              :color="m.status === 'completed' ? 'success' : m.status === 'failed' ? 'error' : 'processing'"
              size="small"
            >
              {{ { uploaded: '已上传', parsing: '解析中', completed: '已完成', failed: '失败' }[m.status] || m.status }}
            </a-tag>
            <a-button type="text" danger size="small" @click="handleDeleteMaterial(m)">
              <DeleteOutlined />
            </a-button>
          </div>
        </div>
      </div>

      <!-- ═══════ 知识点区：目录树 + 详情 ═══════ -->
      <div class="kp-section">
        <h4><ApartmentOutlined style="margin-right:6px;color:#8b5cf6;" />知识点结构</h4>

        <div class="kp-layout">
          <!-- 左侧：目录树 -->
          <div class="kp-tree">
            <div v-if="pointsLoading" style="text-align:center;padding:32px 0;"><a-spin /></div>
            <div v-else-if="knowledgeChapters.length === 0" class="kp-empty">
              <ApartmentOutlined style="font-size: 28px; color: #d9d9d9; margin-bottom: 6px;" />
              <span>上传教材后自动提取</span>
            </div>
            <div v-else v-for="ch in knowledgeChapters" :key="ch.chapter" class="kp-chapter">
              <div class="kp-chapter-title">📁 {{ ch.chapter }}</div>
              <div
                v-for="pt in ch.points"
                :key="pt.id"
                class="kp-point"
                :class="{ active: selectedPoint?.id === pt.id }"
                @click="selectPoint(pt.id)"
              >
                <span class="kp-point-name">📖 {{ pt.name }}</span>
                <a-tag v-if="pt.category" :color="(
                  {concept:'#4f6ef6',technique:'#14b8a6',algorithm:'#8b5cf6',theory:'#f59e0b',tool:'#22c55e'}[pt.category]
                )" size="small">{{ {concept:'概念',technique:'技术',algorithm:'算法',theory:'理论',tool:'工具'}[pt.category] || pt.category }}</a-tag>
              </div>
            </div>
          </div>

          <!-- 右侧：详情 -->
          <div class="kp-detail">
            <div v-if="!selectedPoint" class="kp-detail-empty">
              <ApartmentOutlined style="font-size: 32px; color: #d9d9d9; margin-bottom: 8px;" />
              <span>点击左侧知识点查看详情</span>
            </div>
            <div v-else class="kp-detail-body">
              <div class="kp-detail-header">
                <h4>📖 {{ selectedPoint.name }}</h4>
                <a-tag v-if="selectedPoint.category" :color="(
                  {concept:'blue',technique:'cyan',algorithm:'purple',theory:'orange',tool:'green'}[selectedPoint.category]
                )">{{ {concept:'概念',technique:'技术',algorithm:'算法',theory:'理论',tool:'工具'}[selectedPoint.category] || selectedPoint.category }}</a-tag>
                <a-button
                  v-if="selectedPoint.neo4j_node_id"
                  type="link"
                  size="small"
                  @click="router.push('/knowledge-graph')"
                  style="padding:0;margin-left:8px;"
                >
                  <ApartmentOutlined /> 在图谱中查看
                </a-button>
              </div>
              <div class="kp-detail-source">
                <FileTextOutlined /> {{ selectedPoint.material_name }}
                <span v-if="selectedPoint.page_range"> · {{ selectedPoint.page_range }}</span>
              </div>

              <div class="kp-detail-summary" v-if="selectedPoint.summary">
                <h5>内容摘要</h5>
                <div class="kp-summary-text">{{ selectedPoint.summary }}</div>
              </div>

              <div class="kp-detail-concepts" v-if="selectedPoint.key_concepts?.length">
                <h5>关键概念</h5>
                <a-tag v-for="(c, i) in selectedPoint.key_concepts" :key="i" color="blue" style="margin:2px;">{{ c }}</a-tag>
              </div>

              <div class="kp-detail-prereqs" v-if="selectedPoint.prerequisites?.length">
                <h5>前置知识</h5>
                <a-tag v-for="(p, i) in selectedPoint.prerequisites" :key="i" color="warning" style="margin:2px;">{{ p }}</a-tag>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- ═══════ 学习资源区：Master-Detail ═══════ -->
      <div class="resources-section">
        <h4>
          <ExperimentOutlined style="margin-right: 6px; color: #2d8c5e;" />学习资源
          <span v-if="resourcesTotal" class="resource-count">（共 {{ resourcesTotal }} 条）</span>
        </h4>
        <div class="resources-layout">
          <!-- 左侧：卡片网格 -->
          <div class="resources-left">
            <ResourceCardGrid
              :items="resources"
              :loading="resourcesLoading"
              :total="resourcesTotal"
              :page="resourcesPage"
              :page-size="resourcesPageSize"
              :selected-id="selectedResource?.id ?? null"
              @view="viewResource"
              @page-change="handleResourcePageChange"
            />
          </div>
          <!-- 右侧：持久化详情面板 -->
          <div class="resources-right">
            <div v-if="!selectedResource" class="rd-empty">
              <ApartmentOutlined style="font-size: 40px; color: #d9d9d9; margin-bottom: 12px;" />
              <span>点击左侧资源卡片查看详情</span>
            </div>
            <div v-else class="rd-body">
              <!-- 预览区 -->
              <div class="rd-preview">
                <MindMapViewer
                  v-if="selectedResource.resource_type === 'mindmap'"
                  :content="selectedResource.content || ''"
                />
                <QuizViewer
                  v-else-if="selectedResource.resource_type === 'quiz'"
                  :content="selectedResource.content || ''"
                />
                <div v-else-if="selectedResource.resource_type === 'code'" class="rd-code-block">
                  <pre><code>{{ selectedResource.content }}</code></pre>
                </div>
                <div v-else-if="selectedResource.resource_type === 'video'" class="rd-video-placeholder">
                  <PlayCircleOutlined style="font-size: 40px; color: #4a8c8c;" />
                  <p>视频脚本已生成</p>
                  <div class="rd-video-script">{{ selectedResource.content }}</div>
                </div>
                <div v-else class="rd-markdown-body" v-html="renderMarkdown(selectedResource.content || '')" />
              </div>

              <!-- 基础信息 -->
              <div class="rd-info">
                <div class="rd-info-title">{{ selectedResource.title }}</div>
                <div class="rd-info-kp">
                  关联知识点：{{ selectedResource.knowledge_point_name }}
                </div>
                <div class="rd-info-tags">
                  <span class="rd-diff-dot" :style="{ background: getDifficultyInfo(selectedResource.difficulty).color }" />
                  <span class="rd-diff-label">{{ getDifficultyInfo(selectedResource.difficulty).label }}</span>
                  <span class="rd-dot-sep">·</span>
                  <span class="rd-source">由 {{ AGENT_NAME_MAP[selectedResource.resource_type] || selectedResource.source_model }} 生成</span>
                </div>
              </div>

              <!-- 内容描述 -->
              <div class="rd-desc">
                <p>{{ getContentExcerpt(selectedResource.content) }}</p>
              </div>

              <!-- 生成时间 -->
              <div class="rd-time">
                {{ selectedResource.created_at
                  ? new Date(selectedResource.created_at).toLocaleString("zh-CN")
                  : "" }}
              </div>

              <!-- 操作按钮 -->
              <div class="rd-actions">
                <button class="rd-btn-outline" @click="selectedResource = null">
                  <StarOutlined /> 标记完成
                </button>
                <button class="rd-btn-primary" @click="handleStartStudy(selectedResource)">
                  开始学习
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
/* ═══════════════════════════════════════════
   KnowledgeView — 学术温润风格
   ═══════════════════════════════════════════ */
.knowledge-root { margin:0; padding:0 24px 40px; }

/* ── 共享：区块标题 ── */
.section-title {
  font-size:15px; font-weight:700; color:#2c2416;
  margin:0 0 14px; display:flex; align-items:center; gap:8px;
}

/* ═══════ 1. 课程栏 ═══════ */
.course-bar {
  display:flex; justify-content:space-between; align-items:center;
  margin-bottom:22px; padding:18px 22px;
  background:#fffdf9; border:1px solid #e8e0d5; border-radius:14px;
  box-shadow:0 1px 4px rgba(44,36,22,.03);
}
.course-left { display:flex; align-items:center; gap:10px; }
.course-stats { font-size:13px; color:#9b8c78; }

/* ── 课程下拉框 ── */
.course-bar :deep(.ant-select) { min-width:220px; }
.course-bar :deep(.ant-select-selector) {
  background:#fff !important; border-color:#e8e0d5 !important; border-radius:10px !important;
  color:#2c2416 !important; font-weight:600;
}
.course-bar :deep(.ant-btn) { border-radius:8px; }

/* ═══════ 2. 空状态 ═══════ */
.empty-state {
  text-align:center; padding:100px 24px; color:#9b8c78;
}
.empty-state h3 { margin:0 0 8px; font-size:18px; color:#6b5e4a; }
.empty-state p { margin:0 0 20px; font-size:14px; }

/* ═══════ 3. 上传区 ═══════ */
.upload-dragger {
  border-radius:14px !important; margin-bottom:22px;
}
.upload-dragger :deep(.ant-upload-drag) {
  background:#fffdf9 !important; border:2px dashed #e8e0d5 !important; border-radius:14px !important;
}
.upload-dragger :deep(.ant-upload-drag:hover) { border-color:#b8a890 !important; }
.upload-icon { margin-bottom:6px; }
.upload-text { font-size:15px; color:#6b5e4a; margin:0 0 4px; }
.upload-text strong { color:#4a6fa5; font-weight:700; }
.upload-hint { font-size:12px; color:#b8a890; margin:0; }

/* ═══════ 4. 工具栏 ═══════ */
.toolbar {
  display:flex; justify-content:space-between; align-items:center;
  margin-bottom:18px; gap:12px;
}
.toolbar :deep(.ant-input-search) { max-width:420px; }
.toolbar :deep(.ant-input) {
  background:#fff; border-color:#e8e0d5; border-radius:10px; color:#2c2416;
}
.toolbar :deep(.ant-btn) { border-radius:8px; }

/* ═══════ 5. 搜索结果 ═══════ */
.search-results { margin-bottom:22px; }
.search-results h4 { margin-bottom:12px; font-size:14px; color:#2c2416; }
.search-item {
  background:#fffdf9; border:1px solid #e8e0d5; border-radius:10px;
  padding:14px 16px; margin-bottom:8px;
}
.search-meta { font-size:12px; color:#9b8c78; margin-bottom:6px; }
.search-content { font-size:13px; color:#6b5e4a; line-height:1.7; }
.search-content :deep(mark) { background:#f5ecd7; padding:1px 4px; border-radius:2px; }

/* ═══════ 6. 教材列表 ═══════ */
.materials-section { margin-bottom:26px; }
.materials-section h4 {
  font-size:15px; font-weight:700; color:#2c2416; margin:0 0 14px;
}
.materials-empty { text-align:center; padding:40px; color:#b8a890; font-size:13px; }
.materials-grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(300px,1fr)); gap:12px; }
.material-card {
  display:flex; align-items:center; gap:14px;
  background:#fffdf9; border:1px solid #e8e0d5; border-radius:12px;
  padding:16px 18px; transition:all .2s;
}
.material-card:hover { box-shadow:0 4px 16px rgba(44,36,22,.05); transform:translateY(-1px); }
.material-icon {
  width:42px; height:42px; border-radius:10px;
  background:#f0ebe0; color:#6b5e4a;
  display:flex; align-items:center; justify-content:center; font-size:18px; flex-shrink:0;
}
.material-info { flex:1; min-width:0; }
.material-name {
  display:block; font-size:14px; font-weight:600; color:#2c2416;
  overflow:hidden; text-overflow:ellipsis; white-space:nowrap;
}
.material-meta { font-size:12px; color:#9b8c78; }
/* 状态圆点替换标签 */
.material-card :deep(.ant-tag) {
  background:transparent !important; border:none !important;
  font-size:11px; padding:0;
}

/* ═══════ 7. 知识点区 ═══════ */
.kp-section { margin-top:4px; }
.kp-section > h4 { font-size:15px; font-weight:700; color:#2c2416; margin:0 0 14px; }
.kp-layout { display:grid; grid-template-columns:300px 1fr; gap:18px; min-height:300px; }

.kp-tree {
  background:#fffdf9; border:1px solid #e8e0d5; border-radius:14px;
  padding:14px; overflow-y:auto; max-height:500px;
}
.kp-empty { text-align:center; padding:40px 16px; color:#b8a890; font-size:13px; }
.kp-chapter { margin-bottom:8px; }
.kp-chapter-title { font-size:13px; font-weight:600; color:#6b5e4a; padding:6px 10px; }
.kp-point {
  display:flex; align-items:center; gap:8px; padding:9px 14px 9px 18px;
  border-radius:8px; cursor:pointer; transition:all .2s;
}
.kp-point:hover { background:#f8f5f0; }
.kp-point.active { background:#f0ebe0; }
.kp-point-name { flex:1; font-size:13px; color:#2c2416; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }

.kp-detail {
  background:#fffdf9; border:1px solid #e8e0d5; border-radius:14px; padding:22px;
}
.kp-detail-empty {
  display:flex; flex-direction:column; align-items:center; justify-content:center;
  min-height:300px; color:#b8a890; font-size:13px;
}
.kp-detail-header { display:flex; align-items:center; gap:10px; margin-bottom:10px; }
.kp-detail-header h4 { margin:0; font-size:17px; color:#2c2416; }
.kp-detail-source { font-size:12px; color:#9b8c78; margin-bottom:18px; }
.kp-detail-summary h5, .kp-detail-concepts h5, .kp-detail-prereqs h5 {
  font-size:13px; font-weight:600; color:#6b5e4a; margin:14px 0 6px;
}
.kp-summary-text { font-size:13.5px; color:#6b5e4a; line-height:1.85; white-space:pre-wrap; }

/* ═══════ 8. 资源区：Master-Detail ═══════ */
.resources-section {
  margin-top:34px; padding-top:26px;
  border-top:1px solid #e8e0d5;
}
.resources-section > h4 {
  margin-bottom:22px; display:flex; align-items:baseline;
  font-size:16px; font-weight:700; color:#2c2416;
}
.resource-count { font-size:13px; font-weight:400; color:#b8a890; margin-left:8px; }

.resources-layout { display:flex; gap:24px; min-height:500px; }
.resources-left { flex:1; min-width:0; }

.resources-right {
  width:340px; flex-shrink:0;
  background:#fffdf9; border:1px solid #e8e0d5; border-radius:14px;
  box-shadow:0 2px 16px rgba(44,36,22,.04);
  overflow-y:auto;
}
.rd-empty {
  display:flex; flex-direction:column; align-items:center; justify-content:center;
  min-height:440px; color:#b8a890; font-size:13px;
}

.rd-body { padding:24px; }
.rd-preview {
  background:#fff; border:1px solid #e8e0d5; border-radius:12px;
  padding:20px; max-height:320px; overflow-y:auto; margin-bottom:22px;
}

.rd-code-block {
  background:#2c2416; color:#d4c8b0; border-radius:8px; padding:14px;
  overflow:auto; max-height:300px;
  font-family:"SF Mono",Consolas,monospace; font-size:13px; line-height:1.6;
}
.rd-code-block pre { margin:0; white-space:pre-wrap; word-break:break-word; }

.rd-video-placeholder { text-align:center; padding:20px 12px; }
.rd-video-placeholder p { margin:10px 0 8px; color:#9b8c78; font-size:13px; }
.rd-video-script {
  font-size:13px; color:#6b5e4a; line-height:1.8; text-align:left;
  max-height:200px; overflow-y:auto; white-space:pre-wrap;
}

.rd-markdown-body { max-height:300px; overflow-y:auto; line-height:1.8; }
.rd-markdown-body :deep(h1),.rd-markdown-body :deep(h2),.rd-markdown-body :deep(h3) { margin-top:14px; margin-bottom:8px; }
.rd-markdown-body :deep(pre) {
  background:#2c2416; color:#d4c8b0; border-radius:8px;
  padding:12px 14px; overflow:auto; font-size:13px; line-height:1.5;
}
.rd-markdown-body :deep(code) { font-family:"SF Mono",Consolas,monospace; font-size:12px; background:#f0ebe0; padding:2px 5px; border-radius:3px; }
.rd-markdown-body :deep(pre code) { background:transparent; padding:0; }

/* 面板信息块 */
.rd-info { margin-bottom:18px; }
.rd-info-title { font-size:17px; font-weight:700; color:#2c2416; line-height:1.45; margin-bottom:10px; }
.rd-info-kp { font-size:12px; color:#9b8c78; margin-bottom:10px; }
.rd-info-tags { display:flex; align-items:center; gap:6px; flex-wrap:wrap; background:#f8f5f0; padding:8px 12px; border-radius:8px; }
.rd-diff-dot { width:8px; height:8px; border-radius:50%; flex-shrink:0; }
.rd-diff-label { font-size:12px; color:#6b5e4a; }
.rd-dot-sep { color:#d9d0c0; margin:0 2px; }
.rd-source { font-size:12px; color:#9b8c78; }

.rd-desc { margin-bottom:14px; }
.rd-desc p { font-size:13px; color:#6b5e4a; line-height:1.85; margin:0; }

.rd-time { font-size:12px; color:#b8a890; margin-bottom:22px; }

.rd-actions { display:flex; gap:10px; }
.rd-btn-outline {
  flex:1; padding:10px 0; border:1px solid #d9d0c0; border-radius:10px;
  background:#fff; color:#6b5e4a; font-size:13px; cursor:pointer;
  display:inline-flex; align-items:center; justify-content:center; gap:6px; transition:all .2s;
}
.rd-btn-outline:hover { border-color:#4a6fa5; color:#4a6fa5; background:#faf7f2; }
.rd-btn-primary {
  flex:1; padding:10px 0; border:none; border-radius:10px;
  background:#4a6fa5; color:#fff; font-size:13px; font-weight:600; cursor:pointer;
  display:inline-flex; align-items:center; justify-content:center; gap:6px; transition:all .2s;
}
.rd-btn-primary:hover { background:#3d5e91; }
</style>
