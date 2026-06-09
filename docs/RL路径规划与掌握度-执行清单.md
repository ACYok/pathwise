# 强化学习路径规划 + 知识图谱关系结构化 + 学生掌握度 —— 执行清单

> 状态：主体功能已按清单推进，仍有训练产物与端到端验收项未完成。
> 最近更新：2026-06-09。
> 重要结论：本次开发不是 100% 严格逐字完成原清单。A/B/C 的主要代码项已落地，并且根据验收反馈额外完成了知识图谱页面布局与可视化优化；但 DQN 长轮次训练、权重产物、全链路接口验收、删除权重 fallback 验证尚未完成。

## 已确认的技术决策

| 决策项 | 选择 | 状态 |
|--------|------|------|
| 图谱归属 | 全课程共享一份（Neo4j），掌握度按「学生×知识点」分离存 MySQL | 已按此实现 |
| 掌握度建模 | 连续分数 0-1 + 状态标签（not_started/learning/mastered/weak） | 已实现 |
| RL 范围 | 完整实现一个 RL 规划器，替换现有 LLM 规划/调整 | 部分完成，已接入 fallback |
| RL 训练方式 | BKT 模拟学生环境 + 离线 DQN 训练 → 权重落盘 → 服务层加载推理 | 代码已实现，未完成真实长轮次训练验收 |
| 实现技术 | PyTorch DQN（CPU 版） | 已加入依赖与训练代码 |
| 兜底 | RL 权重不可用时自动回退现有 LLM 规划器 | 已实现 |

---

## 本次实际完成情况

### Part A — 知识图谱关系结构化

- [x] **A1 抽取 Prompt 强化** — `backend/app/prompts/knowledge_graph.py`
  - [x] SYSTEM prompt 强制 prerequisite_of 方向语义：source=前置知识，target=后继知识
  - [x] 鼓励抽取完整依赖链，明确禁止环
  - [x] 边输出格式增加可选 `weight`
  - [x] USER prompt 的 JSON 示例同步增加 `weight` 字段

- [x] **A2 图层有向查询 + 写入 weight** — `backend/app/core/graph.py`
  - [x] `KnowledgeEdgeData` 增加 `weight`
  - [x] `create_edges` 写入 `r.weight`
  - [x] 新增有向图查询
  - [x] 新增节点关系查询，返回 prerequisites/successors/related
  - [ ] relation 索引未单独验证

- [x] **A3 构建时环检测 + 打破环** — `backend/app/services/knowledge_graph.py`
  - [x] 新增 `_detect_and_break_cycles(nodes, edges)`
  - [x] 写库前进行环处理
  - [x] 写入 edge_data 时带上 weight
  - [x] 返回结构增加 `prerequisite_edge_count`

- [x] **A4 API + 前端关系展示**
  - [x] `backend/app/api/knowledge_graph.py` 节点详情返回 prerequisites/successors/related
  - [x] `frontend/src/api/knowledgeGraph.ts` 增加三组关系字段类型
  - [x] 前端详情面板分区显示前置/后继/相关知识
  - [x] 前置关系边带箭头

**验证记录**：
- `python tests/test_knowledge_graph_prompt.py` 通过
- `python tests/test_rl_path_plan.py` 中环检测、关系合并相关测试通过
- 已在浏览器页面看到前置关系统计与节点详情结构

---

### Part B — 学生掌握度模型

- [x] **B1 新表 `student_knowledge_mastery`** — `backend/app/models/mastery.py`
  - [x] 字段与唯一约束已实现
  - [x] `backend/app/main.py` 已 import 注册

- [x] **B2 掌握度服务** — `backend/app/services/mastery.py`
  - [x] `update_mastery_from_eval`
  - [x] `get_course_mastery`
  - [x] `get_mastery_vector`
  - [x] BKT 更新公式
  - [x] 状态规则已修正为 `score>=70 且三维>=60 -> mastered`

- [x] **B3 接入评估闭环** — `backend/app/services/assessment.py`
  - [x] `evaluate_node_with_llm` passed/not-passed 后均更新掌握度
  - [x] `evaluate_branch_with_llm` passed/not-passed 后均更新掌握度

- [x] **B4 掌握度叠加进图谱**
  - [x] `get_graph` 支持 `with_mastery`
  - [x] `GraphNode` 增加 `mastery_score` / `mastery_status`
  - [x] 前端支持掌握度视图开关、颜色、大小、图例切换

**验证记录**：
- `python tests/test_rl_path_plan.py` 掌握度相关测试通过
- 已补充测试覆盖 `score=72 且三维>=60` 应为 mastered
- 前端图谱页可切换结构/掌握度

---

### Part C — 强化学习路径规划器（DQN）

- [x] **C1 依赖** — `backend/requirements.txt`
  - [x] 增加 `torch`
  - [x] 增加/确认 `numpy`

- [x] **C2 RL 环境** — `backend/app/services/rl/env.py`
  - [x] 状态向量：mastery / unlocked / prereq_satisfied / profile
  - [x] 动作 mask
  - [x] BKT 风格模拟转移
  - [x] 奖励与终止条件
  - [x] reset 随机虚拟学生

- [x] **C3 DQN 训练脚本** — `backend/app/services/rl/train.py`
  - [x] QNet + replay buffer + target network + epsilon greedy + 非法动作 mask
  - [x] 从课程图谱读取节点顺序
  - [x] 权重与 meta 落盘
  - [ ] 未完成真实课程长轮次训练与 reward 收敛截图/日志归档

- [x] **C4 推理策略** — `backend/app/services/rl/policy.py`
  - [x] `RLPlanner`
  - [x] `recommend_sequence`
  - [x] `recommend_next`
  - [x] 无权重时 `available=False`，调用方 fallback

- [x] **C5 重写 PathPlannerAgent** — `backend/app/agents/path_planner.py`
  - [x] 优先使用 RLPlanner
  - [x] 无权重时回退 LLM
  - [x] 输出保持现有 schema

- [x] **C6 重写动态调整** — `backend/app/services/path_planner.py`
  - [x] 评估后尝试 RL 重算
  - [x] 复用 `apply_path_adjustments`
  - [x] 写入 `PathAdjustmentLog`
  - [x] 保留 LLM fallback

- [x] **C7 服务层注入掌握度** — `backend/app/services/path_planner.py`
  - [x] `plan_path` 调 Agent 前读取并注入 `get_course_mastery`

**验证记录**：
- `python tests/test_rl_path_plan.py` 中环境 mask、规划跳过 mastered、环处理、掌握度更新测试通过
- [ ] `python -m app.services.rl.train --course_id 1` 真实长轮次训练未完成
- [ ] `POST /api/path/plan` 接口级验收未完成
- [ ] `GET /api/path/adjustments/{path_id}` RL 决策验收未完成
- [ ] 删除权重后的接口 fallback 验证未完成

---

## 追加完成：知识图谱页面可视化优化

这部分是根据验收反馈追加，不在原始 RL 执行清单主体中。

- [x] `frontend/src/lib/graphLayout.ts` 新增依赖层级布局
- [x] `frontend/src/lib/graphLayout.test.ts` 覆盖层间距、同层纵向间距、拥挤层不拆子列
- [x] `frontend/src/lib/graphStats.ts` 与测试
- [x] `KnowledgeGraphView.vue` 改为：
  - [x] 顶部工具条
  - [x] 左侧大图谱画布
  - [x] 右侧知识点详情面板
  - [x] 底部状态栏与缩放/全屏控制
  - [x] 低噪声关系线、节点白描边、hover 关联高亮
  - [x] 默认避免大规模标签遮挡

**验证记录**：
- `npx.cmd vitest run --no-cache src/lib/graphLayout.test.ts src/lib/graphStats.test.ts` 通过
- `npm.cmd run build` 通过
- 浏览器 `http://127.0.0.1:5173/knowledge-graph` 已截图验收

---

## 当前未完成 / 风险项

- [ ] 未执行后端全量 `pytest -v`，因为当前系统 Python 未安装 pytest；已改用 `unittest` 跑新增后端测试。
- [ ] 未完成 DQN 真实课程长轮次训练与权重文件提交。通常不建议把 `.pt` 权重直接提交到代码仓库，建议后续作为制品或单独存储。
- [ ] 未完成 Path Plan API 端到端请求验收。
- [ ] 未完成删除 RL 权重后接口 fallback 的端到端验收。
- [ ] `frontend/src/lib/*`、`backend/app/services/rl/*`、`tests/*` 当前为新增文件，需要随本次提交纳入 git。

---

## 本次验证命令记录

```powershell
python tests/test_knowledge_graph_prompt.py
python tests/test_rl_path_plan.py
npx.cmd vitest run --no-cache src/lib/graphLayout.test.ts src/lib/graphStats.test.ts
npm.cmd run build
```

`python -m pytest ...` 未运行成功，原因是当前 `D:\python\python.exe` 环境没有安装 pytest。

---

## 后续建议

1. 安装/恢复后端 pytest 环境后运行 `pytest -v`。
2. 使用真实课程图谱运行 `python -m app.services.rl.train --course_id 1 --episodes 3000`，检查 reward 曲线和 `storage/rl` 产物。
3. 用接口验证 `POST /api/path/plan`、评估后动态调整、删除权重 fallback。
4. 如果 `.pt` 权重体积较大，不直接提交到 git，改为发布制品或部署时生成。
