<script setup lang="ts">
/**
 * 课程中心：我的课程 / 发现课程 / 归档课程
 * - 我的课程：我创建的或已选课的课程（不含归档），支持继续学习与创建课程
 * - 发现课程：公开已发布的社区课程，支持搜索、排序与分页，可直接选课
 * - 归档课程：创建者归档的课程，支持恢复
 * 路径：/courses
 */
import { onMounted, reactive, ref } from "vue";
import { useRouter } from "vue-router";
import {
  BookOutlined,
  CompassOutlined,
  PlusOutlined,
  ReloadOutlined,
  SearchOutlined,
} from "@ant-design/icons-vue";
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
import CourseCard from "@/components/courses/CourseCard.vue";
import { filterArchivedCourses, filterMyCourses } from "@/lib/coursePresentation";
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
const createForm = reactive({ name: "", description: "" });

function openCreateModal() {
  createForm.name = "";
  createForm.description = "";
  createOpen.value = true;
}

async function handleCreateCourse() {
  if (!createForm.name.trim()) {
    notifyWarning("请填写课程名称");
    return;
  }
  creating.value = true;
  try {
    const { data } = await createCourse(createForm.name.trim(), createForm.description.trim() || undefined);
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
      <!-- ═══════ 我的课程 ═══════ -->
      <a-tab-pane key="mine" tab="我的课程">
        <a-spin :spinning="courseStore.loading" class="cc-spin">
          <section v-if="myError" class="cc-state error" role="alert">
            <div class="state-icon"><ReloadOutlined /></div>
            <h3>我的课程加载失败</h3>
            <p>{{ myError }}</p>
            <a-button type="primary" @click="loadMyCourses">重新加载</a-button>
          </section>

          <section v-else-if="!courseStore.loading && !myCourses.length" class="cc-state">
            <div class="state-icon"><BookOutlined /></div>
            <h3>还没有加入课程</h3>
            <p v-if="discoverError">发现页暂时加载失败，请稍后重试。</p>
            <p v-else-if="discoverTotal > 0">去发现页挑选一门感兴趣的课程开始学习。</p>
            <p v-else>创建第一门课程，导入教材即可构建专属知识体系。</p>
            <a-button v-if="discoverError" type="primary" @click="loadDiscoverCourses">
              <template #icon><ReloadOutlined /></template>
              重新加载发现页
            </a-button>
            <a-button v-else-if="discoverTotal > 0" type="primary" @click="activeTab = 'discover'">
              <template #icon><CompassOutlined /></template>
              去发现
            </a-button>
            <a-button v-else type="primary" @click="openCreateModal">
              <template #icon><PlusOutlined /></template>
              创建第一门课程
            </a-button>
          </section>

          <div v-else-if="myCourses.length" class="cc-grid">
            <CourseCard
              v-for="course in myCourses"
              :key="course.id"
              :course="course"
              mode="mine"
              @open="handleOpenDetail"
              @continue-learning="handleContinueLearning"
            />
          </div>
        </a-spin>
      </a-tab-pane>

      <!-- ═══════ 发现课程 ═══════ -->
      <a-tab-pane key="discover" tab="发现课程">
        <div class="discover-toolbar">
          <a-input-search
            v-model:value="discoverQuery"
            class="discover-search"
            placeholder="搜索课程名称或简介"
            allow-clear
            @search="handleDiscoverSearch"
          />
          <a-radio-group
            v-model:value="discoverSort"
            button-style="solid"
            @change="handleDiscoverFiltersChange"
          >
            <a-radio-button value="learners">学员最多</a-radio-button>
            <a-radio-button value="updated">最近更新</a-radio-button>
          </a-radio-group>
        </div>

        <a-spin :spinning="courseStore.discoverLoading" class="cc-spin">
          <section v-if="discoverError" class="cc-state error" role="alert">
            <div class="state-icon"><ReloadOutlined /></div>
            <h3>发现页加载失败</h3>
            <p>{{ discoverError }}</p>
            <a-button type="primary" @click="loadDiscoverCourses">重新加载</a-button>
          </section>

          <section v-else-if="!courseStore.discoverLoading && !discoverItems.length" class="cc-state">
            <template v-if="discoverQuery.trim()">
              <div class="state-icon"><SearchOutlined /></div>
              <h3>暂无更多社区课程</h3>
              <p>没有找到与「{{ discoverQuery.trim() }}」匹配的课程，换个关键词试试。</p>
            </template>
            <template v-else>
              <div class="state-icon"><CompassOutlined /></div>
              <h3>还没有课程</h3>
              <p>社区中还没有公开课程，创建第一门课程分享给大家。</p>
              <a-button type="primary" @click="openCreateModal">
                <template #icon><PlusOutlined /></template>
                创建第一门课程
              </a-button>
            </template>
          </section>

          <template v-else-if="discoverItems.length">
            <div class="cc-grid">
              <CourseCard
                v-for="course in discoverItems"
                :key="course.id"
                :course="course"
                mode="discover"
                :busy="enrollBusyId === course.id"
                @open="handleOpenDetail"
                @enroll="handleEnroll"
                @continue-learning="handleContinueLearning"
              />
            </div>
            <div v-if="discoverTotal > DISCOVER_PAGE_SIZE" class="discover-pagination">
              <a-pagination
                :current="discoverPage"
                :page-size="DISCOVER_PAGE_SIZE"
                :total="discoverTotal"
                :show-size-changer="false"
                @change="handleDiscoverPageChange"
              />
            </div>
          </template>
        </a-spin>
      </a-tab-pane>
      <!-- ═══════ 归档课程 ═══════ -->
      <a-tab-pane key="archived" tab="归档课程">
        <a-spin :spinning="archivedLoading" class="cc-spin">
          <section v-if="archivedError" class="cc-state error" role="alert">
            <div class="state-icon"><ReloadOutlined /></div>
            <h3>归档课程加载失败</h3>
            <p>{{ archivedError }}</p>
            <a-button type="primary" @click="loadArchivedCourses">重新加载</a-button>
          </section>

          <section v-else-if="!archivedLoading && !archivedItems.length" class="cc-state">
            <div class="state-icon"><BookOutlined /></div>
            <h3>暂无归档课程</h3>
            <p>归档后的课程会出现在这里，可随时恢复继续使用。</p>
          </section>

          <div v-else-if="archivedItems.length" class="cc-grid">
            <CourseCard
              v-for="course in archivedItems"
              :key="course.id"
              :course="course"
              mode="archived"
              :busy="restoreBusyId === course.id"
              @open="handleOpenDetail"
              @restore="handleRestore"
            />
          </div>
        </a-spin>
      </a-tab-pane>
    </a-tabs>

    <!-- ═══════ 创建课程 ═══════ -->
    <a-modal
      v-model:open="createOpen"
      title="创建课程"
      :confirm-loading="creating"
      ok-text="创建"
      cancel-text="取消"
      @ok="handleCreateCourse"
    >
      <a-form layout="vertical" class="create-form">
        <a-form-item label="课程名称" required>
          <a-input
            v-model:value="createForm.name"
            :maxlength="50"
            placeholder="例如：机器学习导论"
            @press-enter="handleCreateCourse"
          />
        </a-form-item>
        <a-form-item label="课程简介">
          <a-textarea
            v-model:value="createForm.description"
            :maxlength="500"
            :rows="4"
            placeholder="介绍一下这门课程的内容与适合人群（可选）"
          />
        </a-form-item>
      </a-form>
    </a-modal>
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

.cc-spin :deep(.ant-spin-container) {
  min-height: 320px;
}

/* ─── 工具栏 ─── */
.discover-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 14px;
  margin-bottom: 18px;
}

.discover-search {
  width: min(340px, 100%);
}

/* ─── 卡片网格 ─── */
.cc-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 16px;
}

.discover-pagination {
  display: flex;
  justify-content: center;
  margin-top: 24px;
}

/* ─── 空状态 / 错误状态 ─── */
.cc-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 56px 24px;
  text-align: center;
  background: var(--color-bg-card);
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-xl);
}

.cc-state h3 {
  margin: 6px 0 0;
  font-size: var(--text-lg);
  color: var(--color-text-primary);
}

.cc-state p {
  margin: 0 0 10px;
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  max-width: 420px;
}

.state-icon {
  width: 56px;
  height: 56px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: var(--color-primary-50);
  color: var(--color-primary-500);
  font-size: 26px;
}

.cc-state.error {
  border-color: #f1d1c4;
}

.cc-state.error .state-icon {
  background: var(--color-error-light);
  color: var(--color-error);
}

/* ─── 创建课程表单 ─── */
.create-form {
  margin-top: 8px;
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
