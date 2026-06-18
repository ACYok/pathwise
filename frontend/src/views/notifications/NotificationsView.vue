<script setup lang="ts">
import { ref, onMounted } from "vue";
import {
  BellOutlined, CheckCircleOutlined, InfoCircleOutlined,
  WarningOutlined, RocketOutlined, TrophyOutlined,
} from "@ant-design/icons-vue";
import { getFeedbackEvents, type FeedbackEvent } from "@/api/feedback";
import { useCourseStore } from "@/stores/course";

const courseStore = useCourseStore();
const events = ref<FeedbackEvent[]>([]);
const loading = ref(true);

const eventTypeMap: Record<string, { icon: any; color: string; label: string }> = {
  node_passed: { icon: CheckCircleOutlined, color: "#2d8c5e", label: "节点通过" },
  node_unlocked: { icon: RocketOutlined, color: "#3b82f6", label: "节点解锁" },
  resource_generated: { icon: InfoCircleOutlined, color: "#f0ad4e", label: "资源生成" },
  profile_updated: { icon: InfoCircleOutlined, color: "#7c3aed", label: "画像更新" },
  assessment_completed: { icon: TrophyOutlined, color: "#c7512e", label: "评估完成" },
  feedback_applied: { icon: CheckCircleOutlined, color: "#2d8c5e", label: "反馈生效" },
};

function formatTime(dateStr: string): string {
  const diff = Date.now() - new Date(dateStr).getTime();
  if (diff < 60000) return "刚刚";
  if (diff < 3600000) return `${Math.floor(diff / 60000)}分钟前`;
  if (diff < 86400000) return `${Math.floor(diff / 3600000)}小时前`;
  return `${Math.floor(diff / 86400000)}天前`;
}

onMounted(async () => {
  try {
    const courseId = await courseStore.ensureActiveCourseId();
    if (!courseId) return;
    const res = await getFeedbackEvents(courseId, 50);
    if (res.data.code === 0) {
      events.value = res.data.data?.events || [];
    }
  } catch (e) { console.warn("[NotificationsView] fetchEvents error", e); } finally { loading.value = false; }
});
</script>

<template>
  <div class="notif-root">
    <h2 class="page-title">通知中心</h2>

    <a-spin :spinning="loading">
      <div v-if="events.length > 0" class="notif-list">
        <div v-for="event in events" :key="event.id" class="notif-item">
          <div class="notif-icon" :style="{ background: (eventTypeMap[event.event_type]?.color || '#999') + '15' }">
            <component
              :is="eventTypeMap[event.event_type]?.icon || InfoCircleOutlined"
              :style="{ color: eventTypeMap[event.event_type]?.color || '#999', fontSize: '18px' }"
            />
          </div>
          <div class="notif-body">
            <span class="notif-label">{{ eventTypeMap[event.event_type]?.label || event.event_type }}</span>
            <span class="notif-desc">{{ event.result_data?.summary || event.event_type }}</span>
          </div>
          <span class="notif-time">{{ formatTime(event.created_at) }}</span>
        </div>
      </div>

      <div v-else class="notif-empty">
        <BellOutlined style="font-size: 56px; color: #d9d9d9; margin-bottom: 16px;" />
        <h3>暂无通知</h3>
        <p>资源生成完成、评估结果、系统公告等将在此显示</p>
      </div>
    </a-spin>
  </div>
</template>

<style scoped>
.notif-root {
  max-width: var(--space-content-max-width);
  margin: 0 auto;
}

.page-title {
  font-size: var(--text-2xl);
  margin-bottom: 24px;
  color: var(--color-text-primary);
}

.notif-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.notif-item {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 16px 20px;
  background: var(--color-bg-card);
  border-radius: var(--radius-lg);
  border: 1px solid var(--color-border-light);
  transition: all var(--transition-fast);
}

.notif-item:hover {
  border-color: var(--color-border);
  box-shadow: var(--shadow-sm);
}

.notif-icon {
  width: 40px;
  height: 40px;
  border-radius: var(--radius-md);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.notif-body {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.notif-label {
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--color-text-primary);
}

.notif-desc {
  font-size: var(--text-xs);
  color: var(--color-text-secondary);
  margin-top: 2px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.notif-time {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  flex-shrink: 0;
}

.notif-empty {
  text-align: center;
  padding: 80px 24px;
  color: var(--color-text-muted);
}

.notif-empty h3 {
  margin: 0 0 8px;
  color: var(--color-text-secondary);
}

.notif-empty p {
  margin: 0;
}
</style>
