<script setup lang="ts">
import { ref, onMounted, watch } from "vue";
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
} from "@ant-design/icons-vue";
import { getToken } from "@/utils/token";
import { listCourses, createCourse, deleteCourse, type CourseItem } from "@/api/courses";
import {
  uploadMaterial, listMaterials, searchKnowledge,
  listKnowledgePoints, getKnowledgePoint, deleteMaterial,
  type MaterialItem, type ChunkResult,
  type KnowledgeChapter, type KnowledgePoint, type KnowledgePointDetail,
} from "@/api/knowledge";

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
    </template>
  </div>
</template>

<style scoped>
.knowledge-root {
  max-width: var(--space-content-max-width);
  margin: 0 auto;
}

/* 课程栏 */
.course-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
  padding: 16px 20px;
  background: var(--color-bg-card);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-xs);
}

.course-left {
  display: flex;
  align-items: center;
  gap: 8px;
}

.course-stats {
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}

/* 空状态 */
.empty-state {
  text-align: center;
  padding: 80px 24px;
  color: var(--color-text-muted);
}

.empty-state h3 {
  margin: 0 0 8px 0;
}

.empty-state p {
  margin: 0 0 20px 0;
}

/* 上传 */
.upload-dragger {
  border-radius: var(--radius-lg) !important;
  margin-bottom: 20px;
}

.upload-icon {
  margin-bottom: 8px;
}

.upload-text {
  font-size: var(--text-lg);
  color: var(--color-text-secondary);
  margin: 0 0 4px 0;
}

.upload-text strong {
  color: var(--color-primary-500);
}

.upload-hint {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  margin: 0;
}

/* 工具栏 */
.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

/* 搜索 */
.search-results {
  margin-bottom: 20px;
}

.search-results h4 {
  margin-bottom: 12px;
}

.search-item {
  background: var(--color-bg-card);
  border-radius: var(--radius-sm);
  padding: 14px 16px;
  margin-bottom: 8px;
  box-shadow: var(--shadow-xs);
}

.search-meta {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  margin-bottom: 6px;
}

.search-content {
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  line-height: 1.7;
}

.search-content :deep(mark) {
  background: #fff3cd;
  padding: 1px 4px;
  border-radius: 2px;
}

/* 教材列表 */
.materials-section {
  margin-bottom: 24px;
}

.materials-section h4 {
  margin-bottom: 12px;
}

.materials-empty {
  text-align: center;
  padding: 40px;
  color: var(--color-text-muted);
  font-size: var(--text-sm);
}

.materials-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 12px;
}

.material-card {
  display: flex;
  align-items: center;
  gap: 12px;
  background: var(--color-bg-card);
  border-radius: var(--radius-sm);
  padding: 14px 16px;
  box-shadow: var(--shadow-xs);
  transition: all var(--transition-fast);
}

.material-card:hover {
  box-shadow: var(--shadow-sm);
}

.material-icon {
  width: 40px;
  height: 40px;
  border-radius: var(--radius-sm);
  background: var(--color-primary-50);
  color: var(--color-primary-500);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 18px;
  flex-shrink: 0;
}

.material-info {
  flex: 1;
  min-width: 0;
}

.material-name {
  display: block;
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.material-meta {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

/* ═══════ 知识点 ═══════ */
.kp-section {
  margin-top: 4px;
}

.kp-section > h4 {
  margin-bottom: 12px;
}

.kp-layout {
  display: grid;
  grid-template-columns: 300px 1fr;
  gap: 16px;
  min-height: 300px;
}

/* 左侧树 */
.kp-tree {
  background: var(--color-bg-card);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-xs);
  padding: 12px;
  overflow-y: auto;
  max-height: 500px;
}

.kp-empty {
  text-align: center;
  padding: 40px 16px;
  color: var(--color-text-muted);
  font-size: var(--text-sm);
}

.kp-chapter {
  margin-bottom: 8px;
}

.kp-chapter-title {
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--color-text-primary);
  padding: 6px 8px;
}

.kp-point {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px 8px 20px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: all var(--transition-fast);
}

.kp-point:hover {
  background: var(--color-bg-hover);
}

.kp-point.active {
  background: var(--color-primary-50);
}

.kp-point-name {
  flex: 1;
  font-size: var(--text-sm);
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 右侧详情 */
.kp-detail {
  background: var(--color-bg-card);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-xs);
  padding: var(--space-card-padding);
}

.kp-detail-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-height: 300px;
  color: var(--color-text-muted);
  font-size: var(--text-sm);
}

.kp-detail-header {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 8px;
}

.kp-detail-header h4 {
  margin: 0;
  font-size: var(--text-lg);
}

.kp-detail-source {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  margin-bottom: 16px;
}

.kp-detail-summary h5,
.kp-detail-concepts h5,
.kp-detail-prereqs h5 {
  font-size: var(--text-sm);
  margin: 12px 0 6px;
}

.kp-summary-text {
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  line-height: 1.8;
  white-space: pre-wrap;
}
</style>
