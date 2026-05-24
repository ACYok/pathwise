<script setup lang="ts">
import { ref, onMounted, onUnmounted } from "vue";
import { message } from "ant-design-vue";
import { UploadOutlined, SearchOutlined, FilePdfOutlined } from "@ant-design/icons-vue";
import {
  uploadMaterial,
  searchKnowledge,
  listMaterials,
  type MaterialItem,
  type ChunkResult,
} from "@/api/knowledge";

const materials = ref<MaterialItem[]>([]);
const searchQuery = ref("");
const searchResults = ref<ChunkResult[]>([]);
const searching = ref(false);
const uploading = ref(false);
let pollTimer: ReturnType<typeof setInterval> | null = null;

onMounted(async () => {
  await refreshMaterials();
  pollTimer = setInterval(refreshMaterials, 5000);
});

onUnmounted(() => {
  if (pollTimer) clearInterval(pollTimer);
});

async function refreshMaterials() {
  try {
    const { data } = await listMaterials();
    if (data.code === 0 && data.data) {
      materials.value = data.data;
    }
  } catch {
    // ignore
  }
}

async function handleUpload(info: any) {
  const file = info.file as File;
  if (!file) return;
  uploading.value = true;
  try {
    const { data } = await uploadMaterial(file);
    if (data.code === 0 && data.data) {
      message.success(`上传成功，解析为 ${data.data.chunk_count} 个片段`);
      await refreshMaterials();
    } else {
      message.error(data.message || "上传失败");
    }
  } catch (err: any) {
    message.error(err.response?.data?.message || "上传失败");
  } finally {
    uploading.value = false;
  }
}

async function handleSearch() {
  const q = searchQuery.value.trim();
  if (!q) return;
  searching.value = true;
  try {
    const { data } = await searchKnowledge(q);
    if (data.code === 0 && data.data) {
      searchResults.value = data.data;
    }
  } catch (err: any) {
    message.error(err.response?.data?.message || "搜索失败");
  } finally {
    searching.value = false;
  }
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

const statusMap: Record<string, string> = {
  uploaded: "排队中",
  parsing: "MinerU 解析中",
  completed: "已完成",
  failed: "解析失败",
};
</script>

<template>
  <div class="kb-root">
    <h2 style="margin-bottom:20px">课程知识库</h2>

    <!-- 上传区域 -->
    <a-card title="上传教材" style="margin-bottom:20px">
      <a-upload-dragger
        :multiple="false"
        accept=".pdf"
        :show-upload-list="false"
        :custom-request="handleUpload"
      >
        <p class="upload-icon"><UploadOutlined style="font-size:40px;color:#999" /></p>
        <p class="upload-text">点击或拖拽 PDF 文件到此区域上传</p>
        <p class="upload-hint">支持 PDF 格式教材文件，上传后将自动解析和向量化</p>
      </a-upload-dragger>
      <a-progress v-if="uploading" :percent="100" status="active" style="margin-top:12px" />
    </a-card>

    <!-- 文件列表 -->
    <a-card title="已上传文件" style="margin-bottom:20px">
      <a-table :dataSource="materials" :pagination="false" row-key="id" size="small">
        <a-table-column title="文件名">
          <template #default="{ record }">
            <FilePdfOutlined style="color:#ff4d4f;margin-right:6px" />
            {{ record.file_name }}
          </template>
        </a-table-column>
        <a-table-column title="大小" data-index="file_size">
          <template #default="{ record }">{{ formatSize(record.file_size) }}</template>
        </a-table-column>
        <a-table-column title="状态" data-index="status">
          <template #default="{ record }">
            <a-tag :color="record.status === 'completed' ? 'green' : record.status === 'failed' ? 'red' : 'blue'">
              {{ statusMap[record.status] || record.status }}
            </a-tag>
          </template>
        </a-table-column>
      </a-table>
      <a-empty v-if="materials.length === 0" description="暂无上传文件" />
    </a-card>

    <!-- 搜索区 -->
    <a-card title="知识检索">
      <a-input-search
        v-model:value="searchQuery"
        placeholder="输入知识点关键词搜索..."
        enter-button="搜索"
        size="large"
        :loading="searching"
        @search="handleSearch"
      />
      <div style="margin-top:16px">
        <a-card
          v-for="item in searchResults"
          :key="item.chunk_id"
          size="small"
          style="margin-bottom:8px"
        >
          <div class="result-header">
            <a-tag color="blue">{{ item.material_name }}</a-tag>
            <span v-if="item.page_range" class="page-info">页码: {{ item.page_range }}</span>
            <span class="score">相关度: {{ (item.score * 100).toFixed(0) }}%</span>
          </div>
          <div class="result-content" v-html="item.content.replace(/\*\*(.+?)\*\*/g, '<mark>$1</mark>')" />
        </a-card>
        <a-empty v-if="searchResults.length === 0 && searchQuery" description="未找到相关内容" />
      </div>
    </a-card>
  </div>
</template>

<style scoped>
.kb-root {
  max-width: 900px;
  margin: 0 auto;
}
.upload-icon {
  margin-bottom: 8px;
}
.upload-text {
  font-size: 15px;
  color: #333;
}
.upload-hint {
  font-size: 12px;
  color: #999;
}
.result-header {
  display: flex;
  gap: 16px;
  align-items: center;
  margin-bottom: 8px;
}
.page-info {
  font-size: 12px;
  color: #999;
}
.score {
  font-size: 12px;
  color: #52c41a;
}
.result-content {
  font-size: 13px;
  line-height: 1.7;
  color: #555;
}
.result-content :deep(mark) {
  background: #fff3cd;
  padding: 1px 4px;
  border-radius: 2px;
}
</style>
