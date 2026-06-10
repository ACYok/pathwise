<script setup lang="ts">
import { ref, computed, onMounted } from "vue";
import { useRouter } from "vue-router";
import {
  RightOutlined, FireOutlined, TrophyOutlined,
  CalendarOutlined, RiseOutlined, ArrowRightOutlined, ClockCircleOutlined,
} from "@ant-design/icons-vue";
import client from "@/api/client";
import type { ApiResponse } from "@/types/auth";
import { useAuthStore } from "@/stores/auth";
import { useProfileStore } from "@/stores/profile";
import { useCourseStore } from "@/stores/course";
import { getCurrentPath, getCourseProgress, type CourseProgress } from "@/api/path";
import { getCourseAssessment, type CourseAssessmentResult } from "@/api/assessment";
import { listMaterials } from "@/api/knowledge";
import { getGraphData } from "@/api/knowledgeGraph";
import { getFeedbackEvents } from "@/api/feedback";

const router = useRouter();
const authStore = useAuthStore();
const profileStore = useProfileStore();
const courseStore = useCourseStore();

const loading = ref(true);
const progress = ref<CourseProgress | null>(null);
const assessment = ref<CourseAssessmentResult | null>(null);
const materialCount = ref(0);
const hasGraph = ref(false);
const activeNode = ref<any>(null);
const todaySeconds = ref(0);
const weeklySummary = ref({ days: 0, seconds: 0, nodes: 0 });
const hasProfile = computed(() => profileStore.hasProfile);

const isNewUser = computed(() => !hasProfile.value && !progress.value);
const streakDays = ref(0);

const greeting = computed(() => {
  const h = new Date().getHours();
  if (h < 12) return "早上好"; if (h < 18) return "下午好"; return "晚上好";
});

const progressPercent = computed(() => {
  if (!progress.value || progress.value.total_nodes_count === 0) return 0;
  return Math.round((progress.value.completed_nodes_count / progress.value.total_nodes_count) * 100);
});

const todayHours = computed(() => {
  if (todaySeconds.value < 60) return "—";
  const m = Math.floor(todaySeconds.value / 60);
  if (m < 60) return `${m}分钟`;
  return `${(m / 60).toFixed(1)}小时`;
});

const weeklyHours = computed(() => {
  if (weeklySummary.value.seconds < 60) return "—";
  return `${(weeklySummary.value.seconds / 3600).toFixed(1)}h`;
});

const guideSteps = computed(() => [
  { num: "01", title: "采集画像", desc: "与 AI 导师对话，让系统了解你的学习背景与目标", path: "/profile/chat", done: hasProfile.value, icon: "🎯" },
  { num: "02", title: "上传教材", desc: "拖拽课程 PDF，自动解析并构建知识库", path: "/knowledge", done: materialCount.value > 0, icon: "📚" },
  { num: "03", title: "构建图谱", desc: "AI 自动抽取知识点关系，生成可视化知识网络", path: "/knowledge-graph", done: hasGraph.value, icon: "🔗" },
  { num: "04", title: "开始学习", desc: "系统为你规划个性化路径，开启高效学习之旅", path: `/learning/${courseStore.activeCourseId}`, done: progress.value !== null, icon: "🗺️" },
]);

const ringCircumference = 2 * Math.PI * 46;

const todayStr = new Date().toISOString().slice(0, 10);

// 每日目标
const dailyGoal = ref(Number(localStorage.getItem("dailyGoal") || 3));
const editingGoal = ref(false);
function saveGoal(val: number) {
  dailyGoal.value = Math.max(1, Math.min(10, val || 3));
  localStorage.setItem("dailyGoal", String(dailyGoal.value));
  editingGoal.value = false;
}
const todayProgress = computed(() => progress.value?.completed_nodes_count ?? 0);
const totalNodes = computed(() => progress.value?.total_nodes_count ?? 1);
const goalPercent = computed(() => Math.min(100, Math.round((todayProgress.value / Math.max(1, totalNodes.value)) * 100)));

// 待复习数量
const wrongCount = ref(0);
const weakCount = computed(() => assessment.value?.weakness_areas?.length ?? 0);
const calendarData = ref<any[]>([]);

// 学习建议（轮换）
const tips = [
  "间隔重复是长期记忆的关键——学完一个节点后，隔天复习效果最好。",
  "费曼学习法：试着把刚学的概念讲给一个完全不懂的人听。",
  "番茄工作法：25 分钟专注学习 + 5 分钟休息，保持高效。",
  "先看思维导图建立全局框架，再深入细节，事半功倍。",
  "动手写代码比只看不练记忆深刻 10 倍。",
  "学完一个节点立即做几道练习题，巩固效果远超课后复习。",
];
const tipIndex = ref(Math.floor(Math.random() * tips.length));
const currentTip = computed(() => tips[tipIndex.value]);

// 快捷入口
const shortcuts = [
  { icon: "🗺️", label: "继续学习", path: `/learning/${courseStore.activeCourseId}` },
  { icon: "💬", label: "智能辅导", path: "/tutor" },
  { icon: "📚", label: "上传教材", path: "/knowledge" },
  { icon: "📊", label: "学习统计", path: "/statistics" },
];

// 最近活动（从 feedback events 获取）
const recentActivities = ref<Array<{ icon: string; color: string; msg: string; when: string }>>([]);

onMounted(async () => {
  if (!authStore.user) await authStore.fetchUser();
  if (!profileStore.profile) {
    try {
      const r = await client.get<ApiResponse<any>>("/api/profile/me");
      if (r.data.code === 0 && r.data.data) profileStore.setProfile(r.data.data);
    } catch (e) { console.warn("[DashboardView] profile fetch error", e); }
  }

  const cid = courseStore.activeCourseId;
  const [pathR, assessR, matsR, graphR, statsR, calR, feedbackR] = await Promise.allSettled([
    getCurrentPath(cid).catch(() => null),
    getCourseAssessment(cid).catch(() => null),
    listMaterials(cid).catch(() => null),
    getGraphData(cid).catch(() => null),
    client.get<ApiResponse<any>>(`/api/statistics/overview?course_id=${cid}`).catch(() => null),
    client.get<ApiResponse<any[]>>(`/api/statistics/calendar?course_id=${cid}`).catch(() => null),
    getFeedbackEvents(cid, 5).catch(() => null),
  ]);

  if (pathR.status === "fulfilled" && pathR.value?.data?.code === 0) {
    const d = pathR.value.data.data;
    if (d) {
      const progR = await getCourseProgress(cid).catch(() => null);
      if (progR?.data?.code === 0) progress.value = progR.data.data;
      const active = d.nodes?.find((n: any) => n.status === "active");
      if (active) activeNode.value = active;
    }
  }
  if (assessR.status === "fulfilled" && assessR.value?.data?.code === 0) assessment.value = assessR.value.data.data;
  if (matsR.status === "fulfilled" && matsR.value?.data?.code === 0) materialCount.value = (matsR.value.data.data || []).length;
  if (graphR.status === "fulfilled" && graphR.value?.data?.code === 0) hasGraph.value = (graphR.value.data.data?.nodes || []).length > 0;

  // 统计数据
  if (calR.status === "fulfilled" && calR.value?.data?.code === 0) {
    const cal = (calR.value.data.data || []) as any[];
    todaySeconds.value = cal.filter((d: any) => d.date === todayStr).reduce((s: number, d: any) => s + (d.seconds || 0), 0);
    const now = new Date();
    const weekAgo = new Date(now.getTime() - 7 * 86400000).toISOString().slice(0, 10);
    const weekData = cal.filter((d: any) => d.date >= weekAgo);
    weeklySummary.value = {
      days: new Set(weekData.map((d: any) => d.date)).size,
      seconds: weekData.reduce((s: number, d: any) => s + (d.seconds || 0), 0),
      nodes: progress.value?.completed_nodes_count ?? 0,
    };
    // 构建日历数据
    calendarData.value = cal;
  }

  // 最近活动（从 feedback events 构建）
  if (feedbackR.status === "fulfilled" && feedbackR.value?.data?.code === 0) {
    const events = feedbackR.value.data.data?.events || [];
    recentActivities.value = events.map((e: any) => {
      const typeMap: Record<string, { icon: string; color: string }> = {
        node_passed: { icon: "✓", color: "#2d8c5e" },
        node_unlocked: { icon: "🔓", color: "#3b82f6" },
        resource_generated: { icon: "📦", color: "#f0ad4e" },
        profile_updated: { icon: "👤", color: "#7c3aed" },
        assessment_completed: { icon: "📊", color: "#c7512e" },
      };
      const meta = typeMap[e.event_type] || { icon: "•", color: "#999" };
      const timeDiff = Date.now() - new Date(e.created_at).getTime();
      const when = timeDiff < 3600000 ? `${Math.floor(timeDiff / 60000)}分钟前`
        : timeDiff < 86400000 ? `${Math.floor(timeDiff / 3600000)}小时前`
        : `${Math.floor(timeDiff / 86400000)}天前`;
      return { ...meta, msg: e.result_data?.summary || e.event_type, when };
    });
  }

  loading.value = false;
});
</script>

<template>
  <div class="dashboard">
    <a-spin :spinning="loading" wrapper-class-name="dash-spin">

      <!-- ═══════════════════════ 新用户 ═══════════════════════ -->
      <template v-if="isNewUser">
        <section class="hero-new">
          <div class="hero-text">
            <h1 class="hero-h1">你好。<br />准备好开始了吗？</h1>
            <p class="hero-desc">完成四个步骤，AI 将为你构建专属的个性化学习路径。</p>
          </div>
          <div class="hero-symbol" aria-hidden="true">
            <svg viewBox="0 0 100 100" width="100" height="100">
              <defs>
                <radialGradient id="hsg" cx="50%" cy="40%" r="50%">
                  <stop offset="0%" stop-color="#c7512e" stop-opacity="0.15"/>
                  <stop offset="100%" stop-color="#c7512e" stop-opacity="0"/>
                </radialGradient>
              </defs>
              <rect x="0" y="0" width="100" height="100" fill="url(#hsg)" rx="50"/>
              <circle cx="50" cy="50" r="36" fill="none" stroke="#e8e0d5" stroke-width="1"/>
              <circle cx="50" cy="50" r="24" fill="none" stroke="#e8e0d5" stroke-width="1" stroke-dasharray="3 5"/>
              <circle cx="50" cy="50" r="4" fill="#c7512e" opacity="0.6"/>
              <circle cx="68" cy="36" r="2.5" fill="#5c8d7a" opacity="0.5"/>
              <circle cx="34" cy="62" r="2" fill="#c8843c" opacity="0.5"/>
              <circle cx="64" cy="66" r="1.8" fill="#5c8d7a" opacity="0.4"/>
              <line x1="50" y1="50" x2="68" y2="36" stroke="#e8e0d5" stroke-width="0.7"/>
              <line x1="50" y1="50" x2="34" y2="62" stroke="#e8e0d5" stroke-width="0.7"/>
              <line x1="50" y1="50" x2="64" y2="66" stroke="#e8e0d5" stroke-width="0.7"/>
            </svg>
          </div>
        </section>

        <section class="guide-grid">
          <div
            v-for="(step, i) in guideSteps"
            :key="step.num"
            class="guide-tile"
            :class="{ done: step.done, current: !step.done && (i === 0 || guideSteps[i - 1].done) }"
            :style="{ animationDelay: i * 0.08 + 's' }"
            @click="!step.done && (i === 0 || guideSteps[i - 1].done) ? router.push(step.path) : undefined"
          >
            <div class="tile-num">{{ step.num }}</div>
            <div class="tile-icon">{{ step.icon }}</div>
            <div class="tile-body">
              <h3 class="tile-title">{{ step.title }}</h3>
              <p class="tile-desc">{{ step.desc }}</p>
            </div>
            <div class="tile-status">
              <span v-if="step.done" class="tile-check">✓</span>
              <span v-else-if="i > 0 && !guideSteps[i - 1].done" class="tile-lock">🔒</span>
              <span v-else class="tile-go">开始 <RightOutlined style="font-size:10px" /></span>
            </div>
          </div>
        </section>
      </template>

      <!-- ═══════════════════════ 老用户 ═══════════════════════ -->
      <template v-else>
        <!-- ── 顶部行：问候 + 三个指标 ── -->
        <section class="top-row">
          <div class="greeting-block">
            <h1 class="grt-heading">{{ greeting }}，{{ authStore.user?.nickname || authStore.user?.username }}</h1>
            <p class="grt-sub">
              <FireOutlined v-if="streakDays > 0" class="grt-fire" />
              {{ streakDays > 0 ? `连续学习 ${streakDays} 天` : '今天想学点什么？' }}
            </p>
          </div>
          <div class="metric-cards">
            <div class="metric">
              <div class="metric-icon-wrap" style="background:#eaf5f0"><TrophyOutlined style="color:#5c8d7a;font-size:18px" /></div>
              <div class="metric-info">
                <span class="metric-val">{{ progress?.completed_nodes_count ?? 0 }}</span>
                <span class="metric-lbl">完成节点</span>
              </div>
            </div>
            <div class="metric">
              <div class="metric-icon-wrap" style="background:#fdf5eb"><RiseOutlined style="color:#c8843c;font-size:18px" /></div>
              <div class="metric-info">
                <span class="metric-val">{{ assessment?.overall_score ?? '—' }}<small v-if="assessment">分</small></span>
                <span class="metric-lbl">掌握度</span>
              </div>
            </div>
            <div class="metric">
              <div class="metric-icon-wrap" style="background:#fdf0eb"><CalendarOutlined style="color:#c7512e;font-size:18px" /></div>
              <div class="metric-info">
                <span class="metric-val">{{ progress?.total_nodes_count ?? 0 }}</span>
                <span class="metric-lbl">总节点</span>
              </div>
            </div>
            <div class="metric">
              <div class="metric-icon-wrap" style="background:#ede9fe"><ClockCircleOutlined style="color:#7c3aed;font-size:18px" /></div>
              <div class="metric-info">
                <span class="metric-val">{{ todayHours }}</span>
                <span class="metric-lbl">今日学习</span>
              </div>
            </div>
          </div>
        </section>

        <!-- ── 中间行：进度环 + 继续学习 + 统计 ── -->
        <section class="mid-row">
          <div class="progress-hero">
            <!-- SVG 进度环 -->
            <svg viewBox="0 0 120 120" class="ph-ring">
              <circle cx="60" cy="60" r="52" fill="none" stroke="#e8e0d5" stroke-width="6" />
              <circle cx="60" cy="60" r="52" fill="none" stroke="#c7512e" stroke-width="6"
                stroke-linecap="round"
                :stroke-dasharray="2 * Math.PI * 52"
                :stroke-dashoffset="2 * Math.PI * 52 * (1 - progressPercent / 100)"
                class="ph-fill" />
            </svg>
            <div class="ph-center">
              <span class="ph-pct">{{ progressPercent }}<small>%</small></span>
              <span class="ph-lbl">学习进度</span>
            </div>
          </div>

          <div class="mid-cards">
            <div class="continue-block" @click="router.push(`/learning/${courseStore.activeCourseId}`)">
              <span class="cb-label">继续学习</span>
              <span class="cb-course">机器学习</span>
              <span class="cb-stat">{{ progress?.completed_nodes_count ?? 0 }} / {{ progress?.total_nodes_count ?? 0 }} 节点</span>
              <span class="cb-cta">进入课程 <ArrowRightOutlined style="font-size:10px" /></span>
            </div>

            <div class="quick-stats">
              <div class="qs-item">
                <span class="qs-dot" style="background:var(--color-success)" />
                <span class="qs-text">已通过 {{ progress?.completed_nodes_count ?? 0 }} 个节点</span>
              </div>
              <div class="qs-item" v-if="activeNode">
                <span class="qs-dot" style="background:#3b82f6" />
                <span class="qs-text">当前：<b>{{ activeNode.knowledge_node_name }}</b></span>
                <a-button size="small" type="link" @click="router.push('/learning/1/node/' + activeNode.id)">去学习 →</a-button>
              </div>
              <div class="qs-item" v-if="assessment?.weakness_areas?.length">
                <span class="qs-dot" style="background:var(--color-warning)" />
                <span class="qs-text">{{ assessment.weakness_areas.length }} 个薄弱点需复习</span>
              </div>
            </div>
          </div>
        </section>

        <!-- ── 底部行：日历 + 活动 ── -->
        <section class="bot-row">
          <div class="calendar-panel">
            <h4 class="panel-hd">学习日历</h4>
            <div class="cal-grid">
              <div class="cal-weekdays"><span v-for="d in ['一','二','三','四','五','六','日']" :key="d">{{ d }}</span></div>
              <div class="cal-cells">
                <div v-for="i in 35" :key="i" class="cal-day"
                  :class="{ filled: calendarData.some((d: any) => d.seconds > 0 && new Date(d.date).getDate() === ((i - 1) % 31) + 1), today: new Date().getDate() === ((i - 1) % 31) + 1 }" />
              </div>
            </div>
            <div class="cal-note">
              <span class="cal-note-dot empty" /> 未学习
              <span class="cal-note-dot filled" /> 已学习
              <span class="cal-note-dot today" /> 今天
            </div>
          </div>

          <div class="activity-panel">
            <h4 class="panel-hd">最近活动</h4>
            <div v-if="recentActivities.length > 0" class="act-list">
              <div v-for="(act, i) in recentActivities" :key="i" class="act-row">
                <span class="act-marker" :style="{ background: act.color }" />
                <span class="act-msg" v-html="act.msg" />
                <span class="act-when">{{ act.when }}</span>
              </div>
            </div>
            <div v-else class="act-empty">开始学习后这里会显示活动记录</div>
          </div>
        </section>

        <!-- 每日目标 + 快捷入口 -->
        <section class="goal-shortcut-row">
          <div class="goal-card">
            <div class="goal-header">
              <h4 class="panel-hd">每日目标</h4>
              <a-button v-if="!editingGoal" size="small" type="link" @click="editingGoal = true">设置</a-button>
            </div>
            <div v-if="editingGoal" class="goal-edit">
              <span class="goal-prefix">今天完成</span>
              <input type="number" class="goal-input" :value="dailyGoal" min="1" max="10" @keyup.enter="saveGoal(Number(($event.target as HTMLInputElement).value))" @blur="saveGoal(Number(($event.target as HTMLInputElement).value))" />
              <span class="goal-suffix">个节点</span>
            </div>
            <div v-else class="goal-display">
              <div class="goal-bar-bg">
                <div class="goal-bar-fill" :style="{ width: goalPercent + '%' }" />
              </div>
              <span class="goal-text">每日目标 {{ dailyGoal }} 节点 · 课程总进度 {{ goalPercent }}%</span>
            </div>
          </div>

          <div class="shortcuts-card">
            <h4 class="panel-hd">快捷入口</h4>
            <div class="shortcuts-row">
              <div v-for="s in shortcuts" :key="s.path" class="shortcut-item" @click="router.push(s.path)">
                <span class="sc-icon">{{ s.icon }}</span>
                <span class="sc-label">{{ s.label }}</span>
              </div>
            </div>
          </div>
        </section>

        <!-- 待复习提醒 + 学习建议 -->
        <section class="review-tip-row">
          <div v-if="wrongCount > 0 || weakCount > 0" class="review-reminder">
            <h4 class="panel-hd">待复习</h4>
            <div class="rr-list">
              <div v-if="wrongCount > 0" class="rr-item">
                <span class="rr-num" style="color:#c7512e;">{{ wrongCount }}</span>
                <span class="rr-text">道错题尚未复习</span>
                <a-button size="small" type="link" @click="router.push('/wrong-answers')">去复习 →</a-button>
              </div>
              <div v-if="weakCount > 0" class="rr-item">
                <span class="rr-num" style="color:#c8843c;">{{ weakCount }}</span>
                <span class="rr-text">个薄弱知识点</span>
              </div>
            </div>
          </div>

          <div class="tip-card">
            <h4 class="panel-hd">💡 学习建议</h4>
            <p class="tip-text">{{ currentTip }}</p>
          </div>
        </section>

        <!-- 本周摘要 + 复习条 -->
        <section class="summary-row">
          <div class="weekly-card">
            <h4 class="panel-hd">本周摘要</h4>
            <div class="weekly-grid">
              <div class="weekly-stat">
                <span class="ws-val">{{ weeklySummary.days }}</span>
                <span class="ws-lbl">学习天数</span>
              </div>
              <div class="weekly-stat">
                <span class="ws-val">{{ weeklyHours }}</span>
                <span class="ws-lbl">学习时长</span>
              </div>
              <div class="weekly-stat">
                <span class="ws-val">{{ progress?.completed_nodes_count ?? 0 }}</span>
                <span class="ws-lbl">累计节点</span>
              </div>
            </div>
          </div>
          <div v-if="assessment?.weakness_areas?.length" class="review-strip">
            <span class="rs-icon">⚠️</span>
            <span class="rs-label">需要复习：</span>
            <span v-for="(w, i) in assessment.weakness_areas" :key="i" class="rs-tag">{{ w }}</span>
          </div>
        </section>
      </template>
    </a-spin>
  </div>
</template>

<style scoped>
/* ════════════════════════════════════
   Warm Study · Dashboard
   温暖书房 — 纸色·墨色·朱砂
   ════════════════════════════════════ */

.dashboard {
  --accent-soft: var(--color-warning-light);
  --gold: var(--color-warning);

  max-width: 1100px;
  margin: 0 auto;
  padding: 4px 0 40px;
}

/* ═══════════ 新用户 ═══════════ */
.hero-new {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 40px;
  margin-bottom: 44px;
}

.hero-h1 {
  margin: 0;
  font-family: 'PingFang SC', 'Microsoft YaHei', sans-serif;
  font-size: 38px;
  font-weight: 600;
  line-height: 1.3;
  color: var(--color-text-primary);
  letter-spacing: 2px;
}

.hero-desc {
  margin: 14px 0 0;
  font-size: 15px;
  color: var(--color-text-secondary);
  max-width: 360px;
  line-height: 1.7;
}

.hero-symbol { flex-shrink: 0; }

/* 引导网格 2x2 */
.guide-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
  margin-bottom: 36px;
}

.guide-tile {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 20px 22px;
  background: var(--color-bg-card);
  border: 1px solid var(--color-border);
  border-radius: 12px;
  box-shadow: var(--shadow-sm);
  transition: all .25s ease;
  cursor: default;
  animation: tileIn .4s ease both;
}

@keyframes tileIn { from { opacity: 0; transform: translateY(10px); } }

.guide-tile.current {
  border-color: var(--color-warning);
  box-shadow: 0 0 0 3px rgba(199,81,46,.05), var(--shadow-md);
  cursor: pointer;
}
.guide-tile.current:hover {
  box-shadow: 0 0 0 3px rgba(199,81,46,.1), var(--shadow-lg);
  transform: translateY(-1px);
}
.guide-tile.done { opacity: .55; border-color: var(--color-primary-500); }

.tile-num {
  width: 34px; height: 34px; border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  font-family: 'JetBrains Mono', monospace; font-size: 12px; font-weight: 600;
  color: var(--color-text-secondary); background: var(--color-border-light);
  border: 1.5px solid var(--color-border); flex-shrink: 0;
}
.guide-tile.current .tile-num { border-color: var(--color-warning); color: var(--color-warning); background: var(--accent-soft); }
.guide-tile.done .tile-num { border-color: var(--color-primary-500); color: var(--color-primary-500); background: var(--color-primary-50); }

.tile-icon { font-size: 22px; flex-shrink: 0; }
.tile-body { flex: 1; min-width: 0; }
.tile-title { font-size: 14px; font-weight: 600; color: var(--color-text-primary); margin: 0 0 2px; }
.tile-desc { font-size: 12px; color: var(--color-text-secondary); margin: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.tile-status { flex-shrink: 0; }
.tile-check { display: inline-flex; width: 26px; height: 26px; border-radius: 50%; background: var(--color-primary-500); color: #fff; align-items: center; justify-content: center; font-size: 12px; font-weight: 700; }
.tile-lock { font-size: 15px; opacity: .4; }
.tile-go { font-size: 13px; color: var(--color-warning); font-weight: 600; display: flex; align-items: center; gap: 4px; }

/* ═══════════ 老用户·顶行 ═══════════ */
.top-row {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 24px;
  margin-bottom: 32px;
}

.greeting-block { flex: 1; }
.grt-heading {
  margin: 0 0 6px;
  font-family: 'PingFang SC', 'Microsoft YaHei', sans-serif;
  font-size: 30px; font-weight: 600; color: var(--color-text-primary);
  letter-spacing: 2px;
}
.grt-sub {
  margin: 0; font-size: 14px; color: var(--color-text-secondary);
  display: flex; align-items: center; gap: 5px;
}
.grt-fire { color: var(--color-warning); font-size: 16px; }

.metric-cards { display: flex; gap: 12px; flex-shrink: 0; }
.metric {
  display: flex; align-items: center; gap: 10px;
  background: var(--color-bg-card); border: 1px solid var(--color-border);
  border-radius: 12px; padding: 14px 18px; box-shadow: var(--shadow-sm);
  min-width: 130px;
}
.metric-icon-wrap {
  width: 40px; height: 40px; border-radius: 10px;
  display: flex; align-items: center; justify-content: center; flex-shrink: 0;
}
.metric-info { display: flex; flex-direction: column; }
.metric-val {
  font-family: 'Playfair Display', serif; font-size: 22px; font-weight: 700;
  color: var(--color-text-primary); line-height: 1;
}
.metric-val small { font-size: 13px; font-weight: 500; color: var(--color-text-secondary); }
.metric-lbl { font-size: 11px; color: var(--color-text-secondary); margin-top: 2px; }

/* ═══════════ 老用户·中行 ═══════════ */
.mid-row {
  display: flex;
  gap: 28px;
  margin-bottom: 28px;
  align-items: center;
}

.progress-hero {
  width: 140px; height: 140px; position: relative; flex-shrink: 0;
}
.ph-ring { width: 100%; height: 100%; transform: rotate(-90deg); }
.ph-fill { transition: stroke-dashoffset 1.2s cubic-bezier(.4,0,.2,1); }
.ph-center {
  position: absolute; inset: 0;
  display: flex; flex-direction: column; align-items: center; justify-content: center;
}
.ph-pct {
  font-family: 'Playfair Display', serif; font-size: 28px; font-weight: 700; color: var(--color-text-primary); line-height: 1;
}
.ph-pct small { font-size: 14px; font-weight: 500; color: var(--color-text-secondary); }
.ph-lbl { font-size: 11px; color: var(--color-text-secondary); margin-top: 2px; }

.mid-cards { flex: 1; display: flex; flex-direction: column; gap: 14px; }

.continue-block {
  display: flex; align-items: center; gap: 16px;
  background: var(--color-bg-card); border: 1px solid var(--color-border);
  border-radius: 14px; padding: 22px 26px; box-shadow: var(--shadow-md);
  cursor: pointer; transition: all .25s ease;
}
.continue-block:hover {
  box-shadow: var(--shadow-lg); transform: translateY(-2px); border-color: var(--color-warning);
}
.cb-label {
  font-size: 10px; text-transform: uppercase; letter-spacing: 2px;
  color: var(--color-warning); font-weight: 700; background: var(--accent-soft);
  padding: 4px 10px; border-radius: 6px;
}
.cb-course { font-size: 18px; font-weight: 600; color: var(--color-text-primary); font-family: 'Playfair Display', serif; }
.cb-stat { font-size: 13px; color: var(--color-text-secondary); flex: 1; }
.cb-cta { font-size: 13px; color: var(--color-warning); font-weight: 600; display: flex; align-items: center; gap: 4px; flex-shrink: 0; }

.quick-stats {
  display: flex; gap: 14px;
}
.qs-item {
  display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--color-text-secondary);
}
.qs-dot { width: 7px; height: 7px; border-radius: 50%; flex-shrink: 0; }

/* ═══════════ 老用户·底行 ═══════════ */
.bot-row {
  display: grid;
  grid-template-columns: 320px 1fr;
  gap: 20px;
  margin-bottom: 20px;
}

.calendar-panel, .activity-panel {
  background: var(--color-bg-card); border: 1px solid var(--color-border);
  border-radius: 14px; padding: 22px 24px; box-shadow: var(--shadow-sm);
}

.panel-hd {
  font-family: 'Playfair Display', serif; font-size: 15px;
  font-weight: 600; color: var(--color-text-primary); margin: 0 0 16px;
}

.cal-weekdays { display: grid; grid-template-columns: repeat(7,1fr); gap: 2px; margin-bottom: 4px; }
.cal-weekdays span { font-size: 10px; color: var(--color-text-secondary); text-align: center; }
.cal-cells { display: grid; grid-template-columns: repeat(7,1fr); gap: 2px; }
.cal-day { aspect-ratio: 1; border-radius: 2px; background: var(--color-border-light); }
.cal-day.filled { background: var(--color-text-primary); opacity: .55; }
.cal-day.today { background: var(--color-warning); opacity: .85; }

.cal-note { display: flex; gap: 12px; font-size: 11px; color: var(--color-text-secondary); margin-top: 10px; align-items: center; }
.cal-note-dot { display: inline-block; width: 9px; height: 9px; border-radius: 2px; margin-right: 3px; }
.cal-note-dot.empty { background: var(--color-border-light); }
.cal-note-dot.filled { background: var(--color-text-primary); opacity: .55; }
.cal-note-dot.today { background: var(--color-warning); opacity: .85; }

.act-list { display: flex; flex-direction: column; gap: 12px; }
.act-row { display: flex; align-items: center; gap: 10px; font-size: 13px; }
.act-marker { width: 6px; height: 6px; border-radius: 50%; flex-shrink: 0; }
.act-msg { flex: 1; color: var(--color-text-primary); }
.act-msg b { font-weight: 600; }
.act-when { color: var(--color-text-secondary); font-size: 11px; flex-shrink: 0; }
.act-empty { font-size: 13px; color: var(--color-text-secondary); text-align: center; padding: 28px 0; }

/* 复习条 */
.review-strip {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  padding: 12px 18px; background: var(--color-warning-light);
  border-left: 3px solid var(--gold); border-radius: 0 10px 10px 0;
  font-size: 13px; color: #6b4a1e;
}
.rs-icon { font-size: 15px; flex-shrink: 0; }
.rs-label { font-weight: 600; flex-shrink: 0; }
.rs-tag {
  background: #fff; padding: 2px 10px; border-radius: 10px; font-size: 12px;
  border: 1px solid rgba(200,132,60,.2);
}

/* 本周摘要 */
.summary-row {
  display: flex;
  gap: 20px;
  margin-bottom: 0;
}

.weekly-card {
  flex: 1;
  background: var(--color-bg-card); border: 1px solid var(--color-border);
  border-radius: 14px; padding: 22px 24px; box-shadow: var(--shadow-sm);
}

.weekly-grid {
  display: flex;
  gap: 32px;
}

.weekly-stat {
  text-align: center;
}

.ws-val {
  display: block;
  font-family: 'Playfair Display', serif; font-size: 28px; font-weight: 700;
  color: var(--color-text-primary); line-height: 1;
}

.ws-lbl {
  font-size: 12px; color: var(--color-text-secondary); margin-top: 4px; display: block;
}

.review-strip { flex: 1; }

/* 每日目标 */
.goal-shortcut-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 20px;
  margin-bottom: 20px;
}

.goal-card, .shortcuts-card {
  background: var(--color-bg-card); border: 1px solid var(--color-border);
  border-radius: 14px; padding: 22px 24px; box-shadow: var(--shadow-sm);
}

.goal-header {
  display: flex; justify-content: space-between; align-items: center;
}

.panel-hd { font-family: 'Playfair Display', serif; font-size: 15px; font-weight: 600; color: var(--color-text-primary); margin: 0 0 14px; }

.goal-edit {
  display: flex; align-items: center; gap: 6px;
  font-size: 14px; color: var(--color-text-primary);
}

.goal-input {
  width: 50px; text-align: center;
  border: 2px solid var(--color-warning); border-radius: 8px;
  padding: 4px 8px; font-size: 18px; font-weight: 700;
  font-family: 'Playfair Display', serif; color: var(--color-warning);
  background: var(--accent-soft); outline: none;
}

.goal-bar-bg {
  height: 8px; background: var(--color-border-light); border-radius: 4px;
  margin-bottom: 8px; overflow: hidden;
}

.goal-bar-fill {
  height: 100%; background: var(--color-warning); border-radius: 4px;
  transition: width .5s ease;
}

.goal-text { font-size: 13px; color: var(--color-text-secondary); }

/* 快捷入口 */
.shortcuts-row { display: flex; gap: 10px; }

.shortcut-item {
  flex: 1; display: flex; flex-direction: column; align-items: center; gap: 6px;
  padding: 14px 8px; border-radius: 12px;
  cursor: pointer; transition: all .2s;
  border: 1px solid transparent;
}

.shortcut-item:hover {
  background: var(--color-border-light); border-color: var(--color-border);
}

.sc-icon { font-size: 24px; }
.sc-label { font-size: 12px; color: var(--color-text-secondary); font-weight: 500; }

/* 待复习 + 建议 */
.review-tip-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 20px;
  margin-bottom: 20px;
}

.review-reminder, .tip-card {
  background: var(--color-bg-card); border: 1px solid var(--color-border);
  border-radius: 14px; padding: 22px 24px; box-shadow: var(--shadow-sm);
}

.rr-list { display: flex; flex-direction: column; gap: 10px; }

.rr-item {
  display: flex; align-items: center; gap: 8px;
  font-size: 14px; color: var(--color-text-primary);
}

.rr-num {
  font-family: 'Playfair Display', serif; font-size: 28px; font-weight: 700;
  min-width: 36px;
}

.tip-text {
  font-size: 14px; color: var(--color-text-secondary); line-height: 1.8; margin: 0;
  font-style: italic;
}

/* 响应式 */
@media (max-width: 800px) {
  .goal-shortcut-row, .review-tip-row { grid-template-columns: 1fr; }
  .shortcuts-row { flex-wrap: wrap; }
}

/* ═══════════ 响应式 ═══════════ */
@media (max-width: 800px) {
  .guide-grid { grid-template-columns: 1fr; }
  .hero-new { flex-direction: column; gap: 20px; }
  .hero-h1 { font-size: 28px; }
  .top-row { flex-direction: column; align-items: flex-start; gap: 16px; }
  .metric-cards { width: 100%; justify-content: space-between; }
  .metric { min-width: 0; flex: 1; }
  .mid-row { flex-direction: column; align-items: center; gap: 20px; }
  .bot-row { grid-template-columns: 1fr; }
}
</style>
