<script setup lang="ts">
/**
 * 课程中心：我的课程 / 发现课程 / 归档课程
 * - 我的课程：我创建的或已选课的课程（不含归档），支持继续学习与创建课程
 * - 发现课程：公开已发布的社区课程，支持搜索、排序与分页，可直接选课
 * - 归档课程：创建者归档的课程，支持恢复
 * 路径：/courses
 * 三个 tab 的展示拆分到 components/courses/，本页保留数据加载与操作编排。
 */
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { PlusOutlined } from "@ant-design/icons-vue";
import {
  createCourse,
  enrollCourse,
  listArchivedCourses,
  listDiscoverCourses,
  listMyCourses,
  restoreCourse,
  type CourseItem,
  type DiscoverCourseSort,
} from "@/api/courses";
import ArchivedCoursesPane from "@/components/courses/ArchivedCoursesPane.vue";
import CreateCourseModal from "@/components/courses/CreateCourseModal.vue";
import DiscoverCoursesPane from "@/components/courses/DiscoverCoursesPane.vue";
import MyCoursesPane from "@/components/courses/MyCoursesPane.vue";
import { filterArchivedCourses } from "@/lib/coursePresentation";
import { useCourseStore } from "@/stores/course";
import { notifyError, notifySuccess, notifyWarning } from "@/utils/notify";

const DISCOVER_PAGE_SIZE = 12;

const router = useRouter();
const courseStore = useCourseStore();

const activeTab = ref<"mine" | "discover" | "archived">("mine");
const myError = ref("");
const discoverError = ref("");
const discoverQuery = ref("");
const discoverSort = ref<DiscoverCourseSort>("learners");
const discoverPage = ref(1);
const enrollBusyId = ref<number | null>(null);

const myCourses = ref<CourseItem[]>([]);
const discoverItems = ref<CourseItem[]>([]);
const discoverTotal = ref(0);

/* ─── 我的课程 ─── */

/** 拉取我的课程并同步进全局 store（保持 activeCourse 指向有效课程） */
function syncMyCourses(items: CourseItem[]) {
  myCourses.value = items;
  courseStore.courses = items;
  if (!items.some((c) => c.id === courseStore.activeCourseId) && items.length > 0) {
    courseStore.setActiveCourse(items[0].id);
  }
}

async function loadMyCourses() {
  myError.value = "";
  courseStore.loading = true;
  try {
    const { data } = await listMyCourses();
    if (data.code !== 0 || !data.data) {
      throw new Error(data.message || "我的课程加载失败");
    }
    syncMyCourses(data.data);
  } catch (e) {
    myError.value = e instanceof Error ? e.message : "我的课程加载失败";
  } finally {
    courseStore.loading = false;
  }
}

/* ─── 发现课程 ─── */

async function loadDiscoverCourses() {
  discoverError.value = "";
  courseStore.discoverLoading = true;
  try {
    const { data } = await listDiscoverCourses({
      q: discoverQuery.value.trim() || undefined,
      sort: discoverSort.value,
      page: discoverPage.value,
      page_size: DISCOVER_PAGE_SIZE,
    });
    if (data.code !== 0 || !data.data) {
      throw new Error(data.message || "发现页加载失败");
    }
    discoverItems.value = data.data.items;
    discoverTotal.value = data.data.total;
    courseStore.discoverCourses = data.data.items;
    courseStore.discoverTotal = data.data.total;
  } catch (e) {
    discoverItems.value = [];
    discoverTotal.value = 0;
    discoverError.value = e instanceof Error ? e.message : "发现页加载失败";
  } finally {
    courseStore.discoverLoading = false;
  }
}

function handleDiscoverSearch(value: string) {
  discoverQuery.value = value.trim();
  discoverPage.value = 1;
  loadDiscoverCourses();
}

function handleDiscoverFiltersChange() {
  discoverPage.value = 1;
  loadDiscoverCourses();
}

function handleDiscoverPageChange(page: number) {
  discoverPage.value = page;
  loadDiscoverCourses();
}

/** 选课：成功后刷新我的课程与发现列表（更新已选课标记） */
async function handleEnroll(courseId: number) {
  enrollBusyId.value = courseId;
  try {
    const { data } = await enrollCourse(courseId);
    if (data.code !== 0) {
      throw new Error(data.message || "选课失败");
    }
    notifySuccess("选课成功，已加入我的课程");
    const mine = await listMyCourses();
    if (mine.data.code === 0 && mine.data.data) {
      syncMyCourses(mine.data.data);
    }
    await loadDiscoverCourses();
  } catch (e) {
    notifyError(e, "选课失败，请稍后重试");
  } finally {
    enrollBusyId.value = null;
  }
}

function handleContinueLearning(courseId: number) {
  courseStore.setActiveCourse(courseId);
  router.push(`/learning/${courseId}`);
}

/* ─── 归档课程 ─── */

const archivedItems = ref<CourseItem[]>([]);
const archivedError = ref("");
const archivedLoading = ref(false);
const restoreBusyId = ref<number | null>(null);

async function loadArchivedCourses() {
  archivedError.value = "";
  archivedLoading.value = true;
  try {
    const { data } = await listArchivedCourses();
    if (data.code !== 0 || !data.data) {
      throw new Error(data.message || "归档课程加载失败");
    }
    archivedItems.value = filterArchivedCourses(data.data);
  } catch (e) {
    archivedItems.value = [];
    archivedError.value = e instanceof Error ? e.message : "归档课程加载失败";
  } finally {
    archivedLoading.value = false;
  }
}

/** 恢复归档课程：成功后从归档列表移除，并刷新我的课程 */
async function handleRestore(courseId: number) {
  restoreBusyId.value = courseId;
  try {
    const { data } = await restoreCourse(courseId);
    if (data.code !== 0) {
      throw new Error(data.message || "恢复失败");
    }
    notifySuccess("课程已恢复，可在我的课程中继续使用");
    archivedItems.value = archivedItems.value.filter((course) => course.id !== courseId);
    const mine = await listMyCourses();
    if (mine.data.code === 0 && mine.data.data) {
      syncMyCourses(mine.data.data);
    }
    await loadDiscoverCourses();
  } catch (e) {
    notifyError(e, "恢复失败，请稍后重试");
  } finally {
    restoreBusyId.value = null;
  }
}

/** 切换到归档 tab 时懒加载归档列表 */
function handleTabChange(key: string | number) {
  if (key === "archived") {
    loadArchivedCourses();
  }
}

function handleOpenDetail(courseId: number) {
  router.push(`/courses/${courseId}`);
}

/* ─── 创建课程 ─── */

const createOpen = ref(false);
const creating = ref(false);

function openCreateModal() {
  createOpen.value = true;
}

async function handleCreateCourse(payload: { name: string; description: string }) {
  if (!payload.name) {
    notifyWarning("请填写课程名称");
    return;
  }
  creating.value = true;
  try {
    const { data } = await createCourse(payload.name, payload.description || undefined);
    if (data.code !== 0 || !data.data) {
      throw new Error(data.message || "课程创建失败");
    }
    const created = data.data;
    const mine = await listMyCourses();
    if (mine.data.code === 0 && mine.data.data) {
      syncMyCourses(mine.data.data);
    }
    courseStore.setActiveCourse(created.id);
    notifySuccess("课程创建成功");
    createOpen.value = false;
    router.push("/knowledge");
  } catch (e) {
    notifyError(e, "课程创建失败，请稍后重试");
  } finally {
    creating.value = false;
  }
}

onMounted(() => {
  loadMyCourses();
  loadDiscoverCourses();
});
</script>

<template>
  <div class="course-center">
    <header class="cc-header">
      <div>
        <h1 class="cc-title">课程中心</h1>
        <p class="cc-subtitle">管理我的课程，发现社区中的优质课程。</p>
      </div>
      <a-button type="primary" size="large" class="cc-create-btn" @click="openCreateModal">
        <template #icon><PlusOutlined /></template>
        创建课程
      </a-button>
    </header>

    <a-tabs v-model:activeKey="activeTab" class="cc-tabs" @change="handleTabChange">
      <a-tab-pane key="mine" tab="我的课程">
        <MyCoursesPane
          :courses="myCourses"
          :loading="courseStore.loading"
          :error="myError"
          :discover-error="discoverError"
          :discover-total="discoverTotal"
          @retry="loadMyCourses"
          @reload-discover="loadDiscoverCourses"
          @go-discover="activeTab = 'discover'"
          @create="openCreateModal"
          @open="handleOpenDetail"
          @continue-learning="handleContinueLearning"
        />
      </a-tab-pane>

      <a-tab-pane key="discover" tab="发现课程">
        <DiscoverCoursesPane
          :items="discoverItems"
          :loading="courseStore.discoverLoading"
          :error="discoverError"
          :query="discoverQuery"
          :sort="discoverSort"
          :page="discoverPage"
          :page-size="DISCOVER_PAGE_SIZE"
          :total="discoverTotal"
          :busy-id="enrollBusyId"
          @update:query="discoverQuery = $event"
          @update:sort="discoverSort = $event"
          @search="handleDiscoverSearch"
          @filter-change="handleDiscoverFiltersChange"
          @page-change="handleDiscoverPageChange"
          @retry="loadDiscoverCourses"
          @create="openCreateModal"
          @open="handleOpenDetail"
          @enroll="handleEnroll"
          @continue-learning="handleContinueLearning"
        />
      </a-tab-pane>

      <a-tab-pane key="archived" tab="归档课程">
        <ArchivedCoursesPane
          :items="archivedItems"
          :loading="archivedLoading"
          :error="archivedError"
          :busy-id="restoreBusyId"
          @retry="loadArchivedCourses"
          @open="handleOpenDetail"
          @restore="handleRestore"
        />
      </a-tab-pane>
    </a-tabs>

    <CreateCourseModal
      v-model:open="createOpen"
      :creating="creating"
      @submit="handleCreateCourse"
    />
  </div>
</template>

<style scoped>
.course-center {
  min-height: 100%;
  padding: 24px 28px 40px;
  background:
    radial-gradient(circle at 92% 3%, rgba(45, 140, 94, 0.06), transparent 24%),
    var(--color-bg-page);
}

.cc-header {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 8px;
}

.cc-title {
  margin: 0 0 6px;
  font-size: var(--text-3xl);
  font-weight: 800;
  letter-spacing: -0.02em;
  color: var(--color-text-primary);
}

.cc-subtitle {
  margin: 0;
  font-size: var(--text-base);
  color: var(--color-text-secondary);
}

.cc-create-btn {
  border-radius: var(--radius-md);
}

.cc-tabs :deep(.ant-tabs-nav) {
  margin-bottom: 18px;
}

.cc-tabs :deep(.ant-tabs-tab) {
  font-size: var(--text-md);
}

.cc-tabs :deep(.ant-tabs-tab-active .ant-tabs-tab-btn) {
  color: var(--color-primary-600);
}

.cc-tabs :deep(.ant-tabs-ink-bar) {
  background: var(--color-primary-500);
}

@media (max-width: 768px) {
  .course-center {
    padding: 16px 16px 32px;
  }

  .cc-header {
    flex-direction: column;
    align-items: flex-start;
  }
}
</style>
