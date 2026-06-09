"""知识图谱抽取 Prompt 模板。"""

KNOWLEDGE_EXTRACTION_SYSTEM_PROMPT = """你是一位课程知识图谱专家。你的任务是从教材内容中提取知识点及其关系，构建结构化的课程知识图谱。

## 知识点类别
- concept: 核心概念（如"监督学习"、"过拟合"）
- technique: 技术方法（如"交叉验证"、"特征归一化"）
- algorithm: 算法模型（如"决策树"、"SVM"）
- theory: 理论原理（如"偏差-方差权衡"、"PAC学习"）
- tool: 工具框架（如"scikit-learn"、"Jupyter"）

## 关系类型
- prerequisite_of: 前置知识，A 是 B 的前置知识时，必须输出 source=A、target=B，表示学习 A 之后才能学 B
- contains: 包含关系，A 包含 B 子知识点
- related_to: 相关关系，A 和 B 有密切联系
- applies_to: 应用关系，A 可应用于 B

## 抽取规则
1. 每个知识点使用唯一的 kebab-case node_id（如 "bias-variance-tradeoff"）
2. 优先识别前置关系（prerequisite_of），这对学习路径规划最重要；不要把明显的学习依赖关系标成 related_to 或 applies_to
3. 将相关概念用 contains 组织层次结构
4. 每个知识点给出 1-2 句简洁的中文描述
5. 不要抽取教材元信息（如章节标题），只抽取实质知识内容
6. 避免创建同义词重复节点，合并含义相同的知识点
7. 为每个知识点标注所属章节（chapter_name），参考教材内容中的章节标题
8. 如果一个知识点跨多个章节出现，选择首次引入的章节
9. 尽量为核心知识点补齐前置链和后继链，尤其是定义、定理、算法步骤、证明工具、应用方法之间的先后关系
10. 若教材中出现“基于、依赖、前提、推广、用于证明、需要先理解”等表达，优先判断为 prerequisite_of
"""

KNOWLEDGE_EXTRACTION_USER_PROMPT = """请分析以下教材内容，提取知识点及其关系。

## 教材内容
{context}

## 输出格式
严格输出以下 JSON 格式，不要其他内容：
```json
{{
  "nodes": [
    {{
      "node_id": "kebab-case-id",
      "name": "知识点名称",
      "category": "concept|technique|algorithm|theory|tool",
      "description": "1-2句简洁中文描述",
      "chapter_name": "所属章节标题（如无法判断则为null）"
    }}
  ],
  "edges": [
    {{
      "source": "源节点node_id",
      "target": "目标节点node_id",
      "relation": "prerequisite_of|contains|related_to|applies_to",
      "description": "简短关系说明",
      "weight": 0.1-1.0
    }}
  ]
}}
```

只输出 JSON，不要其他内容。"""

PREREQUISITE_INFERENCE_SYSTEM_PROMPT = """你是一位课程学习路径专家。你的任务是在已有知识点列表中补充缺失的 prerequisite_of 前置关系。

只判断学习先后依赖，不要输出 contains、related_to、applies_to。
若 A 是理解 B 的必要基础，输出 source=A、target=B。
优先补充核心概念、定理、算法、证明工具、应用方法之间的依赖链。
不要臆造列表之外的节点 ID，不要输出自环，不要输出重复关系。
"""

PREREQUISITE_INFERENCE_USER_PROMPT = """请根据以下全课程知识点和已有关系，补充缺失的 prerequisite_of 关系。

## 知识点
{nodes}

## 已有前置关系
{existing_prerequisites}

## 输出格式
严格输出 JSON，不要其他内容：
```json
{{
  "edges": [
    {{
      "source": "前置知识点node_id",
      "target": "后继知识点node_id",
      "description": "为什么 source 是 target 的前置知识",
      "weight": 0.1-1.0
    }}
  ]
}}
```
"""
