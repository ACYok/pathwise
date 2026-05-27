<script setup lang="ts">
import { ref, onMounted } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  ArrowLeftOutlined,
  FileTextOutlined,
  ApartmentOutlined,
  FormOutlined,
  VideoCameraOutlined,
  CodeOutlined,
  ClockCircleOutlined,
  BookOutlined,
} from "@ant-design/icons-vue";
import { message } from "ant-design-vue";
import {
  getCurrentPath,
  evaluateNode,
  completeBranch,
} from "@/api/path";
import type { PathNode } from "@/api/path";

const route = useRoute();
const router = useRouter();

const courseId = Number(route.params.courseId) || 1;
const nodeId = Number(route.params.nodeId);
const isBranch = route.query.branch === "1";

const node = ref<PathNode | null>(null);
const branchId = ref<number | null>(null);
const loading = ref(false);
const showEval = ref(false);
const evaluating = ref(false);
const completingBranch = ref(false);

const categoryColors: Record<string, string> = {
  concept: "blue", technique: "cyan", algorithm: "purple", theory: "orange", tool: "green",
};
const categoryLabels: Record<string, string> = {
  concept: "概念", technique: "技术", algorithm: "算法", theory: "理论", tool: "工具",
};

const resourceTypes = [
  { key: "doc", label: "讲解文档", icon: FileTextOutlined, color: "#1890ff" },
  { key: "mindmap", label: "思维导图", icon: ApartmentOutlined, color: "#722ed1" },
  { key: "quiz", label: "练习题", icon: FormOutlined, color: "#fa8c16" },
  { key: "video", label: "教学视频", icon: VideoCameraOutlined, color: "#eb2f96" },
  { key: "code", label: "代码案例", icon: CodeOutlined, color: "#52c41a" },
];

onMounted(async () => {
  loading.value = true;
  try {
    const { data } = await getCurrentPath(courseId);
    if (data.code === 0 && data.data) {
      const found = data.data.nodes.find((n: PathNode) => n.id === nodeId);
      if (found) {
        node.value = found;
        branchId.value = found.branch_id;
      }
    }
  } catch { /* ignore */ } finally { loading.value = false; }
});

function goBack() {
  router.push(`/learning/${courseId}`);
}

async function handleEvaluate(result: string) {
  evaluating.value = true;
  try {
    const { data } = await evaluateNode(nodeId, result);
    if (data.code === 0) {
      if (result === "passed") {
        message.success("评价通过！节点已完成");
      } else {
        message.info("已创建补强分支，返回路径页查看");
      }
      goBack();
    } else {
      message.error(data.message || "操作失败");
    }
  } catch { message.error("请求失败"); } finally { evaluating.value = false; }
}

async function handleCompleteBranch() {
  if (!branchId.value) return;
  completingBranch.value = true;
  try {
    const { data } = await completeBranch(branchId.value);
    if (data.code === 0) {
      message.success("巩固完成，返回路径页重新评价");
      goBack();
    } else {
      message.error(data.message || "操作失败");
    }
  } catch { message.error("请求失败"); } finally { completingBranch.value = false; }
}
</script>

<template>
  <div class="study-root">
    <a-spin :spinning="loading">
      <!-- 顶部导航 -->
      <div class="study-topbar">
        <a-button type="text" @click="goBack">
          <ArrowLeftOutlined /> 返回学习路径
        </a-button>
      </div>

      <!-- 节点信息 -->
      <a-card v-if="node" class="info-card" size="small">
        <div class="info-header">
          <BookOutlined style="font-size: 24px; color: #1890ff;" />
          <div class="info-title">
            <h2>{{ node.knowledge_node_name }}</h2>
            <a-space>
              <a-tag v-if="node.category" :color="categoryColors[node.category] || 'default'">
                {{ categoryLabels[node.category] || node.category }}
              </a-tag>
              <a-tag v-if="isBranch" color="warning">巩固练习</a-tag>
            </a-space>
          </div>
        </div>
        <p v-if="node.description" class="info-desc">{{ node.description }}</p>
        <div class="info-meta">
          <ClockCircleOutlined />
          <span>建议学习时长：{{ node.suggested_duration_minutes }} 分钟</span>
        </div>
      </a-card>

      <!-- 学习资源 -->
      <div v-if="node" class="resource-section">
        <h3 class="section-title">学习资源</h3>
        <a-row :gutter="[12, 12]">
          <a-col v-for="res in resourceTypes" :key="res.key" :xs="12" :sm="8" :md="8">
            <a-card class="resource-card" size="small" hoverable>
              <div class="res-icon" :style="{ color: res.color }">
                <component :is="res.icon" />
              </div>
              <div class="res-label">{{ res.label }}</div>
              <div class="res-placeholder">资源生成中，敬请期待...</div>
            </a-card>
          </a-col>
        </a-row>
      </div>

      <!-- 评价区（主干节点） -->
      <a-card v-if="node && !isBranch" class="eval-card">
        <template v-if="!showEval">
          <a-button type="primary" size="large" block @click="showEval = true">
            我已完成学习
          </a-button>
        </template>
        <template v-else>
          <div class="eval-area">
            <div class="eval-question">请评价你对本知识点的掌握程度：</div>
            <a-space size="large">
              <a-button
                type="primary"
                size="large"
                :loading="evaluating"
                @click="handleEvaluate('passed')"
              >
                已掌握，进入下一节点
              </a-button>
              <a-button
                size="large"
                :loading="evaluating"
                @click="handleEvaluate('need_reinforce')"
              >
                不牢固，需要巩固
              </a-button>
            </a-space>
          </div>
        </template>
      </a-card>

      <!-- 分支节点：巩固按钮 -->
      <a-card v-if="node && isBranch" class="eval-card">
        <div class="branch-area">
          <a-alert
            type="warning"
            message="巩固练习"
            description="本节点为补强分支，请认真学习巩固内容后点击下方按钮完成。"
            show-icon
            style="margin-bottom: 16px;"
          />
          <a-button
            type="primary"
            size="large"
            block
            :loading="completingBranch"
            @click="handleCompleteBranch"
          >
            已完成巩固，返回路径页重新评价
          </a-button>
        </div>
      </a-card>
    </a-spin>
  </div>
</template>

<style scoped>
.study-root {
  max-width: 900px;
  margin: 0 auto;
}

.study-topbar {
  margin-bottom: 16px;
}

.info-card {
  margin-bottom: 16px;
  border-radius: 10px;
  border-left: 4px solid #1890ff;
}

.info-header {
  display: flex;
  align-items: flex-start;
  gap: 16px;
  margin-bottom: 8px;
}

.info-title h2 {
  margin: 0 0 4px 0;
  font-size: 20px;
}

.info-desc {
  color: #555;
  font-size: 14px;
  line-height: 1.6;
  margin: 8px 0;
}

.info-meta {
  color: #999;
  font-size: 13px;
  display: flex;
  align-items: center;
  gap: 6px;
}

.section-title {
  font-size: 16px;
  font-weight: 600;
  margin-bottom: 12px;
}

.resource-section {
  margin-bottom: 24px;
}

.resource-card {
  text-align: center;
  border-radius: 8px;
  transition: box-shadow 0.2s;
}

.resource-card:hover {
  box-shadow: 0 3px 12px rgba(0,0,0,0.08);
}

.res-icon {
  font-size: 28px;
  margin-bottom: 8px;
}

.res-label {
  font-size: 14px;
  font-weight: 500;
  margin-bottom: 4px;
}

.res-placeholder {
  font-size: 12px;
  color: #bbb;
}

.eval-card {
  text-align: center;
  border-radius: 10px;
}

.eval-area {
  padding: 8px 0;
}

.eval-question {
  font-size: 15px;
  color: #333;
  margin-bottom: 16px;
}

.branch-area {
  padding: 0;
}
</style>
