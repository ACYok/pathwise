<script setup lang="ts">
/** 课程中心 - 发现课程：搜索/排序工具栏、加载态、空态与分页网格。 */
import { CompassOutlined, PlusOutlined, ReloadOutlined, SearchOutlined } from "@ant-design/icons-vue";
import type { CourseItem, DiscoverCourseSort } from "@/api/courses";
import CourseCard from "@/components/courses/CourseCard.vue";
import CourseStatePanel from "@/components/courses/CourseStatePanel.vue";

const props = defineProps<{
  items: CourseItem[];
  loading: boolean;
  error: string;
  query: string;
  sort: DiscoverCourseSort;
  page: number;
  pageSize: number;
  total: number;
  busyId: number | null;
}>();

const emit = defineEmits<{
  "update:query": [value: string];
  "update:sort": [value: DiscoverCourseSort];
  search: [value: string];
  "filter-change": [];
  "page-change": [page: number];
  retry: [];
  create: [];
  open: [courseId: number];
  enroll: [courseId: number];
  "continue-learning": [courseId: number];
}>();

function handleSortChange(event: { target?: { value?: string | number } }) {
  const value = event?.target?.value;
  if (value === "learners" || value === "updated") {
    emit("update:sort", value);
  }
  emit("filter-change");
}

function handleSearch(value: string) {
  emit("search", value.trim());
}
</script>

<template>
  <div class="discover-panel">
    <div class="discover-toolbar">
      <a-input-search
        :value="props.query"
        class="discover-search"
        placeholder="搜索课程名称或简介"
        allow-clear
        @update:value="emit('update:query', $event)"
        @search="handleSearch"
      />
      <a-radio-group
        :value="props.sort"
        button-style="solid"
        @change="handleSortChange"
      >
        <a-radio-button value="learners">学员最多</a-radio-button>
        <a-radio-button value="updated">最近更新</a-radio-button>
      </a-radio-group>
    </div>

    <a-spin :spinning="loading" class="cc-spin">
      <CourseStatePanel v-if="error" title="发现页加载失败" :level="3" variant="error">
        <template #icon><ReloadOutlined /></template>
        <p>{{ error }}</p>
        <a-button type="primary" @click="$emit('retry')">重新加载</a-button>
      </CourseStatePanel>

      <CourseStatePanel
        v-else-if="!loading && !items.length"
        :title="props.query.trim() ? '暂无更多社区课程' : '还没有课程'"
        :level="3"
      >
        <template #icon>
          <SearchOutlined v-if="props.query.trim()" />
          <CompassOutlined v-else />
        </template>
        <p v-if="props.query.trim()">
          没有找到与「{{ props.query.trim() }}」匹配的课程，换个关键词试试。
        </p>
        <template v-else>
          <p>社区中还没有公开课程，创建第一门课程分享给大家。</p>
          <a-button type="primary" @click="$emit('create')">
            <template #icon><PlusOutlined /></template>
            创建第一门课程
          </a-button>
        </template>
      </CourseStatePanel>

      <template v-else-if="items.length">
        <div class="cc-grid">
          <CourseCard
            v-for="course in items"
            :key="course.id"
            :course="course"
            mode="discover"
            :busy="busyId === course.id"
            @open="$emit('open', course.id)"
            @enroll="$emit('enroll', course.id)"
            @continue-learning="$emit('continue-learning', course.id)"
          />
        </div>
        <div v-if="total > pageSize" class="discover-pagination">
          <a-pagination
            :current="page"
            :page-size="pageSize"
            :total="total"
            :show-size-changer="false"
            @change="$emit('page-change', $event)"
          />
        </div>
      </template>
    </a-spin>
  </div>
</template>

<style scoped>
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

.cc-spin :deep(.ant-spin-container) {
  min-height: 320px;
}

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
</style>
