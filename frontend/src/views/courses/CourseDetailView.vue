<script setup lang="ts">
/**
 * 课程详情：简介 / 创建者 / 学员数 / 学习进度 + 选课与学习入口
 * - 未选课：开始学习（选课后进入 /learning/:courseId）
 * - 已选课：进入学习
 * - 创建者/管理员：编辑信息、发布（先做就绪校验）、撤回、归档/恢复
 * 无读取权限（后端 404）展示友好提示，不暴露课程存在性
 * 路径：/courses/:courseId
 */
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { Modal } from "ant-design-vue";
import {
  BookOutlined,
  EditOutlined,
  EyeInvisibleOutlined,
  InboxOutlined,
  ReloadOutlined,
  RocketOutlined,
  RollbackOutlined,
  TeamOutlined,
  UndoOutlined,
  UserOutlined,
} from "@ant-design/icons-vue";
import {
  archiveCourse,
  enrollCourse,
  getCourseDetail,
  getCourseReadiness,
  listMyCourses,
  publishCourse,
  restoreCourse,
  unpublishCourse,
  updateCourse,
  type CourseItem,
  type CourseReadiness,
} from "@/api/courses";
import { formatCourseStatus, formatLearnerCount } from "@/lib/coursePresentation";
import { describeReadinessMissing } from "@/lib/courseAccess";
import { useCourseStore } from "@/stores/course";
import { notifyError, notifySuccess, notifyWarning } from "@/utils/notify";

const router = useRouter();
const route = useRoute();
const courseStore = useCourseStore();

function parseCourseId(): number {
  const rawId = Number(route.params.courseId);
  return Number.isInteger(rawId) && rawId > 0 ? rawId : 0;
}

let courseId = parseCourseId();

const course = ref<CourseItem | null>(null);
const loading = ref(true);
const notFound = ref(false);
const loadError = ref("");
const enrolling = ref(false);
const mutating = ref(false);

const statusLabel = computed(() =>
  course.value ? formatCourseStatus(course.value.status) : "",
);
const visibilityLabel = computed(() => {
  if (!course.value) return "";
  return course.value.visibility === "public" ? "公开" : "私有";
});
const creatorLabel = computed(() => {
  if (!course.value) return "";
  if (course.value.is_owner) return "我创建的";
  if (course.value.owner_name) return course.value.owner_name;
  return "未知";
});
const learnerLabel = computed(() =>
  formatLearnerCount(course.value?.learner_count ?? 0),
);
const progressPercent = computed(() =>
  Math.max(0, Math.min(100, course.value?.progress_percent ?? 0)),
);
const isPublished = computed(() => course.value?.status === "published");
const isArchived = computed(() => course.value?.status === "archived");
const canManage = computed(() => course.value?.can_manage === true);

function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleDateString("zh-CN", {
    year: "numeric",
    month: "long",
    day: "numeric",
  });
}

function isNotFoundError(error: unknown): boolean {
  if (typeof error !== "object" || error === null) return false;
  const response = (error as { response?: { status?: number } }).response;
  return response?.status === 404;
}

async function loadDetail() {
  loading.value = true;
  loadError.value = "";
  notFound.value = false;
  course.value = null;
  try {
    if (!courseId) {
      notFound.value = true;
      return;
    }
    const { data } = await getCourseDetail(courseId);
    if (data.code !== 0 || !data.data) {
      throw new Error(data.message || "课程详情加载失败");
    }
    course.value = data.data;
  } catch (e) {
    if (isNotFoundError(e)) {
      notFound.value = true;
    } else {
      loadError.value = e instanceof Error ? e.message : "课程详情加载失败";
    }
  } finally {
    loading.value = false;
  }
}

/* ─── 选课 / 进入学习 ─── */

async function handleStartLearning() {
  if (!courseId) return;
  enrolling.value = true;
  try {
    const { data } = await enrollCourse(courseId);
    if (data.code !== 0) {
      throw new Error(data.message || "选课失败");
    }
    const mine = await listMyCourses();
    if (mine.data.code === 0 && mine.data.data) {
      courseStore.courses = mine.data.data;
    }
    courseStore.setActiveCourse(courseId);
    notifySuccess("选课成功，开始学习吧");
    router.push(`/learning/${courseId}`);
  } catch (e) {
    notifyError(e, "选课失败，请稍后重试");
  } finally {
    enrolling.value = false;
  }
}

function handleEnterLearning() {
  if (!courseId) return;
  courseStore.setActiveCourse(courseId);
  router.push(`/learning/${courseId}`);
}

/* ─── 课程管理（创建者/管理员） ─── */

function goCompleteCourseContent() {
  if (courseId) courseStore.setActiveCourse(courseId);
  router.push("/knowledge");
}

/** 统一生命周期操作：执行 → 提示 → 刷新详情 */
async function doMutate(action: () => Promise<void>, successMessage: string) {
  mutating.value = true;
  try {
    await action();
    notifySuccess(successMessage);
    await loadDetail();
  } catch (e) {
    notifyError(e, "操作失败，请稍后重试");
  } finally {
    mutating.value = false;
  }
}

const publishChecking = ref(false);
const publishBlockedOpen = ref(false);
const publishMissing = ref<string[]>([]);
const readinessInfo = ref<CourseReadiness | null>(null);

/** 发布：先调用就绪校验，未就绪展示缺失项清单 */
async function handlePublish() {
  publishChecking.value = true;
  try {
    const { data } = await getCourseReadiness(courseId);
    if (data.code !== 0 || !data.data) {
      throw new Error(data.message || "发布就绪检查失败");
    }
    readinessInfo.value = data.data;
    if (!data.data.ready) {
      publishMissing.value = describeReadinessMissing(data.data.missing);
      publishBlockedOpen.value = true;
      return;
    }
    await doMutate(async () => {
      const res = await publishCourse(courseId);
      if (res.data.code !== 0) {
        throw new Error(res.data.message || "发布失败");
      }
    }, "课程已发布，社区学员可以发现它了");
  } catch (e) {
    notifyError(e, "发布失败，请稍后重试");
  } finally {
    publishChecking.value = false;
  }
}

function handleUnpublish() {
  Modal.confirm({
    title: "撤回发布",
    content: "撤回后课程将变为私有草稿，不再出现在发现页，已选课学员仍可继续学习。确定撤回吗？",
    okText: "撤回",
    cancelText: "取消",
    onOk: () =>
      doMutate(async () => {
        const res = await unpublishCourse(courseId);
        if (res.data.code !== 0) {
          throw new Error(res.data.message || "撤回失败");
        }
      }, "课程已撤回"),
  });
}

function handleArchive() {
  Modal.confirm({
    title: "归档课程",
    content: "归档后课程将从我的课程与发现页隐藏，已选课学员仍可继续学习，之后可以随时恢复。确定归档吗？",
    okText: "归档",
    okButtonProps: { danger: true },
    cancelText: "取消",
    onOk: () =>
      doMutate(async () => {
        const res = await archiveCourse(courseId);
        if (res.data.code !== 0) {
          throw new Error(res.data.message || "归档失败");
        }
      }, "课程已归档"),
  });
}

function handleRestore() {
  Modal.confirm({
    title: "恢复课程",
    content: "恢复后课程将回到归档前的可见性与状态。确定恢复吗？",
    okText: "恢复",
    cancelText: "取消",
    onOk: () =>
      doMutate(async () => {
        const res = await restoreCourse(courseId);
        if (res.data.code !== 0) {
          throw new Error(res.data.message || "恢复失败");
        }
      }, "课程已恢复"),
  });
}

/* ─── 编辑课程信息 ─── */

const editOpen = ref(false);
const editSaving = ref(false);
const editForm = reactive({ name: "", description: "" });

function openEditModal() {
  editForm.name = course.value?.name || "";
  editForm.description = course.value?.description || "";
  editOpen.value = true;
}

async function handleSaveEdit() {
  if (!editForm.name.trim()) {
    notifyWarning("课程名称不能为空");
    return;
  }
  editSaving.value = true;
  try {
    const { data } = await updateCourse(courseId, {
      name: editForm.name.trim(),
      description: editForm.description.trim(),
    });
    if (data.code !== 0) {
      throw new Error(data.message || "保存失败");
    }
    notifySuccess("课程信息已更新");
    editOpen.value = false;
    await loadDetail();
  } catch (e) {
    notifyError(e, "保存失败，请稍后重试");
  } finally {
    editSaving.value = false;
  }
}

watch(
  () => route.params.courseId,
  () => {
    courseId = parseCourseId();
    loadDetail();
  },
);

onMounted(loadDetail);
</script>

<template>
  <div class="course-detail">
    <a-spin :spinning="loading" class="cd-spin">
      <!-- 404 / 无权访问 -->
      <section v-if="notFound" class="cd-state">
        <div class="state-icon"><InboxOutlined /></div>
        <h2>课程不存在或无权访问</h2>
        <p>课程可能已被删除、归档，或未对你开放。</p>
        <a-button type="primary" size="large" @click="router.push('/courses')">
          返回课程中心
        </a-button>
      </section>

      <!-- 加载失败 -->
      <section v-else-if="loadError" class="cd-state error" role="alert">
        <div class="state-icon"><ReloadOutlined /></div>
        <h2>课程详情加载失败</h2>
        <p>{{ loadError }}</p>
        <a-button type="primary" @click="loadDetail">重新加载</a-button>
      </section>

      <!-- 课程详情 -->
      <template v-else-if="course">
        <header class="cd-hero">
          <div class="hero-icon"><BookOutlined /></div>
          <div class="hero-main">
            <div class="hero-title-row">
              <h1 class="hero-title">{{ course.name }}</h1>
              <span class="hero-badge" :class="`badge-${course.status}`">{{ statusLabel }}</span>
              <span v-if="!isArchived" class="hero-visibility" :class="{ public: course.visibility === 'public' }">
                {{ visibilityLabel }}
              </span>
            </div>
            <div class="hero-meta">
              <span><UserOutlined /> {{ creatorLabel }}</span>
              <span><TeamOutlined /> {{ learnerLabel }}</span>
              <span>更新于 {{ formatDate(course.updated_at) }}</span>
            </div>
          </div>
        </header>

        <div class="cd-layout">
          <div class="cd-main">
            <section class="cd-panel">
              <h2 class="panel-title">课程简介</h2>
              <p class="panel-desc">{{ course.description?.trim() || "暂无简介" }}</p>
            </section>

            <section v-if="course.is_enrolled" class="cd-panel">
              <h2 class="panel-title">我的学习进度</h2>
              <div class="progress-head">
                <span>已完成节点比例</span>
                <b>{{ progressPercent }}%</b>
              </div>
              <div class="progress-bar">
                <div class="progress-fill" :style="{ width: progressPercent + '%' }" />
              </div>
              <a-button type="primary" size="large" class="cd-enter-btn" @click="handleEnterLearning">
                进入学习
              </a-button>
            </section>

            <section v-if="canManage && !isPublished && !isArchived" class="cd-panel manage-note">
              <h2 class="panel-title">发布课程</h2>
              <p class="panel-desc">
                课程需要先具备知识库、已解析的教材与知识图谱节点，才能发布到发现页供社区学员选课。
              </p>
              <a-button type="primary" :loading="publishChecking" @click="handlePublish">
                <template #icon><RocketOutlined /></template>
                发布课程
              </a-button>
            </section>
          </div>

          <aside class="cd-aside">
            <section class="cd-panel action-panel">
              <h2 class="panel-title">学习</h2>
              <a-button
                v-if="!course.is_enrolled"
                type="primary"
                size="large"
                block
                :loading="enrolling"
                @click="handleStartLearning"
              >
                开始学习
              </a-button>
              <a-button v-else type="primary" size="large" block @click="handleEnterLearning">
                进入学习
              </a-button>
              <p v-if="!course.is_enrolled" class="action-hint">
                选课后即可进入个性化学习路径。
              </p>
            </section>

            <section v-if="canManage" class="cd-panel action-panel">
              <h2 class="panel-title">课程管理</h2>
              <div class="manage-actions">
                <a-button block :disabled="mutating" @click="openEditModal">
                  <template #icon><EditOutlined /></template>
                  编辑课程信息
                </a-button>
                <a-button
                  v-if="!isPublished && !isArchived"
                  type="primary"
                  block
                  :loading="publishChecking || mutating"
                  @click="handlePublish"
                >
                  <template #icon><RocketOutlined /></template>
                  发布课程
                </a-button>
                <a-button v-if="isPublished" block :disabled="mutating" @click="handleUnpublish">
                  <template #icon><EyeInvisibleOutlined /></template>
                  撤回发布
                </a-button>
                <a-button v-if="!isArchived" block danger :disabled="mutating" @click="handleArchive">
                  <template #icon><RollbackOutlined /></template>
                  归档课程
                </a-button>
                <a-button v-if="isArchived" block type="primary" :disabled="mutating" @click="handleRestore">
                  <template #icon><UndoOutlined /></template>
                  恢复课程
                </a-button>
              </div>
            </section>
          </aside>
        </div>
      </template>
    </a-spin>

    <!-- ═══════ 编辑课程信息 ═══════ -->
    <a-modal
      v-model:open="editOpen"
      title="编辑课程信息"
      :confirm-loading="editSaving"
      ok-text="保存"
      cancel-text="取消"
      @ok="handleSaveEdit"
    >
      <a-form layout="vertical" class="edit-form">
        <a-form-item label="课程名称" required>
          <a-input v-model:value="editForm.name" :maxlength="50" placeholder="课程名称" />
        </a-form-item>
        <a-form-item label="课程简介">
          <a-textarea
            v-model:value="editForm.description"
            :maxlength="500"
            :rows="4"
            placeholder="介绍一下这门课程的内容与适合人群"
          />
        </a-form-item>
      </a-form>
    </a-modal>

    <!-- ═══════ 发布就绪校验未通过 ═══════ -->
    <a-modal
      v-model:open="publishBlockedOpen"
      title="课程内容尚未就绪"
      ok-text="去完善课程内容"
      cancel-text="稍后再说"
      @ok="goCompleteCourseContent"
    >
      <p class="blocked-intro">发布前还需要完成以下内容：</p>
      <ul class="blocked-list">
        <li v-for="label in publishMissing" :key="label">
          {{ label }}
        </li>
      </ul>
      <p v-if="readinessInfo" class="blocked-meta">
        已解析教材 {{ readinessInfo.processed_material_count }} 份 ·
        知识图谱节点 {{ readinessInfo.graph_node_count }} 个
      </p>
    </a-modal>
  </div>
</template>

<style scoped>
.course-detail {
  min-height: 100%;
  padding: 24px 28px 40px;
  background:
    radial-gradient(circle at 92% 3%, rgba(45, 140, 94, 0.06), transparent 24%),
    var(--color-bg-page);
}

.cd-spin :deep(.ant-spin-container) {
  min-height: 320px;
}

/* ─── 顶部课程信息 ─── */
.cd-hero {
  display: flex;
  gap: 18px;
  padding: 24px;
  background: var(--color-bg-card);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-xl);
  box-shadow: var(--shadow-sm);
  margin-bottom: 18px;
}

.hero-icon {
  width: 64px;
  height: 64px;
  flex-shrink: 0;
  border-radius: var(--radius-lg);
  display: grid;
  place-items: center;
  background: linear-gradient(135deg, var(--color-primary-600), var(--color-primary-400));
  color: #fff;
  font-size: 30px;
}

.hero-main {
  flex: 1;
  min-width: 0;
}

.hero-title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.hero-title {
  margin: 0;
  font-size: var(--text-3xl);
  font-weight: 800;
  letter-spacing: -0.02em;
  color: var(--color-text-primary);
}

.hero-badge {
  padding: 2px 10px;
  border-radius: var(--radius-full);
  font-size: var(--text-xs);
  font-weight: 500;
}

.badge-published {
  color: var(--color-primary-700);
  background: var(--color-primary-50);
}

.badge-draft {
  color: var(--color-text-secondary);
  background: var(--color-bg-hover);
}

.badge-archived {
  color: var(--color-warning-dark);
  background: var(--color-warning-light);
}

.hero-visibility {
  padding: 2px 10px;
  border-radius: var(--radius-full);
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  background: var(--color-bg-hover);
}

.hero-visibility.public {
  color: var(--color-info);
  background: var(--color-info-light);
}

.hero-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 18px;
  margin-top: 10px;
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}

.hero-meta span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

/* ─── 主体两栏 ─── */
.cd-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 300px;
  gap: 18px;
  align-items: start;
}

.cd-main {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.cd-panel {
  padding: 22px 24px;
  background: var(--color-bg-card);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-xl);
  box-shadow: var(--shadow-sm);
}

.panel-title {
  margin: 0 0 12px;
  font-size: var(--text-lg);
  font-weight: 700;
  color: var(--color-text-primary);
}

.panel-desc {
  margin: 0;
  font-size: var(--text-base);
  line-height: 1.8;
  color: var(--color-text-secondary);
  white-space: pre-wrap;
}

.manage-note .panel-desc {
  margin-bottom: 14px;
}

/* ─── 进度 ─── */
.progress-head {
  display: flex;
  justify-content: space-between;
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  margin-bottom: 8px;
}

.progress-head b {
  color: var(--color-primary-600);
}

.progress-bar {
  height: 10px;
  border-radius: var(--radius-full);
  background: var(--color-primary-50);
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, var(--color-primary-600), var(--color-primary-400));
  transition: width 0.8s ease;
}

.cd-enter-btn {
  margin-top: 18px;
}

/* ─── 右侧操作区 ─── */
.cd-aside {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.action-hint {
  margin: 12px 0 0;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  text-align: center;
}

.manage-actions {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

/* ─── 状态页 ─── */
.cd-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 72px 24px;
  text-align: center;
  background: var(--color-bg-card);
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-xl);
}

.cd-state h2 {
  margin: 6px 0 0;
  font-size: var(--text-2xl);
  color: var(--color-text-primary);
}

.cd-state p {
  margin: 0 0 10px;
  font-size: var(--text-base);
  color: var(--color-text-secondary);
}

.state-icon {
  width: 64px;
  height: 64px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: var(--color-primary-50);
  color: var(--color-primary-500);
  font-size: 30px;
}

.cd-state.error {
  border-color: #f1d1c4;
}

.cd-state.error .state-icon {
  background: var(--color-error-light);
  color: var(--color-error);
}

/* ─── 发布阻塞弹窗 ─── */
.blocked-intro {
  margin: 4px 0 8px;
  color: var(--color-text-primary);
}

.blocked-list {
  margin: 0 0 12px;
  padding-left: 18px;
  color: var(--color-text-secondary);
  line-height: 2;
}

.blocked-meta {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

.edit-form {
  margin-top: 8px;
}

@media (max-width: 960px) {
  .cd-layout {
    grid-template-columns: 1fr;
  }

  .cd-aside {
    order: -1;
  }
}

@media (max-width: 768px) {
  .course-detail {
    padding: 16px 16px 32px;
  }

  .cd-hero {
    flex-direction: column;
  }
}
</style>
