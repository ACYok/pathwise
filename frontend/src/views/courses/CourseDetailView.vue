<script setup lang="ts">
/**
 * 课程详情：简介 / 创建者 / 学员数 / 学习进度 + 选课与学习入口
 * - 未选课：开始学习（选课后进入 /learning/:courseId）
 * - 已选课：进入学习
 * - 创建者/管理员：编辑信息、发布（先做就绪校验）、撤回、归档/恢复
 * 无读取权限（后端 404）展示友好提示，不暴露课程存在性
 * 路径：/courses/:courseId
 * 展示区块拆分到 components/courses/，本页保留数据加载与生命周期编排。
 */
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { Modal } from "ant-design-vue";
import { InboxOutlined, ReloadOutlined, RocketOutlined } from "@ant-design/icons-vue";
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
import CourseDetailHero from "@/components/courses/CourseDetailHero.vue";
import CourseEditModal from "@/components/courses/CourseEditModal.vue";
import CourseLearningPanel from "@/components/courses/CourseLearningPanel.vue";
import CourseManagePanel from "@/components/courses/CourseManagePanel.vue";
import CoursePanel from "@/components/courses/CoursePanel.vue";
import CourseProgressPanel from "@/components/courses/CourseProgressPanel.vue";
import CoursePublishBlockedModal from "@/components/courses/CoursePublishBlockedModal.vue";
import CourseStatePanel from "@/components/courses/CourseStatePanel.vue";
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

const progressPercent = computed(() =>
  Math.max(0, Math.min(100, course.value?.progress_percent ?? 0)),
);
const isPublished = computed(() => course.value?.status === "published");
const isArchived = computed(() => course.value?.status === "archived");
const canManage = computed(() => course.value?.can_manage === true);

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

async function handleSaveEdit(payload: { name: string; description: string }) {
  if (!payload.name) {
    notifyWarning("课程名称不能为空");
    return;
  }
  editSaving.value = true;
  try {
    const { data } = await updateCourse(courseId, {
      name: payload.name,
      description: payload.description,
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
      <CourseStatePanel v-if="notFound" title="课程不存在或无权访问">
        <template #icon><InboxOutlined /></template>
        <p>课程可能已被删除、归档，或未对你开放。</p>
        <a-button type="primary" size="large" @click="router.push('/courses')">
          返回课程中心
        </a-button>
      </CourseStatePanel>

      <!-- 加载失败 -->
      <CourseStatePanel v-else-if="loadError" title="课程详情加载失败" variant="error">
        <template #icon><ReloadOutlined /></template>
        <p>{{ loadError }}</p>
        <a-button type="primary" @click="loadDetail">重新加载</a-button>
      </CourseStatePanel>

      <!-- 课程详情 -->
      <template v-else-if="course">
        <CourseDetailHero :course="course" />

        <div class="cd-layout">
          <div class="cd-main">
            <CoursePanel title="课程简介">
              <p class="panel-desc">{{ course.description?.trim() || "暂无简介" }}</p>
            </CoursePanel>

            <CourseProgressPanel
              v-if="course.is_enrolled"
              :percent="progressPercent"
              @enter="handleEnterLearning"
            />

            <CoursePanel
              v-if="canManage && !isPublished && !isArchived"
              title="发布课程"
              class="manage-note"
            >
              <p class="panel-desc">
                课程需要先具备知识库、已解析的教材与知识图谱节点，才能发布到发现页供社区学员选课。
              </p>
              <a-button type="primary" :loading="publishChecking" @click="handlePublish">
                <template #icon><RocketOutlined /></template>
                发布课程
              </a-button>
            </CoursePanel>
          </div>

          <aside class="cd-aside">
            <CourseLearningPanel
              :enrolled="course.is_enrolled === true"
              :enrolling="enrolling"
              @start="handleStartLearning"
              @enter="handleEnterLearning"
            />
            <CourseManagePanel
              v-if="canManage"
              :is-published="isPublished"
              :is-archived="isArchived"
              :mutating="mutating"
              :publish-checking="publishChecking"
              @edit="editOpen = true"
              @publish="handlePublish"
              @unpublish="handleUnpublish"
              @archive="handleArchive"
              @restore="handleRestore"
            />
          </aside>
        </div>
      </template>
    </a-spin>

    <CourseEditModal
      v-model:open="editOpen"
      :name="course?.name || ''"
      :description="course?.description || ''"
      :saving="editSaving"
      @submit="handleSaveEdit"
    />

    <CoursePublishBlockedModal
      v-model:open="publishBlockedOpen"
      :missing="publishMissing"
      :readiness="readinessInfo"
      @complete="goCompleteCourseContent"
    />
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

.cd-aside {
  display: flex;
  flex-direction: column;
  gap: 18px;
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
}
</style>
