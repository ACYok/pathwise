# Agent 清单

> 从 CLAUDE.md 拆出的「查表用」内容：系统全部 Agent 的 agent_id、名称、职责与源码位置。开发/编排 Agent 时查阅。Agent 基类规范与执行规则见 CLAUDE.md §5。

| agent_id | 名称 | 职责 | 文件 |
|---|---|---|---|
| `path_planner` | 路径规划 Agent | 从画像、知识图谱、掌握度生成个性化学习路径 | `agents/path_planner.py` |
| `path_adjuster` | 路径动态调整 Agent | 根据节点评估结果增删改排序与深度 | `agents/path_adjuster.py` |
| `doc_generator` | 文档生成 Agent | 生成 Markdown 讲解文档 | `agents/resource_agents.py` |
| `quiz_generator` | 题库生成 Agent | 生成练习题（选择/填空/简答） | `agents/resource_agents.py` |
| `mindmap_generator` | 导图生成 Agent | 生成思维导图大纲 | `agents/resource_agents.py` |
| `code_generator` | 代码生成 Agent | 生成 Python 代码示例 | `agents/resource_agents.py` |
| `video_generator` | 视频生成 Agent | 生成并渲染 Remotion 教学视频 | `agents/resource_agents.py` |
| `tutor` | 智能辅导 Agent | RAG 知识库问答，结合画像与节点上下文辅导 | `agents/tutor.py` |
| `node_evaluator` | 节点评估 Agent | LLM 多维评估学习节点 | `agents/evaluator.py` |
| `reinforcer` | 补强内容 Agent | 为未通过节点生成补强学习内容 | `agents/evaluator.py` |
| `course_assessor` | 课程评估 Agent | 课程学习效果综合评估 | `agents/evaluator.py` |
| `personalized_classroom` | 个性化互动课堂 Agent | 组装画像/路径/资源生成 OpenMAIC 课堂规格 | `agents/classroom_agent.py` |
| `resource_quality_evaluator` | 资源质量评估 Agent | 外部模型质量评分与幻觉风险审查 | `agents/resource_quality_evaluator.py` |

> 文件路径相对于 `backend/app/`。5 个资源类 Agent 集中在 `resource_agents.py`，3 个评估类 Agent 集中在 `evaluator.py`。
