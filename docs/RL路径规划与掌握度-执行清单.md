# 强化学习路径规划 + 知识图谱关系结构化 + 学生掌握度 —— 执行清单

> 状态：主体功能已按清单推进；本轮已补齐接口级验收、fallback 验收、关系索引验证与短训权重落盘验证，仍保留 DQN 长轮次训练性能风险。
> 最近更新：2026-06-09。
> 重要结论：本次开发不是 100% 严格逐字完成原清单。A/B/C 的主要代码项已落地，并且根据验收反馈额外完成了知识图谱页面布局与可视化优化；本轮继续完成了 course_id=4 的短轮次 DQN 训练产物、Path Plan API、调整日志接口、删除权重 fallback、relation 索引验证。DQN 3000 episodes 长轮次训练在当前机器上 900s 超时，未作为完成项勾选。

## 已确认的技术决策

| 决策项 | 选择 | 状态 |
|--------|------|------|
| 图谱归属 | 全课程共享一份（Neo4j），掌握度按「学生×知识点」分离存 MySQL | 已按此实现 |
| 掌握度建模 | 连续分数 0-1 + 状态标签（not_started/learning/mastered/weak） | 已实现 |
| RL 范围 | 完整实现一个 RL 规划器，替换现有 LLM 规划/调整 | 部分完成，已接入 fallback |
| RL 训练方式 | BKT 模拟学生环境 + 离线 DQN 训练 → 权重落盘 → 服务层加载推理 | 代码已实现，course_id=4 已完成 50 episodes 短训；3000 episodes 长训超时未完成 |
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
  - [x] relation 索引已单独验证：Neo4j `RELATION(relation)` RANGE 索引存在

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
  - [x] 已完成真实课程短轮次训练：`python -m app.services.rl.train --course_id 4 --episodes 50`
  - [x] 权重与 meta 已落盘到 `backend/storage/rl/dqn_4.pt`、`backend/storage/rl/dqn_4_meta.json`
  - [ ] 3000 episodes 长轮次训练与 reward 收敛截图/日志归档未完成；`course_id=4 --episodes 3000` 在 900s 内未结束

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
- [x] 已确认真实课程为 `course_id=4`（机器学习），Neo4j 中有 99 个知识点；`course_id=1` 当前无图谱节点
- [x] `POST /api/path/plan` 接口级验收通过：用户 3、课程 4 生成 pathId=16，4 个确定节点、95 个候选节点
- [x] `POST /api/path/adjust?path_id=16` + `GET /api/path/adjustments/16` 验收通过：完成节点后触发 RL 调整，生成 `rl_node_passed` 日志，path_version=2
- [x] 删除/隐藏 RL 权重后的接口 fallback 验证通过：隐藏两处 `dqn_4` 权重后，`POST /api/path/plan` 生成 pathId=18，返回 LLM 中文摘要，随后已恢复权重文件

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

- [ ] DQN 3000 episodes 长轮次训练未完成：当前实测 50 episodes 约可完成，3000 episodes 在 900s 内未结束，需要后续做训练性能优化或改为后台制品任务。
- [x] DQN 短训权重已生成并可加载：`backend/storage/rl/dqn_4.pt`，meta 显示 `episodes=50`、`n_nodes=99`、`avg_reward_last20=2616.9480281829833`。
- [x] Path Plan API 端到端请求验收已完成。
- [x] 删除 RL 权重后接口 fallback 的端到端验收已完成，并已恢复权重文件。
- [x] 新增/修改代码已纳入本地工作区；权重目录受 `.gitignore` 的 `storage/` 规则忽略，是否强制提交 `.pt` 需单独决策。
- [ ] 后端全量 `pytest -v` 仍需在稳定测试环境中跑完；本轮继续使用 `unittest` 覆盖新增后端逻辑。

---

## 本次验证命令记录

```powershell
python tests/test_knowledge_graph_prompt.py
python tests/test_rl_path_plan.py
npx.cmd vitest run --no-cache src/lib/graphLayout.test.ts src/lib/graphStats.test.ts
npm.cmd run build
python -m app.services.rl.train --course_id 4 --episodes 50
POST /api/path/plan  # 用户 3，课程 4，pathId=16，接口返回 code=0
POST /api/path/adjust?path_id=16 + GET /api/path/adjustments/16  # 生成 rl_node_passed 调整日志
隐藏 dqn_4 权重后 POST /api/path/plan  # pathId=18，LLM fallback 摘要返回成功，随后恢复权重
SHOW INDEXES  # 确认 Neo4j RELATION(relation) RANGE 索引存在
```

`python -m pytest ...` 全量验证尚未作为完成项；当前主要以后端 `unittest`、前端 vitest/build 与接口级验收为准。

---

## 后续建议

1. 在稳定后端测试环境中运行 `pytest -v`，确认全量回归。
2. 针对 `course_id=4` 优化 DQN 训练耗时，再运行 `python -m app.services.rl.train --course_id 4 --episodes 3000`，归档 reward 曲线和训练日志。
3. 决定 `.pt` 权重是否强制纳入 git；当前 `.gitignore` 会忽略 `storage/`，更推荐作为发布制品或部署生成。
