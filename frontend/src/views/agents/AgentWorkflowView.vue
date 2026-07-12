<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted } from 'vue'
import {
  ApiOutlined,
  BranchesOutlined,
  ClockCircleOutlined,
  DatabaseOutlined,
  ToolOutlined,
} from '@ant-design/icons-vue'
import PipelineCanvas from '@/components/agents/PipelineCanvas.vue'
import {
  agentNodeKind,
  agentsForRun,
  memoryMeta,
  nodeDisplayName,
  toolMeta,
} from '@/lib/agentWorkflow'
import { useAgentStore } from '@/stores/agents'
import type { AgentSnapshot } from '@/types/agents'

const store = useAgentStore()

const latestRunId = computed(() => store.events.find((event) => event.run_id)?.run_id || '')

const displayAgents = computed(() => agentsForRun(store.agents, latestRunId.value))

const sortedAgents = computed(() =>
  Array.from(displayAgents.value.values()).sort((a, b) => a.pipeline_order - b.pipeline_order)
)

const protocol = computed(() => store.pipeline?.message_protocol)

const visibleEvents = computed(() => {
  if (!latestRunId.value) return store.events.slice(0, 12)
  return store.events.filter((event) => event.run_id === latestRunId.value).slice(0, 12)
})

const executableAgents = computed(() =>
  sortedAgents.value.filter((agent) => agentNodeKind(agent.agent_id) === 'executable')
)

const resourceAgents = computed(() =>
  sortedAgents.value.filter((agent) => agent.group === 'resource')
)

function agentStatusText(status: AgentSnapshot['status'] | string) {
  switch (status) {
    case 'running': return '运行中'
    case 'done': return '已完成'
    case 'error': return '异常'
    default: return '待命'
  }
}

function agentStatusClass(status: AgentSnapshot['status'] | string) {
  return `status-${status || 'idle'}`
}

function agentKindText(agentId: string) {
  return agentNodeKind(agentId) === 'executable' ? '可执行 Agent' : '编排阶段'
}

function agentKindClass(agentId: string) {
  return `kind-${agentNodeKind(agentId)}`
}

function displayName(agent: AgentSnapshot) {
  return nodeDisplayName(agent.agent_id, agent.name)
}

function nodeRoleText(agentId: string) {
  return agentNodeKind(agentId) === 'executable'
    ? '真实可执行的后端 Agent，会被 LangGraph 调度执行具体任务。'
    : '流程中的服务/编排阶段，用来准备共享状态或衔接后续 Agent。'
}

function toolItems(agent: AgentSnapshot) {
  return (agent.tools || []).map((id) => ({ id, ...toolMeta(id) }))
}

function memoryItems(agent: AgentSnapshot) {
  return (agent.memory || []).map((id) => ({ id, ...memoryMeta(id) }))
}

onMounted(() => {
  store.init()
})

onBeforeUnmount(() => {
  store.destroy()
})
</script>

<template>
  <div class="workflow-page">
    <section class="hero-band">
      <div>
        <p class="eyebrow">LangGraph 多智能体编排</p>
        <h1>多智能体流程看板</h1>
        <p class="hero-copy">
          展示画像、路径规划、资源生成、评估、补强、辅导等 LangGraph 编排节点，并通过 SSE 观测业务流程触发后的 Agent 状态。
        </p>
      </div>
      <div class="hero-metrics">
        <div>
          <strong>{{ sortedAgents.length }}</strong>
          <span>编排节点</span>
        </div>
        <div>
          <strong>{{ executableAgents.length }}</strong>
          <span>可执行 Agent</span>
        </div>
        <div>
          <strong>{{ resourceAgents.length }}</strong>
          <span>资源生成 Agent</span>
        </div>
        <div>
          <strong>{{ store.activeCount }}</strong>
          <span>运行中</span>
        </div>
      </div>
    </section>

    <div class="main-grid">
      <section class="workflow-panel pipeline-panel">
        <div class="panel-title">
          <div class="panel-title-main">
            <BranchesOutlined />
            <span>实时工作流拓扑</span>
          </div>
          <small>按 LangGraph 执行顺序展示阶段与 Agent</small>
        </div>
        <PipelineCanvas
          :stages="store.stages"
          :edges="store.pipeline?.edges || []"
          :agents="displayAgents"
          :is-live="true"
        />
      </section>

      <section class="workflow-panel protocol-panel">
        <div class="panel-title">
          <div class="panel-title-main">
            <ApiOutlined />
            <span>消息协议</span>
          </div>
          <small>共享状态、事件类型与交接字段</small>
        </div>
        <div v-if="protocol" class="protocol-list">
          <div class="protocol-block">
            <label>共享状态</label>
            <strong>{{ protocol.shared_state }}</strong>
          </div>
          <div class="protocol-block">
            <label>传输机制</label>
            <strong>{{ protocol.transport || 'LangGraph + SSE' }}</strong>
          </div>
          <div class="protocol-block">
            <label>消息类型</label>
            <div class="chips">
              <span v-for="item in protocol.messages" :key="item">{{ item }}</span>
            </div>
          </div>
          <div class="protocol-block">
            <label>交接字段</label>
            <div class="chips muted">
              <span v-for="item in protocol.handoff_fields || []" :key="item">{{ item }}</span>
            </div>
          </div>
        </div>
      </section>
    </div>

    <div class="detail-grid">
      <section class="workflow-panel">
        <div class="panel-title">
          <div class="panel-title-main">
            <ToolOutlined />
            <span>编排节点、工具与记忆</span>
          </div>
          <small>{{ sortedAgents.length }} 个节点，{{ executableAgents.length }} 个可执行 Agent</small>
        </div>
        <div class="agent-grid">
          <article
            v-for="agent in sortedAgents"
            :key="agent.agent_id"
            class="agent-card"
            :class="agentNodeKind(agent.agent_id) === 'executable' ? 'is-executable' : 'is-stage'"
          >
            <header>
              <div>
                <strong>{{ displayName(agent) }}</strong>
                <small>{{ agent.agent_id }}</small>
              </div>
              <div class="card-badges">
                <span class="kind-pill" :class="agentKindClass(agent.agent_id)">
                  {{ agentKindText(agent.agent_id) }}
                </span>
                <span class="status-pill" :class="agentStatusClass(agent.status)">
                  {{ agentStatusText(agent.status) }}
                </span>
              </div>
            </header>
            <p>{{ agent.description }}</p>
            <div class="role-note">{{ nodeRoleText(agent.agent_id) }}</div>
            <div class="agent-section">
              <div class="section-label">
                <ToolOutlined />
                <span>专属工具</span>
              </div>
              <div class="explain-list">
                <div v-for="tool in toolItems(agent)" :key="tool.id" class="explain-item">
                  <strong>{{ tool.label }}</strong>
                  <p>{{ tool.description }}</p>
                  <small>{{ tool.id }}</small>
                </div>
              </div>
            </div>
            <div class="agent-section">
              <div class="section-label">
                <DatabaseOutlined />
                <span>记忆/数据</span>
              </div>
              <div class="explain-list">
                <div v-for="memory in memoryItems(agent)" :key="memory.id" class="explain-item memory-item">
                  <strong>{{ memory.label }}</strong>
                  <p>{{ memory.description }}</p>
                  <small>{{ memory.id }}</small>
                </div>
              </div>
            </div>
          </article>
        </div>
      </section>

      <section class="workflow-panel run-panel">
        <div class="panel-title">
          <div class="panel-title-main">
            <ClockCircleOutlined />
            <span>运行观测</span>
          </div>
          <small>SSE 实时事件流</small>
        </div>
        <div v-if="latestRunId" class="run-summary">
          <span>最近 Run</span>
          <strong>{{ latestRunId }}</strong>
          <em>{{ visibleEvents.length }} 条事件</em>
        </div>
        <div class="event-list">
          <h3>SSE 事件</h3>
          <div v-if="visibleEvents.length === 0" class="empty-state">
            <strong>暂无运行事件</strong>
            <span>业务流程触发后，这里会按时间展示 Agent 状态变化。</span>
          </div>
          <div v-for="event in visibleEvents" :key="`${event.timestamp}-${event.agent_id}`" class="event-row">
            <span>{{ event.agent_id }}</span>
            <strong>{{ event.step || event.event_type }}</strong>
            <em>{{ event.message }}</em>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.workflow-page {
  min-height: 100%;
  padding: 20px 22px 28px;
  background:
    linear-gradient(135deg, rgba(15, 76, 92, 0.07), rgba(74, 111, 165, 0.05)),
    var(--color-bg-page);
  color: var(--color-text-primary);
}

.hero-band {
  min-height: 170px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 24px;
  padding: 26px 30px;
  background: #10232b;
  color: #f7fbfa;
  border-radius: 14px;
  box-shadow: 0 18px 45px rgba(16, 35, 43, 0.18);
}

.eyebrow {
  margin: 0 0 8px;
  color: #7fd1b9;
  font-size: 13px;
  font-weight: 700;
}

.hero-band h1 {
  margin: 0;
  font-size: 34px;
  line-height: 1.2;
  letter-spacing: 0;
  color: #f7fbfa;
}

.hero-copy {
  max-width: 720px;
  margin: 12px 0 0;
  color: rgba(247, 251, 250, 0.72);
  line-height: 1.8;
}

.hero-metrics {
  display: grid;
  grid-template-columns: repeat(4, minmax(76px, 1fr));
  gap: 12px;
  min-width: 430px;
}

.hero-metrics div {
  padding: 14px;
  border: 1px solid rgba(127, 209, 185, 0.26);
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.06);
}

.hero-metrics strong {
  display: block;
  font-size: 28px;
}

.hero-metrics span {
  color: rgba(247, 251, 250, 0.68);
  font-size: 12px;
}

.main-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.55fr) minmax(340px, 0.45fr);
  gap: 16px;
  margin-top: 16px;
}

.detail-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.25fr) minmax(360px, 0.75fr);
  gap: 16px;
  margin-top: 16px;
}

.workflow-panel {
  background: rgba(255, 255, 255, 0.96);
  border: 1px solid rgba(213, 224, 229, 0.9);
  border-radius: 10px;
  box-shadow: 0 12px 30px rgba(18, 37, 48, 0.08);
  overflow: hidden;
}

.pipeline-panel {
  background:
    linear-gradient(180deg, rgba(30, 55, 64, 0.96), rgba(20, 42, 49, 0.98)),
    #182b33;
  border-color: rgba(78, 124, 133, 0.46);
}

.panel-title {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 14px;
  min-height: 52px;
  padding: 13px 16px;
  border-bottom: 1px solid rgba(223, 230, 235, 0.86);
}

.panel-title-main {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 15px;
  font-weight: 700;
}

.panel-title small {
  color: var(--color-text-muted);
  font-size: 12px;
  font-weight: 400;
  white-space: nowrap;
}

.pipeline-panel .panel-title {
  color: #f7fbfa;
  border-bottom-color: rgba(255, 255, 255, 0.1);
}

.pipeline-panel .panel-title small {
  color: rgba(247, 251, 250, 0.58);
}

.protocol-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px;
}

.protocol-block {
  padding: 11px 12px;
  border: 1px solid #e6edf0;
  border-radius: 8px;
  background: #fbfdfd;
}

.protocol-list label {
  display: block;
  color: var(--color-text-muted);
  font-size: 12px;
  margin-bottom: 5px;
}

.protocol-list strong {
  display: block;
  color: #10232b;
  line-height: 1.45;
  word-break: break-word;
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.chips span {
  padding: 4px 7px;
  border-radius: 6px;
  background: #e5f4ee;
  color: #1e644b;
  font-size: 12px;
  line-height: 1.3;
}

.chips.muted span {
  background: #eef1f4;
  color: #52616b;
}

.agent-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
  gap: 14px;
  padding: 14px;
}

.agent-card {
  position: relative;
  border: 1px solid #dfe8eb;
  border-radius: 10px;
  padding: 14px;
  background: linear-gradient(180deg, #ffffff, #fbfdfc);
  box-shadow: 0 8px 20px rgba(18, 37, 48, 0.05);
}

.agent-card::before {
  content: "";
  position: absolute;
  inset: 0 auto 0 0;
  width: 4px;
  background: #c7d6dc;
}

.agent-card.is-executable::before {
  background: #42a87c;
}

.agent-card.is-stage::before {
  background: #8fa4b0;
}

.agent-card header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.card-badges {
  display: flex;
  flex-direction: row;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: flex-end;
  gap: 6px;
}

.agent-card strong,
.agent-card small {
  display: block;
}

.agent-card small {
  color: var(--color-text-muted);
  margin-top: 2px;
}

.agent-card p {
  color: var(--color-text-secondary);
  line-height: 1.58;
  margin: 10px 0 0;
}

.role-note {
  margin: 10px 0 12px;
  padding: 8px 10px;
  border-radius: 8px;
  background: #f3f8f6;
  color: #41625b;
  font-size: 12px;
  line-height: 1.6;
}

.agent-section {
  margin-top: 12px;
}

.section-label {
  display: flex;
  gap: 6px;
  align-items: center;
  color: #536872;
  font-size: 12px;
  font-weight: 700;
  margin-bottom: 8px;
}

.explain-list {
  display: grid;
  gap: 6px;
}

.explain-item {
  position: relative;
  padding: 7px 0 7px 12px;
  border-left: 2px solid #b8dccc;
  background: transparent;
}

.explain-item.memory-item {
  border-left-color: #c8d4df;
  background: transparent;
}

.explain-item strong {
  color: #1d4337;
  font-size: 13px;
}

.explain-item p {
  margin: 3px 0;
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: 1.45;
}

.explain-item small {
  color: #8a96a3;
  font-family: ui-monospace, SFMono-Regular, Consolas, "Liberation Mono", monospace;
}

.status-pill {
  flex-shrink: 0;
  border-radius: 999px;
  padding: 3px 8px;
  font-size: 12px;
  background: #eef1f4;
  color: #52616b;
}

.kind-pill {
  flex-shrink: 0;
  border-radius: 6px;
  padding: 3px 8px;
  font-size: 12px;
}

.kind-executable {
  background: #e8f5f0;
  color: #1f7a55;
}

.kind-orchestration {
  background: #eef1f4;
  color: #52616b;
}

.status-running {
  background: #e7f0ff;
  color: #2764c7;
}

.status-done,
.status-completed {
  background: #e8f5f0;
  color: #1f7a55;
}

.status-error {
  background: #fff1f0;
  color: #c0392b;
}

.run-summary {
  display: grid;
  grid-template-columns: 78px minmax(0, 1fr) auto;
  gap: 8px;
  padding: 14px 16px;
  border-bottom: 1px solid var(--color-border-light);
  align-items: center;
}

.run-summary span {
  color: var(--color-text-muted);
  font-size: 12px;
}

.run-summary strong {
  overflow: hidden;
  text-overflow: ellipsis;
}

.run-summary em {
  font-style: normal;
  border-radius: 999px;
  padding: 3px 8px;
  font-size: 12px;
}

.trace-list,
.event-list {
  padding: 14px 16px 18px;
}

.trace-item {
  display: grid;
  grid-template-columns: 10px 1fr;
  gap: 10px;
  padding: 10px 0;
  border-bottom: 1px solid var(--color-border-light);
}

.trace-item > span {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  margin-top: 6px;
  background: #ccd3da;
}

.trace-item > span.status-completed,
.trace-item > span.status-done {
  background: #1f7a55;
}

.trace-item > span.status-error {
  background: #c0392b;
}

.trace-item strong {
  display: block;
}

.trace-item p {
  margin: 3px 0 0;
  color: var(--color-text-muted);
  line-height: 1.5;
}

.event-list h3 {
  margin: 0 0 8px;
  font-size: 13px;
  color: #10232b;
}

.event-row {
  display: grid;
  grid-template-columns: 110px 100px 1fr;
  gap: 8px;
  padding: 7px 0;
  color: var(--color-text-secondary);
  border-bottom: 1px solid var(--color-border-light);
  font-size: 12px;
}

.event-row em {
  color: var(--color-text-muted);
  font-style: normal;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.empty-state {
  display: grid;
  place-items: center;
  gap: 6px;
  min-height: 180px;
  padding: 26px 18px;
  color: var(--color-text-muted);
  text-align: center;
  background:
    linear-gradient(135deg, rgba(47, 125, 94, 0.05), rgba(74, 111, 165, 0.05));
  border: 1px dashed #d7e2e6;
  border-radius: 10px;
}

.empty-state strong {
  color: #34515a;
  font-size: 14px;
}

.empty-state span {
  max-width: 260px;
  line-height: 1.6;
  font-size: 12px;
}

@media (max-width: 1180px) {
  .hero-band,
  .main-grid,
  .detail-grid {
    grid-template-columns: 1fr;
  }

  .hero-band {
    display: grid;
  }

  .hero-metrics {
    min-width: 0;
  }
}
</style>
