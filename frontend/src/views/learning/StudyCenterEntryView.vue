<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { BookOutlined } from "@ant-design/icons-vue";
import { getCurrentPath, type PathNode } from "@/api/path";

const router = useRouter();
const loading = ref(true);
const empty = ref(false);

function findCurrentNode(nodes: PathNode[]) {
  return nodes.find((node) => node.status === "active" || node.status === "branching")
    || nodes.find((node) => node.status !== "locked" && node.status !== "passed" && node.status !== "completed")
    || nodes.find((node) => node.status === "passed" || node.status === "completed");
}

onMounted(async () => {
  try {
    const { data } = await getCurrentPath(1);
    const current = data.code === 0 && data.data ? findCurrentNode(data.data.nodes) : null;
    if (current) {
      router.replace(`/learning/1/node/${current.id}`);
      return;
    }
  } catch {
    // The empty state below gives the user a stable recovery path.
  }
  loading.value = false;
  empty.value = true;
});
</script>

<template>
  <div class="entry-page">
    <a-spin v-if="loading" size="large" tip="正在进入学习中心..." />
    <div v-else-if="empty" class="entry-card">
      <BookOutlined class="entry-icon" />
      <h2>还没有进行中的学习内容</h2>
      <p>请先在课程学习中生成路径并选择一个知识点。</p>
      <a-button type="primary" size="large" @click="router.push('/learning/1')">
        前往课程学习
      </a-button>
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
