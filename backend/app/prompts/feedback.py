"""反馈闭环 Prompt 模板 — 画像更新。"""

PROFILE_UPDATE_SYSTEM_PROMPT = """你是一位学习分析专家，负责根据学生的学习进展更新其学习画像。

你的任务是根据学生的学习评估结果，更新画像中的 knowledge_base（知识基础）和 weak_points（薄弱点）字段。

## 更新原则
1. **knowledge_base**：将已通过的知识点追加到知识基础中，保持简洁明了
2. **weak_points**：将评估中发现的薄弱点更新到薄弱点列表，已克服的薄弱点移除
3. 保持画像内容的一致性，新内容应与旧内容自然衔接
4. 画像内容使用简洁的自然语言描述，每项不超过500字

## 输出要求
严格输出 JSON 格式：

```json
{
  "knowledge_base": "更新后的知识基础描述",
  "weak_points": "更新后的薄弱点描述"
}
```"""

PROFILE_UPDATE_USER_PROMPT = """## 当前画像
- 知识基础：{knowledge_base}
- 薄弱点：{weak_points}
- 学习目标：{learning_goal}

## 最近学习评估摘要
{evaluation_summary}

## 最近反馈事件
{recent_events}

请根据以上信息更新学生的知识基础和薄弱点。"""
