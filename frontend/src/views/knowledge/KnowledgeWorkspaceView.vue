<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { Modal } from "ant-design-vue";
import type { UploadChangeParam, UploadFile } from "ant-design-vue";
import {
  ApartmentOutlined,
  ArrowRightOutlined,
  BookOutlined,
  BuildOutlined,
  CheckCircleFilled,
  CloudUploadOutlined,
  DeleteOutlined,
  ExperimentOutlined,
  EyeInvisibleOutlined,
  FileTextOutlined,
  FolderOpenOutlined,
  ReloadOutlined,
  RocketOutlined,
  SearchOutlined,
  StarOutlined,
  SwapOutlined,
} from "@ant-design/icons-vue";
import { getToken } from "@/utils/token";
import {
  getCourseReadiness,
  publishCourse,
  unpublishCourse,
  type CourseItem,
  type CourseReadiness,
} from "@/api/courses";
import {
  deleteMaterial,
  getKnowledgePoint,
  listKnowledgePoints,
  listMaterials,
  searchKnowledge,
  type ChunkResult,
  type KnowledgeChapter,
  type KnowledgePointDetail,
  type MaterialItem,
} from "@/api/knowledge";
import { buildGraph } from "@/api/knowledgeGraph";
import { listResources, type ResourceItem } from "@/api/resource";
import {
  canEditCourseContent,
  canPublishCourse,
  describeReadinessMissing,
  isCoursePublished,
} from "@/lib/courseAccess";
import { formatCourseStatus } from "@/lib/coursePresentation";
import { useCourseStore } from "@/stores/course";
import { notifyError, notifySuccess } from "@/utils/notify";
import { renderMarkdown } from "@/utils/markdown";
import { getResourceVideoUrl } from "@/utils/resourceMedia";
import MindMapViewer from "@/components/resource/MindMapViewer.vue";
import QuizViewer from "@/components/resource/QuizViewer.vue";
import type { ApiResponse } from "@/types/auth";

type WorkspaceView = "materials" | "knowledge" | "resources";

interface UploadResponsePayload {
  code?: number;
  message?: string;
}

const router = useRouter();
const courseStore = useCourseStore();

const activeView = ref<WorkspaceView>("materials");
const materials = ref<MaterialItem[]>([]);
const materialsLoading = ref(false);
const loadError = ref("");
const fileList = ref<UploadFile[]>([]);
const uploading = ref(false);
const knowledgeChapters = ref<KnowledgeChapter[]>([]);
const selectedPoint = ref<KnowledgePointDetail | null>(null);
const pointsLoading = ref(false);
const searchQuery = ref("");
const searching = ref(false);
const searchResults = ref<ChunkResult[]>([]);
const resources = ref<ResourceItem[]>([]);
const resourcesTotal = ref(0);
const resourcesPage = ref(1);
const resourcesPageSize = 12;
const resourcesLoading = ref(false);
const selectedResource = ref<ResourceItem | null>(null);
const rebuilding = ref(false);
const publishChecking = ref(false);
const unpublishing = ref(false);
const publishBlockedOpen = ref(false);
const publishMissing = ref<string[]>([]);
const readinessInfo = ref<CourseReadiness | null>(null);
/** 已加载数据对应的课程 id，避免重复请求 */
const loadedCourseId = ref(0);

const activeCourse = computed(() => courseStore.activeCourse);
const canManage = computed(() => canEditCourseContent(courseStore.activeCourse));
const statusLabel = computed(() => formatCourseStatus(courseStore.activeCourse?.status ?? ""));
const isPublished = computed(() => isCoursePublished(courseStore.activeCourse));
const canPublish = computed(() => canPublishCourse(courseStore.activeCourse));
const missingLabels = computed(() => describeReadinessMissing(publishMissing.value));
const uploadAction = computed(() => `/api/knowledge/upload?course_id=${courseStore.activeCourseId}`);
const knowledgePointCount = computed(() =>
  knowledgeChapters.value.reduce((sum, chapter) => sum + chapter.points.length, 0)
);
const completedMaterialCount = computed(() =>
  materials.value.filter(material => material.status === "completed").length
);
const workspaceTabs = computed(() => [
  { key: "materials" as const, label: "资料中心", desc: canManage.value ? "导入与管理课程资料" : "浏览课程资料", count: materials.value.length, icon: FolderOpenOutlined },
  { key: "knowledge" as const, label: "知识结构", desc: "浏览课程知识脉络", count: knowledgePointCount.value, icon: ApartmentOutlined },
  { key: "resources" as const, label: "学习资源", desc: "使用生成式学习内容", count: resourcesTotal.value, icon: ExperimentOutlined },
]);

const resourceTypeMap: Record<string, { label: string; tone: string }> = {
  doc: { label: "文档", tone: "blue" },
  mindmap: { label: "思维导图", tone: "green" },
  quiz: { label: "练习题", tone: "purple" },
  code: { label: "代码", tone: "orange" },
  video: { label: "视频", tone: "cyan" },
};
const difficultyMap: Record<string, string> = { easy: "简单", medium: "中等", hard: "困难" };
const agentMap: Record<string, string> = {
  doc: "文档 Agent",
  mindmap: "思维导图 Agent",
  quiz: "题库 Agent",
  code: "代码 Agent",
  video: "视频 Agent",
};
const materialStatusMap: Record<string, { label: string; tone: string }> = {
  uploaded: { label: "等待解析", tone: "waiting" },
  parsing: { label: "解析中", tone: "processing" },
  completed: { label: "已就绪", tone: "success" },
  failed: { label: "解析失败", tone: "error" },
};

function getResourceType(type: string) {
  return resourceTypeMap[type] || { label: type || "资源", tone: "blue" };
}
function getMaterialStatus(status: string) {
  return materialStatusMap[status] || { label: status, tone: "waiting" };
}
function formatFileSize(bytes: number) {
  return bytes >= 1024 * 1024
    ? `${(bytes / 1024 / 1024).toFixed(1)} MB`
    : `${Math.max(1, Math.round(bytes / 1024))} KB`;
}
function getContentExcerpt(content: string | null) {
  return content?.replace(/[#*`>\[\]!\-|]/g, "").slice(0, 180) || "暂无内容描述";
}
function getUploadHeaders() {
  return { Authorization: `Bearer ${getToken()}` };
}

async function fetchMaterials() {
  const courseId = courseStore.activeCourseId;
  if (!courseId) return;
  materialsLoading.value = true;
  try {
    const { data } = await listMaterials(courseId);
    if (data.code === 0) materials.value = data.data || [];
  } catch (e) {
    console.warn("[knowledgeWorkspace] fetchMaterials failed", e);
    loadError.value = "教材加载失败，请稍后重试。";
  } finally {
    materialsLoading.value = false;
  }
}
async function fetchKnowledgePoints() {
  const courseId = courseStore.activeCourseId;
  if (!courseId) return;
  pointsLoading.value = true;
  try {
    const { data } = await listKnowledgePoints(courseId);
    if (data.code === 0) {
      knowledgeChapters.value = data.data || [];
      const first = knowledgeChapters.value.flatMap(chapter => chapter.points)[0];
      if (first) await selectPoint(first.id);
      else selectedPoint.value = null;
    }
  } catch (e) {
    console.warn("[knowledgeWorkspace] fetchKnowledgePoints failed", e);
    loadError.value = "知识点加载失败，请稍后重试。";
  } finally {
    pointsLoading.value = false;
  }
}
async function fetchResources() {
  const courseId = courseStore.activeCourseId;
  if (!courseId) return;
  resourcesLoading.value = true;
  try {
    const { data } = await listResources(courseId, resourcesPage.value, resourcesPageSize);
    if (data.code === 0 && data.data) {
      resources.value = data.data.items;
      resourcesTotal.value = data.data.total;
      selectedResource.value = data.data.items.find(item => item.id === selectedResource.value?.id) || data.data.items[0] || null;
    }
  } catch (e) {
    console.warn("[knowledgeWorkspace] fetchResources failed", e);
    loadError.value = "学习资源加载失败，请稍后重试。";
  } finally {
    resourcesLoading.value = false;
  }
}
async function selectPoint(pointId: number) {
  try {
    const { data } = await getKnowledgePoint(pointId);
    if (data.code === 0 && data.data) selectedPoint.value = data.data;
  } catch (e) {
    console.warn("[knowledgeWorkspace] selectPoint failed", e);
  }
}
async function handleSearch() {
  if (!searchQuery.value.trim()) return;
  searching.value = true;
  try {
    const { data } = await searchKnowledge(searchQuery.value.trim(), courseStore.activeCourseId || undefined);
    if (data.code === 0) searchResults.value = data.data || [];
  } catch (e) {
    console.warn("[knowledgeWorkspace] handleSearch failed", e);
  } finally {
    searching.value = false;
  }
}
async function handleExtractPoints() {
  const courseId = courseStore.activeCourseId;
  if (!courseId) return;
  pointsLoading.value = true;
  try {
    const { default: client } = await import("@/api/client");
    const { data } = await client.post<ApiResponse<{ message?: string }>>(
      "/api/knowledge/points/extract",
      null,
      { params: { course_id: courseId } },
    );
    if (data.code !== 0) {
      throw new Error(data.message || "知识点提取失败");
    }
    notifySuccess(data.data?.message || "知识点提取完成");
    await fetchKnowledgePoints();
    activeView.value = "knowledge";
  } catch (e) {
    notifyError(e, "知识点提取失败");
  } finally {
    pointsLoading.value = false;
  }
}

/* ─── 课程生命周期：发布 / 撤回（仅创建者/管理员可见） ─── */

async function refreshReadiness() {
  const courseId = courseStore.activeCourseId;
  if (!courseId || !canManage.value) return;
  try {
    const { data } = await getCourseReadiness(courseId);
    if (data.code === 0 && data.data) readinessInfo.value = data.data;
  } catch (e) {
    console.warn("[knowledgeWorkspace] refreshReadiness failed", e);
  }
}

/** 用生命周期接口返回的最新课程数据刷新课程 store，保持 activeCourse 实时 */
function applyCourseMutationResult(updatedCourse?: CourseItem, status?: string) {
  const courseId = courseStore.activeCourseId;
  courseStore.courses = courseStore.courses.map(course => {
    if (updatedCourse && course.id === updatedCourse.id) return updatedCourse;
    if (course.id === courseId && status) return { ...course, status };
    return course;
  });
}

async function handlePublish() {
  const courseId = courseStore.activeCourseId;
  if (!courseId) return;
  publishChecking.value = true;
  try {
    const { data } = await getCourseReadiness(courseId);
    if (data.code !== 0 || !data.data) {
      throw new Error(data.message || "发布就绪检查失败");
    }
    readinessInfo.value = data.data;
    if (!data.data.ready) {
      publishMissing.value = data.data.missing;
      publishBlockedOpen.value = true;
      return;
    }
    const res = await publishCourse(courseId);
    if (res.data.code !== 0) {
      throw new Error(res.data.message || "发布失败");
    }
    applyCourseMutationResult(res.data.data?.course, res.data.data?.status);
    notifySuccess("课程已发布，社区学员可以发现它了");
    await refreshReadiness();
  } catch (e) {
    notifyError(e, "发布失败，请稍后重试");
  } finally {
    publishChecking.value = false;
  }
}

function handleUnpublish() {
  const courseId = courseStore.activeCourseId;
  if (!courseId) return;
  Modal.confirm({
    title: "撤回发布",
    content: "撤回后课程将变为私有草稿，不再出现在发现页，已选课学员仍可继续学习。确定撤回吗？",
    okText: "撤回",
    cancelText: "取消",
    onOk: async () => {
      unpublishing.value = true;
      try {
        const res = await unpublishCourse(courseId);
        if (res.data.code !== 0) {
          throw new Error(res.data.message || "撤回失败");
        }
        applyCourseMutationResult(res.data.data?.course, res.data.data?.status);
        notifySuccess("课程已撤回");
        await refreshReadiness();
      } catch (e) {
        notifyError(e, "撤回失败，请稍后重试");
      } finally {
        unpublishing.value = false;
      }
    },
  });
}

/* ─── 知识图谱：重建（仅创建者/管理员可见） ─── */

function handleRebuildGraph() {
  const courseId = courseStore.activeCourseId;
  if (!courseId) return;
  Modal.confirm({
    title: "重建知识图谱",
    content: "将依据当前知识点重新构建图谱，现有图谱会被替换。确定重建吗？",
    okText: "重建",
    cancelText: "取消",
    onOk: async () => {
      rebuilding.value = true;
      try {
        const res = await buildGraph(courseId);
        if (res.data.code !== 0) {
          throw new Error(res.data.message || "图谱重建失败");
        }
        notifySuccess("图谱重建已启动，稍后可在图谱页查看进度");
      } catch (e) {
        notifyError(e, "图谱重建失败，请稍后重试");
      } finally {
        rebuilding.value = false;
      }
    },
  });
}

/* ─── 资料管理（仅创建者/管理员可见） ─── */

function handleDeleteMaterial(material: MaterialItem) {
  Modal.confirm({
    title: "删除资料",
    content: `确定删除「${material.file_name}」吗？`,
    okText: "删除",
    okType: "danger",
    cancelText: "取消",
    onOk: async () => {
      try {
        const res = await deleteMaterial(material.id);
        if (res.data.code !== 0) {
          throw new Error(res.data.message || "删除资料失败");
        }
        await Promise.all([fetchMaterials(), fetchKnowledgePoints()]);
      } catch (e) {
        notifyError(e, "删除资料失败");
      }
    },
  });
}
function beforeUpload(file: File) {
  const extension = file.name.split(".").pop()?.toLowerCase() || "";
  if (!["pdf", "ppt", "pptx", "docx"].includes(extension)) {
    notifyError(new Error("仅支持 PDF、PPT、PPTX、DOCX 文件"));
    return false;
  }
  return true;
}
function handleUploadChange(info: UploadChangeParam) {
  uploading.value = info.file.status === "uploading";
  if (info.file.status === "done") {
    fileList.value = [];
    const response = info.file.response as UploadResponsePayload | undefined;
    if (response?.code === 0) {
      notifySuccess(`${info.file.name} 上传成功，正在解析`);
      setTimeout(fetchMaterials, 2500);
      setTimeout(fetchMaterials, 7000);
    } else {
      notifyError(new Error(response?.message || "上传失败"));
    }
  }
  if (info.file.status === "error") notifyError(new Error("上传失败"));
}
function changeResourcePage(page: number) {
  resourcesPage.value = page;
  fetchResources();
}

/* ─── 课程上下文 ─── */

async function loadCourseData() {
  const courseId = courseStore.activeCourseId;
  if (!courseId || loadedCourseId.value === courseId) return;
  loadedCourseId.value = courseId;
  loadError.value = "";
  searchResults.value = [];
  selectedPoint.value = null;
  selectedResource.value = null;
  await Promise.all([fetchMaterials(), fetchKnowledgePoints(), fetchResources()]);
}

async function retryCourseData() {
  loadedCourseId.value = 0;
  await loadCourseData();
  await refreshReadiness();
}

async function handleCourseChange() {
  await loadCourseData();
  await refreshReadiness();
}

watch(() => courseStore.activeCourseId, handleCourseChange);

onMounted(async () => {
  await courseStore.fetchCourses();
  await handleCourseChange();
});
</script>

<template>
  <div class="knowledge-workspace">
    <header class="page-header">
      <div>
        <span class="eyebrow">COURSE KNOWLEDGE BASE</span>
        <h1>课程知识库</h1>
        <p>把课程资料整理成可检索、可理解、可学习的知识体系。</p>
      </div>
      <div class="header-actions">
        <button class="secondary-button" @click="router.push('/courses')"><SwapOutlined /> 课程中心</button>
        <template v-if="canManage">
          <span class="publish-status" :class="{ published: isPublished }">{{ statusLabel }}</span>
          <button v-if="canPublish" class="primary-button" :disabled="publishChecking" @click="handlePublish"><RocketOutlined /> 发布到发现</button>
          <button v-else-if="isPublished" class="secondary-button" :disabled="unpublishing" @click="handleUnpublish"><EyeInvisibleOutlined /> 撤回发布</button>
        </template>
      </div>
    </header>

    <div v-if="courseStore.loading" class="stage-loading"><a-spin /></div>

    <div v-else-if="!activeCourse" class="empty-course">
      <div><BookOutlined /></div><h2>还没有选择课程</h2>
      <p>去课程中心选课或创建课程，回来即可浏览教材与知识结构。</p>
      <button class="primary-button" @click="router.push('/courses')"><SwapOutlined /> 去课程中心</button>
    </div>

    <div v-else-if="loadError" class="empty-course">
      <div><ReloadOutlined /></div><h2>课程内容加载失败</h2>
      <p>{{ loadError }}</p>
      <button class="primary-button" @click="retryCourseData"><ReloadOutlined /> 重新加载</button>
    </div>

    <template v-else>
      <section class="course-banner">
        <div class="course-icon"><BookOutlined /></div>
        <div class="course-copy">
          <span>当前课程</span><h2>{{ activeCourse?.name }}</h2>
          <p>{{ activeCourse?.description || "从课程资料中建立一套持续生长的个人知识系统。" }}</p>
        </div>
        <div class="metrics">
          <div><strong>{{ materials.length }}</strong><span>课程资料</span></div>
          <div><strong>{{ knowledgePointCount }}</strong><span>知识点</span></div>
          <div><strong>{{ resourcesTotal }}</strong><span>学习资源</span></div>
        </div>
      </section>

      <nav class="workspace-tabs">
        <button v-for="tab in workspaceTabs" :key="tab.key" :class="{ active: activeView === tab.key }" @click="activeView = tab.key">
          <span class="tab-icon"><component :is="tab.icon" /></span>
          <span class="tab-copy"><strong>{{ tab.label }}</strong><small>{{ tab.desc }}</small></span>
          <span class="tab-count">{{ tab.count }}</span>
        </button>
      </nav>

      <section v-if="activeView === 'materials'" class="panel">
        <div class="section-header">
          <div>
            <span class="kicker">01 / SOURCE</span>
            <h2>{{ canManage ? "导入课程资料" : "课程资料" }}</h2>
            <p>{{ canManage ? "资料解析完成后，可直接提取课程知识点。" : "由课程创建者维护，解析完成后自动形成知识点。" }}</p>
          </div>
          <button class="text-button" @click="fetchMaterials"><ReloadOutlined /> 刷新状态</button>
        </div>
        <a-upload-dragger
          v-if="canManage"
          :action="uploadAction"
          :file-list="fileList"
          :show-upload-list="false"
          :before-upload="beforeUpload"
          :headers="getUploadHeaders()"
          name="file"
          class="upload-stage"
          @change="handleUploadChange"
        >
          <div class="upload-symbol"><CloudUploadOutlined /></div>
          <div class="upload-copy"><strong>{{ uploading ? "资料正在上传..." : "把课程资料放到这里" }}</strong><span>拖拽文件，或点击浏览本地文件</span></div>
          <div class="format-chips"><span>PDF</span><span>PPT</span><span>DOCX</span></div>
        </a-upload-dragger>
        <div class="list-header">
          <div><h3>资料库</h3><span>{{ materials.length }} 份资料，{{ completedMaterialCount }} 份已完成解析</span></div>
          <button v-if="canManage" class="primary-button compact" :disabled="pointsLoading" @click="handleExtractPoints"><ApartmentOutlined /> 提取知识点</button>
        </div>
        <div v-if="materialsLoading" class="loading"><a-spin /></div>
        <div v-else-if="!materials.length" class="inline-empty"><FolderOpenOutlined /><span>{{ canManage ? "暂无资料，从上方导入第一份文件。" : "课程创建者还没有导入资料。" }}</span></div>
        <div v-else class="material-list">
          <article v-for="material in materials" :key="material.id" class="material-row" :class="{ readonly: !canManage }">
            <div class="file-badge">{{ material.file_type?.replace(".", "").toUpperCase() || "DOC" }}</div>
            <div class="material-main"><strong>{{ material.file_name }}</strong><span>{{ formatFileSize(material.file_size) }} · {{ new Date(material.uploaded_at).toLocaleDateString("zh-CN") }}</span></div>
            <span class="material-status" :class="getMaterialStatus(material.status).tone"><CheckCircleFilled /> {{ getMaterialStatus(material.status).label }}</span>
            <button v-if="canManage" class="delete-button" @click="handleDeleteMaterial(material)"><DeleteOutlined /></button>
          </article>
        </div>
      </section>

      <section v-else-if="activeView === 'knowledge'" class="panel">
        <div class="section-header knowledge-header">
          <div><span class="kicker">02 / STRUCTURE</span><h2>课程知识点结构</h2></div>
          <div class="knowledge-actions">
            <div class="search-bar"><SearchOutlined /><input v-model="searchQuery" placeholder="搜索课程内容或知识点" @keyup.enter="handleSearch"><button @click="handleSearch">{{ searching ? "检索中" : "检索" }}</button></div>
            <button v-if="canManage" class="secondary-button compact" :disabled="rebuilding" @click="handleRebuildGraph"><BuildOutlined /> 重建图谱</button>
          </div>
        </div>
        <div v-if="searchResults.length" class="search-results">
          <button v-for="result in searchResults" :key="result.chunk_id">
            <strong>{{ Math.round(result.score * 100) }}%</strong>
            <span><b>{{ result.material_name }}</b><small v-html="result.content" /></span>
            <ArrowRightOutlined />
          </button>
        </div>
        <div class="knowledge-layout">
          <aside class="chapter-rail">
            <div class="rail-title"><span>课程目录</span><strong>{{ knowledgePointCount }}</strong></div>
            <div v-if="pointsLoading" class="loading"><a-spin /></div>
            <div v-else-if="!knowledgeChapters.length" class="inline-empty vertical"><ApartmentOutlined /><span>尚未提取知识点</span><button v-if="canManage" @click="handleExtractPoints">立即提取</button></div>
            <div v-else>
              <div v-for="(chapter, index) in knowledgeChapters" :key="chapter.chapter" class="chapter">
                <div class="chapter-name"><span>{{ String(index + 1).padStart(2, "0") }}</span><strong>{{ chapter.chapter }}</strong></div>
                <button v-for="point in chapter.points" :key="point.id" :class="{ active: selectedPoint?.id === point.id }" @click="selectPoint(point.id)">
                  <i /><span>{{ point.name }}</span><ArrowRightOutlined />
                </button>
              </div>
            </div>
          </aside>
          <main class="point-detail">
            <div v-if="!selectedPoint" class="inline-empty vertical"><ApartmentOutlined /><span>选择一个知识点查看详情</span></div>
            <template v-else>
              <div class="point-heading"><div><span>{{ selectedPoint.category || "知识点" }}</span><h2>{{ selectedPoint.name }}</h2></div><button v-if="selectedPoint.neo4j_node_id" class="secondary-button compact" @click="router.push('/knowledge-graph')"><ApartmentOutlined /> 在图谱中查看</button></div>
              <div class="point-source"><FileTextOutlined /> 来源于 <strong>{{ selectedPoint.material_name }}</strong><small>{{ selectedPoint.page_range }}</small></div>
              <div class="content-block"><b>01</b><div><h3>知识摘要</h3><p>{{ selectedPoint.summary || "该知识点暂时没有摘要。" }}</p></div></div>
              <div class="meta-grid">
                <div class="content-block"><b>02</b><div><h3>关键概念</h3><p class="chips"><span v-for="item in selectedPoint.key_concepts || []" :key="item">{{ item }}</span></p></div></div>
                <div class="content-block"><b>03</b><div><h3>前置知识</h3><p class="chips warm"><span v-for="item in selectedPoint.prerequisites || []" :key="item">{{ item }}</span></p></div></div>
              </div>
            </template>
          </main>
        </div>
      </section>

      <section v-else class="panel">
        <div class="section-header"><div><span class="kicker">03 / LEARN</span><h2>学习资源</h2><p>围绕知识点生成的文档、导图、练习、代码与视频脚本。</p></div><span class="total-pill">{{ resourcesTotal }} 个资源</span></div>
        <div class="resource-layout">
          <div class="resource-library">
            <div v-if="resourcesLoading" class="loading"><a-spin /></div>
            <div v-else-if="!resources.length" class="inline-empty vertical"><ExperimentOutlined /><strong>暂无学习资源</strong><span>完成学习路径后会自动生成匹配资源。</span></div>
            <div v-else class="resource-grid">
              <button v-for="resource in resources" :key="resource.id" :class="{ active: selectedResource?.id === resource.id }" @click="selectedResource = resource">
                <span class="resource-type" :class="getResourceType(resource.resource_type).tone">{{ getResourceType(resource.resource_type).label }}</span>
                <h3>{{ resource.title }}</h3><p>{{ resource.knowledge_point_name }}</p>
                <div><span>{{ difficultyMap[resource.difficulty] || resource.difficulty }}</span><ArrowRightOutlined /></div>
              </button>
            </div>
            <a-pagination v-if="resourcesTotal > resourcesPageSize" :current="resourcesPage" :page-size="resourcesPageSize" :total="resourcesTotal" :show-size-changer="false" @change="changeResourcePage" />
          </div>
          <aside class="resource-preview">
            <div v-if="!selectedResource" class="inline-empty vertical"><ExperimentOutlined /><span>选择一个资源开始预览</span></div>
            <template v-else>
              <div class="preview-top"><span class="resource-type" :class="getResourceType(selectedResource.resource_type).tone">{{ getResourceType(selectedResource.resource_type).label }}</span><small>{{ selectedResource.created_at ? new Date(selectedResource.created_at).toLocaleDateString("zh-CN") : "" }}</small></div>
              <div class="preview-canvas">
                <MindMapViewer v-if="selectedResource.resource_type === 'mindmap'" :content="selectedResource.content || ''" />
                <QuizViewer v-else-if="selectedResource.resource_type === 'quiz'" :content="selectedResource.content || ''" />
                <pre v-else-if="selectedResource.resource_type === 'code'"><code>{{ selectedResource.content }}</code></pre>
                <div v-else-if="selectedResource.resource_type === 'video'" class="preview-video">
                  <video v-if="getResourceVideoUrl(selectedResource)" :src="getResourceVideoUrl(selectedResource)" controls preload="metadata"></video>
                  <span v-else>视频正在生成中</span>
                </div>
                <div v-else v-html="renderMarkdown(selectedResource.content || '')" />
              </div>
              <div class="preview-copy"><h2>{{ selectedResource.title }}</h2><p>{{ getContentExcerpt(selectedResource.content) }}</p><small>关联知识点：{{ selectedResource.knowledge_point_name }} · 由 {{ agentMap[selectedResource.resource_type] || selectedResource.source_model }} 生成</small></div>
              <div class="preview-actions"><button class="secondary-button"><StarOutlined /> 标记完成</button><button class="primary-button" @click="router.push(`/knowledge/resource/${selectedResource.id}`)">开始学习 <ArrowRightOutlined /></button></div>
            </template>
          </aside>
        </div>
      </section>
    </template>

    <a-modal v-model:open="publishBlockedOpen" title="课程内容尚未就绪" ok-text="知道了" cancel-text="稍后再说" @ok="publishBlockedOpen = false">
      <p class="blocked-intro">发布到发现前还需要完成以下内容：</p>
      <ul class="blocked-list">
        <li v-for="item in missingLabels" :key="item">{{ item }}</li>
      </ul>
      <p v-if="readinessInfo" class="blocked-meta">
        已解析教材 {{ readinessInfo.processed_material_count }} 份 · 知识图谱节点 {{ readinessInfo.graph_node_count }} 个
      </p>
    </a-modal>
  </div>
</template>

<style scoped>
.knowledge-workspace { min-height: 100%; padding: 28px clamp(20px,2.4vw,42px) 48px; color: #17251d; background: radial-gradient(circle at 88% -10%,rgba(72,153,108,.12),transparent 28%),#f4f7f5; }
button,input { font-family: inherit; }
.page-header,.course-banner,.section-header,.list-header,.point-heading,.preview-top,.preview-actions { display: flex; align-items: center; justify-content: space-between; gap: 20px; }
.page-header { margin-bottom: 24px; }.eyebrow,.kicker { color:#2d8c5e;font-size:10px;font-weight:800;letter-spacing:1.8px; }.page-header h1 { margin:5px 0 3px;font-size:clamp(25px,2.3vw,34px);letter-spacing:-.8px; }.page-header p,.section-header p { margin:0;color:#78857d;font-size:13px; }
.header-actions { display:flex;align-items:center;gap:9px; }
.publish-status { padding:7px 13px;border:1px solid #f0ddba;border-radius:999px;background:#fff2dd;color:#a4641d;font-size:11px;font-weight:700;white-space:nowrap; }.publish-status.published { border-color:#c8e3d2;background:#e4f2e9;color:#247a4f; }
.primary-button,.secondary-button,.text-button,.delete-button { border:0;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;gap:7px;transition:.2s ease; }
.primary-button { min-height:40px;padding:0 18px;border-radius:10px;background:#247a4f;color:#fff;font-size:13px;font-weight:700;box-shadow:0 8px 18px rgba(36,122,79,.16); }.primary-button:hover { background:#1b6340;transform:translateY(-1px); }.primary-button:disabled { opacity:.55; }
.secondary-button { min-height:40px;padding:0 16px;border:1px solid #dce6df;border-radius:10px;background:#fff;color:#405047;font-size:13px;font-weight:600; }.secondary-button:hover { border-color:#2d8c5e;color:#247a4f; }.compact { min-height:36px;padding-inline:14px; }
.text-button { background:transparent;color:#247a4f;font-size:12px;font-weight:700; }
.stage-loading { min-height:520px;display:grid;place-items:center; }
.empty-course { min-height:520px;display:grid;place-items:center;align-content:center;text-align:center; }.empty-course>div { width:76px;height:76px;display:grid;place-items:center;border-radius:24px;background:#e3f2e9;color:#247a4f;font-size:32px; }.empty-course h2 { margin:20px 0 6px; }.empty-course p { margin:0 0 22px;color:#7d8981; }
.course-banner { position:relative;overflow:hidden;min-height:142px;margin-bottom:16px;padding:24px 28px;border-radius:20px;background:#173e2b;color:#fff;box-shadow:0 18px 42px rgba(30,72,48,.14); }.course-banner::after { content:"";position:absolute;width:300px;height:300px;right:-80px;top:-170px;border:1px solid rgba(255,255,255,.11);border-radius:50%;box-shadow:0 0 0 36px rgba(255,255,255,.035),0 0 0 74px rgba(255,255,255,.025); }
.course-icon { z-index:1;width:68px;height:68px;display:grid;place-items:center;flex:0 0 auto;border-radius:20px;background:rgba(255,255,255,.11);color:#b9e4ca;font-size:29px; }.course-copy { z-index:1;flex:1;min-width:0; }.course-copy>span { color:#91bba2;font-size:10px;font-weight:700;letter-spacing:1.5px; }.course-copy h2 { margin:4px 0;color:#fff;font-size:24px; }.course-copy p { margin:0;color:#acc5b5;font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis; }
.metrics { z-index:1;display:grid;grid-template-columns:repeat(3,1fr); }.metrics div { min-width:92px;padding:9px 18px;border-left:1px solid rgba(255,255,255,.14); }.metrics strong,.metrics span { display:block; }.metrics strong { font-size:24px; }.metrics span { color:#98b5a3;font-size:10px; }
.workspace-tabs { display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-bottom:16px; }.workspace-tabs>button { min-width:0;display:grid;grid-template-columns:38px minmax(0,1fr) auto;align-items:center;gap:12px;padding:15px 16px;border:1px solid #e0e8e3;border-radius:15px;background:rgba(255,255,255,.78);text-align:left;cursor:pointer;transition:.22s ease; }.workspace-tabs>button:hover { border-color:#b8d2c2;transform:translateY(-1px); }.workspace-tabs>button.active { border-color:#79b391;background:#fff;box-shadow:0 9px 24px rgba(34,83,55,.09); }
.tab-icon { width:38px;height:38px;display:grid;place-items:center;border-radius:11px;background:#edf3ef;color:#617168;font-size:17px; }.active .tab-icon { background:#e1f1e7;color:#247a4f; }.tab-copy { min-width:0;display:grid; }.tab-copy strong { font-size:13px; }.tab-copy small { color:#8b9690;font-size:10px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis; }.tab-count { min-width:29px;height:25px;display:grid;place-items:center;border-radius:999px;background:#f0f4f2;color:#738078;font-size:11px;font-weight:700; }.active .tab-count { background:#247a4f;color:#fff; }
.panel { min-height:560px;padding:26px;border:1px solid #e1e8e4;border-radius:20px;background:rgba(255,255,255,.94);box-shadow:0 14px 36px rgba(37,72,50,.07);animation:panel-in .28s ease both; }@keyframes panel-in{from{opacity:0;transform:translateY(6px)}}.section-header { margin-bottom:22px; }.section-header h2 { margin:4px 0 3px;font-size:20px; }
.upload-stage { display:block;margin-bottom:24px; }.upload-stage :deep(.ant-upload-drag) { min-height:180px;padding:24px!important;border:1.5px dashed #8fc1a3!important;border-radius:18px!important;background:linear-gradient(135deg,#f3faf6,#f8fbf9)!important; }.upload-stage :deep(.ant-upload-btn) { display:flex!important;align-items:center;justify-content:center;gap:26px; }.upload-symbol { width:70px;height:70px;display:grid;place-items:center;border-radius:23px;background:#247a4f;color:#fff;font-size:30px;box-shadow:0 12px 24px rgba(36,122,79,.24); }.upload-copy { display:grid;gap:4px;text-align:left; }.upload-copy strong { color:#1b3425;font-size:17px; }.upload-copy span { color:#7d8981;font-size:12px; }.format-chips { display:flex;gap:6px; }.format-chips span { padding:5px 9px;border:1px solid #dce8e0;border-radius:7px;background:#fff;color:#557063;font-size:9px;font-weight:800; }
.list-header { margin-bottom:12px; }.list-header h3 { margin:0;font-size:15px; }.list-header span { color:#8b9690;font-size:11px; }.loading { min-height:140px;display:grid;place-items:center; }.inline-empty { min-height:180px;display:flex;align-items:center;justify-content:center;gap:9px;color:#909b94;font-size:12px; }.inline-empty.vertical { min-height:380px;flex-direction:column; }.inline-empty.vertical :deep(.anticon) { font-size:30px;color:#b9cbc0; }.inline-empty.vertical button { border:0;background:transparent;color:#247a4f;cursor:pointer; }
.material-list { display:grid;gap:8px; }.material-row { display:grid;grid-template-columns:44px minmax(0,1fr) auto 34px;align-items:center;gap:13px;padding:13px 14px;border:1px solid #e7ede9;border-radius:13px;transition:.2s ease; }.material-row.readonly { grid-template-columns:44px minmax(0,1fr) auto; }.material-row:hover { border-color:#c8d9ce;background:#fbfdfc;transform:translateX(2px); }.file-badge { width:44px;height:44px;display:grid;place-items:center;border-radius:11px;background:#edf4f0;color:#247a4f;font-size:9px;font-weight:900; }.material-main { min-width:0;display:grid; }.material-main strong { overflow:hidden;font-size:13px;text-overflow:ellipsis;white-space:nowrap; }.material-main span { color:#929c96;font-size:10px; }.material-status { display:flex;align-items:center;gap:5px;font-size:10px;font-weight:700; }.material-status.success{color:#247a4f}.material-status.processing{color:#b67728}.material-status.error{color:#b54d42}.material-status.waiting{color:#78857d}.delete-button { width:32px;height:32px;border-radius:8px;background:transparent;color:#9aa49e; }.delete-button:hover { color:#c55247;background:#fff3f1; }
.knowledge-header { align-items:flex-end; }.knowledge-actions { display:flex;align-items:center;justify-content:flex-end;gap:9px;flex-wrap:wrap; }.search-bar { width:min(430px,40vw);height:40px;display:flex;align-items:center;gap:9px;padding-left:12px;border:1px solid #dfe7e2;border-radius:10px;background:#f8faf9;color:#8a958e; }.search-bar:focus-within { border-color:#75aa8a;background:#fff;box-shadow:0 0 0 3px rgba(45,140,94,.08); }.search-bar input { flex:1;min-width:0;border:0;outline:0;background:transparent;font-size:12px; }.search-bar button { align-self:stretch;padding:0 15px;border:0;border-radius:0 9px 9px 0;background:#247a4f;color:#fff;cursor:pointer; }
.search-results { margin-bottom:16px;padding:12px;border:1px solid #dde8e1;border-radius:14px;background:#f8fbf9; }.search-results>button { width:100%;display:grid;grid-template-columns:42px minmax(0,1fr) 16px;align-items:center;gap:10px;padding:9px 7px;border:0;border-top:1px solid #e5ece8;background:transparent;text-align:left;cursor:pointer; }.search-results>button:first-child { border-top:0; }.search-results>button>strong { color:#247a4f; }.search-results>button>span { min-width:0;display:grid; }.search-results b { font-size:11px; }.search-results small { overflow:hidden;color:#78857d;font-size:10px;text-overflow:ellipsis;white-space:nowrap; }
.knowledge-layout { min-height:520px;display:grid;grid-template-columns:300px minmax(0,1fr);overflow:hidden;border:1px solid #e3eae6;border-radius:16px; }.chapter-rail { max-height:620px;overflow-y:auto;padding:18px 12px;border-right:1px solid #e3eae6;background:#f8faf9; }.rail-title { display:flex;justify-content:space-between;padding:0 8px 12px;color:#7f8a83;font-size:10px;letter-spacing:1px; }.rail-title strong { color:#247a4f; }.chapter { margin-bottom:16px; }.chapter-name { display:grid;grid-template-columns:27px minmax(0,1fr);gap:7px;padding:5px 8px 7px; }.chapter-name span { color:#a2aca6;font:700 9px var(--font-mono); }.chapter-name strong { overflow:hidden;font-size:11px;text-overflow:ellipsis;white-space:nowrap; }.chapter>button { width:100%;display:grid;grid-template-columns:7px minmax(0,1fr) 12px;align-items:center;gap:8px;padding:9px 10px;border:0;border-radius:9px;background:transparent;color:#6f7c74;text-align:left;cursor:pointer; }.chapter>button i { width:5px;height:5px;border-radius:50%;background:#c7d0ca; }.chapter>button span { overflow:hidden;font-size:11px;text-overflow:ellipsis;white-space:nowrap; }.chapter>button :deep(.anticon){opacity:0;font-size:9px}.chapter>button:hover{background:#edf3ef}.chapter>button.active{background:#deefe4;color:#1b6340;font-weight:700}.chapter>button.active i{background:#2d8c5e;box-shadow:0 0 0 3px rgba(45,140,94,.13)}.chapter>button.active :deep(.anticon){opacity:1}
.point-detail { min-width:0;padding:clamp(24px,3vw,42px); }.point-heading>div>span { color:#2d8c5e;font-size:9px;font-weight:800;letter-spacing:1.2px;text-transform:uppercase; }.point-heading h2 { margin:5px 0 0;font-size:clamp(24px,2.4vw,34px);letter-spacing:-.8px; }.point-source { display:flex;align-items:center;gap:7px;margin:18px 0 28px;padding-bottom:20px;border-bottom:1px solid #e7ede9;color:#88938c;font-size:11px; }.point-source strong { color:#526057; }.point-source small { margin-left:auto;padding:4px 8px;border-radius:6px;background:#f1f5f2; }
.content-block { display:grid;grid-template-columns:34px minmax(0,1fr);gap:14px; }.content-block>b { color:#8ab49a;font:700 10px var(--font-mono);padding-top:4px; }.content-block h3 { margin:0 0 10px;font-size:13px; }.content-block p { margin:0;color:#5e6b63;font-size:13px;line-height:1.9;white-space:pre-wrap; }.meta-grid { display:grid;grid-template-columns:repeat(2,1fr);gap:18px;margin-top:28px;padding-top:24px;border-top:1px solid #e7ede9; }.meta-grid>.content-block { padding:18px;border-radius:13px;background:#f7f9f8; }.chips { display:flex;flex-wrap:wrap;gap:7px; }.chips span { padding:6px 9px;border-radius:7px;background:#e4f2e9;color:#247a4f;font-size:10px; }.chips.warm span { background:#fff1dd;color:#a4641d; }
.total-pill { padding:7px 11px;border-radius:999px;background:#edf3ef;color:#247a4f;font-size:11px;font-weight:700; }.resource-layout { min-height:560px;display:grid;grid-template-columns:minmax(0,1.3fr) minmax(340px,.7fr);gap:18px; }.resource-library { min-width:0; }.resource-grid { display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin-bottom:16px; }.resource-grid>button { min-height:144px;display:flex;flex-direction:column;align-items:flex-start;padding:17px;border:1px solid #e4ebe7;border-radius:14px;background:#fff;text-align:left;cursor:pointer;transition:.22s ease; }.resource-grid>button:hover { border-color:#b9d2c2;transform:translateY(-2px);box-shadow:0 8px 20px rgba(35,70,52,.07); }.resource-grid>button.active { border-color:#2d8c5e;box-shadow:0 0 0 3px rgba(45,140,94,.08); }.resource-type { display:inline-flex;padding:4px 7px;border-radius:5px;font-size:9px;font-weight:800; }.resource-type.green{background:#e4f2e9;color:#247a4f}.resource-type.blue{background:#e9f0fa;color:#416ca2}.resource-type.purple{background:#f0ebfa;color:#7355a1}.resource-type.orange{background:#fff0df;color:#b86b21}.resource-type.cyan{background:#e5f4f4;color:#377d7d}.resource-grid h3{margin:12px 0 4px;font-size:13px}.resource-grid p{margin:0;color:#8b9690;font-size:10px}.resource-grid>button>div{width:100%;display:flex;justify-content:space-between;margin-top:auto;padding-top:13px;color:#819087;font-size:10px}
.resource-preview { min-width:0;overflow:hidden;display:flex;flex-direction:column;padding:18px;border:1px solid #dfe8e2;border-radius:16px;background:#f8faf9; }.preview-top { margin-bottom:12px; }.preview-top small { color:#929c96;font-size:9px; }.preview-canvas { min-height:250px;max-height:330px;overflow:auto;padding:14px;border:1px solid #e2e9e5;border-radius:12px;background:#fff;color:#4f5d54;font-size:11px;line-height:1.8; }.preview-canvas :deep(.mindmap-wrap){min-height:230px}.preview-canvas :deep(.mindmap-svg){height:250px}.preview-canvas pre{margin:0;padding:14px;border-radius:8px;background:#16231b;color:#cbe0d2;white-space:pre-wrap;font:11px/1.7 var(--font-mono)}.preview-video video{width:100%;max-height:280px;border-radius:10px;background:#0f1c16}.preview-video span{display:grid;place-items:center;min-height:220px;color:#819087}.preview-copy{padding:17px 2px 14px}.preview-copy h2{margin:0 0 7px;font-size:17px}.preview-copy p{max-height:58px;overflow:hidden;margin:0;color:#78857d;font-size:10px;line-height:1.65}.preview-copy small{display:block;margin-top:10px;color:#8b9690;font-size:9px}.preview-actions{margin-top:auto}.preview-actions>button{flex:1}
.blocked-intro { margin:4px 0 8px;color:#17251d; }.blocked-list { margin:0 0 12px;padding-left:18px;color:#5e6b63;line-height:2; }.blocked-meta { margin:0;font-size:11px;color:#8b9690; }
@media(max-width:1180px){.resource-layout{grid-template-columns:1fr}.resource-preview{min-height:520px}}@media(max-width:900px){.page-header,.course-banner{align-items:flex-start;flex-direction:column}.header-actions{width:100%}.metrics{width:100%}.workspace-tabs{grid-template-columns:1fr}.knowledge-header{align-items:flex-start;flex-direction:column}.knowledge-actions{width:100%;justify-content:flex-start}.search-bar{width:100%}.knowledge-layout{grid-template-columns:240px minmax(0,1fr)}}@media(max-width:680px){.knowledge-workspace{padding:18px 12px 30px}.panel{padding:17px;border-radius:15px}.header-actions{flex-wrap:wrap}.course-icon{display:none}.metrics{grid-template-columns:repeat(3,1fr)}.upload-stage :deep(.ant-upload-btn){flex-direction:column}.upload-copy{text-align:center}.knowledge-layout{grid-template-columns:1fr}.chapter-rail{max-height:330px;border-right:0;border-bottom:1px solid #e3eae6}.meta-grid,.resource-grid{grid-template-columns:1fr}}
</style>
