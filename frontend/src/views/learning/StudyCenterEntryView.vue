<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { BookOutlined } from "@ant-design/icons-vue";
import { getCurrentPath, type PathNode } from "@/api/path";
import { buildNodeStudyLocation } from "@/lib/learningNodeMode";
import { useCourseStore } from "@/stores/course";

const router = useRouter();
const courseStore = useCourseStore();
const loading = ref(true);
const empty = ref(false);
const noCourse = ref(false);
const courseError = ref(false);
const activeCourseId = ref<number | null>(null);

function goToCourses() {
  router.push("/courses");
}

function findCurrentNode(nodes: PathNode[]) {
  return nodes.find((node) => node.status === "active" || node.status === "branching")
    || nodes.find((node) => node.status !== "locked" && node.status !== "passed" && node.status !== "completed")
    || nodes.find((node) => node.status === "passed" || node.status === "completed");
}

async function loadEntry() {
  loading.value = true;
  empty.value = false;
  noCourse.value = false;
  courseError.value = false;
  try {
    const courseId = await courseStore.ensureActiveCourseId();
    activeCourseId.value = courseId;
    if (!courseId) {
      courseError.value = courseStore.coursesError;
      noCourse.value = !courseError.value;
      loading.value = false;
      empty.value = true;
      return;
    }
    const { data } = await getCurrentPath(courseId);
    const current = data.code === 0 && data.data ? findCurrentNode(data.data.nodes) : null;
    if (current) {
      router.replace(buildNodeStudyLocation(courseId, current));
      return;
    }
  } catch {
    // The empty state below gives the user a stable recovery path.
  }
  loading.value = false;
  empty.value = true;
}

onMounted(loadEntry);
</script>

<template>
  <div class="entry-page">
    <a-spin v-if="loading" size="large" tip="正在进入智径课堂..." />
    <div v-else-if="empty" class="entry-card">
      <BookOutlined class="entry-icon" />
      <template v-if="courseError">
        <h2>课程列表加载失败</h2>
        <p>请检查网络连接后重试。</p>
        <a-button type="primary" size="large" :loading="loading" @click="loadEntry">
          重新加载
        </a-button>
      </template>
      <template v-else-if="noCourse">
        <h2>还没有选择课程</h2>
        <p>请先去课程中心创建或选择课程，再进入智径课堂。</p>
        <a-button type="primary" size="large" @click="goToCourses">
          去课程中心
        </a-button>
      </template>
      <template v-else>
        <h2>还没有进行中的学习内容</h2>
        <p>请先在课程学习中生成路径并选择一个知识点。</p>
        <a-button type="primary" size="large" @click="router.push(activeCourseId ? `/learning/${activeCourseId}` : '/knowledge')">
          前往课程学习
        </a-button>
      </template>
    </div>
  </div>
</template>

<style scoped>
.entry-page {
  min-height: calc(100vh - var(--header-height));
  display: grid;
  place-items: center;
  padding: 32px;
}
.entry-card {
  width: min(480px, 100%);
  padding: 56px 36px;
  text-align: center;
  background: #fff;
  border: 1px solid var(--color-border-light);
  border-radius: 16px;
  box-shadow: var(--shadow-md);
}
.entry-icon {
  margin-bottom: 18px;
  color: var(--color-primary-500);
  font-size: 52px;
}
.entry-card h2 { margin: 0 0 10px; }
.entry-card p { margin: 0 0 26px; color: var(--color-text-secondary); }
</style>
