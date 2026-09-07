# 学习目标达成度实现计划

> **面向 AI 代理的工作者：** 必须使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 让学习路径顶部目标达成度基于学习目标契约实时计算，达到 `completion_threshold` 后告知学生已达标，并由学生决定是否继续完成 100%。

**架构：** 后端扩展 `goal_coverage` 计算和路径状态机，新增学生完成决策字段与接口；前端扩展路径类型、进度选择器和学习路径页面 UI。实现沿用现有 `goal_contract_json`、`goal_coverage_json`、`learningGoalProgress` 和 `LearningView.vue`，不引入新的目标编辑器。

**技术栈：** FastAPI、SQLAlchemy、Pydantic、pytest、Vue 3、TypeScript、Vitest、Ant Design Vue。

---

## 文件结构

- 修改：`backend/app/models/learning_path.py`
  - 为 `LearningPath` 增加 `goal_completion_decision` 字段，并在 `ensure_learning_path_schema` 中兼容旧数据库。
- 修改：`backend/app/schemas/path_planner.py`
  - 扩展 `GoalCoverageData` 和 `PathData`，新增 `GoalCompletionDecisionRequest`。
- 修改：`backend/app/services/path_planner.py`
  - 统一目标覆盖率、阈值、100% 完成和学生决策状态；新增服务函数处理学生选择。
- 修改：`backend/app/api/path_planner.py`
  - 暴露学生目标完成决策接口。
- 修改：`tests/test_rl_path_plan.py`
  - 覆盖阈值达标但未满 100%、继续 100%、按阈值结束、旧路径兜底。
- 修改：`frontend/src/api/path.ts`
  - 扩展 `GoalCoverage`、`LearningPath` 类型，新增提交学生决策 API。
- 修改：`frontend/src/lib/learningGoalProgress.ts`
  - 输出阈值达标、满 100%、剩余任务和学生决策状态。
- 修改：`frontend/src/lib/learningGoalProgress.test.ts`
  - 覆盖进度选择器三种状态。
- 修改：`frontend/src/views/learning/LearningView.vue`
  - 顶部目标达成度卡片显示判断依据和两个决策操作，修正 `currentNode` 判断不再只看 `goal_achieved`。

## 决策模型

采用新字段 `LearningPath.goal_completion_decision` 保存学生选择，取值：

```python
GOAL_DECISION_PENDING = "pending"
GOAL_DECISION_CONTINUE_TO_FULL = "continue_to_full"
GOAL_DECISION_FINISH_AT_THRESHOLD = "finish_at_threshold"
```

后端覆盖率语义：

```python
threshold_percent = round(completion_threshold * 100)
threshold_met = coverage_percent >= threshold_percent
fully_completed = required_total > 0 and required_completed == required_total
remaining_required_count = max(0, required_total - required_completed)
goal_achieved = fully_completed or (threshold_met and decision == "finish_at_threshold")
```

路径状态语义：

- `threshold_met = true` 且 `fully_completed = false` 且 `decision = pending`：路径保持 `active`，前端询问学生。
- `decision = continue_to_full`：路径保持 `active`，继续解锁剩余目标必需节点。
- `decision = finish_at_threshold`：路径可标记 `completed`，剩余节点作为可选拓展展示，不再阻塞目标状态。
- `fully_completed = true`：路径标记 `completed`，无需学生选择。

---

### 任务 1：后端覆盖率字段与阈值计算

**文件：**
- 修改：`backend/app/schemas/path_planner.py`
- 修改：`backend/app/services/path_planner.py`
- 测试：`tests/test_rl_path_plan.py`

- [ ] **步骤 1：编写失败的覆盖率测试**

在 `tests/test_rl_path_plan.py` 的目标契约测试附近新增：

```python
def test_goal_coverage_marks_threshold_met_without_full_completion(self):
    import json
    from app.models.learning_path import LearningPath, LearningPathNode
    from app.services.path_planner import _goal_coverage_for_nodes

    path = LearningPath(
        user_id=3,
        course_id=4,
        knowledge_base_id=1,
        status="active",
        goal_completion_decision="pending",
        goal_contract_json=json.dumps({
            "target_node_ids": ["project"],
            "required_node_ids": ["foundation", "project", "review"],
            "optional_node_ids": ["exam"],
            "completion_threshold": 0.66,
        }),
    )
    nodes = [
        LearningPathNode(path_id=1, knowledge_node_id="foundation", order_index=0, status="passed"),
        LearningPathNode(path_id=1, knowledge_node_id="project", order_index=1, status="passed"),
        LearningPathNode(path_id=1, knowledge_node_id="review", order_index=2, status="active"),
    ]

    coverage = _goal_coverage_for_nodes(path, nodes)

    self.assertEqual(coverage["coverage_percent"], 67)
    self.assertEqual(coverage["threshold_percent"], 66)
    self.assertTrue(coverage["threshold_met"])
    self.assertFalse(coverage["fully_completed"])
    self.assertEqual(coverage["remaining_required_count"], 1)
    self.assertFalse(coverage["goal_achieved"])
    self.assertEqual(coverage["completion_decision"], "pending")
```

- [ ] **步骤 2：运行测试验证失败**

运行：

```powershell
pytest tests/test_rl_path_plan.py::RLPathPlanTests::test_goal_coverage_marks_threshold_met_without_full_completion -q
```

预期：失败，原因是 `goal_completion_decision` 字段或新 coverage 字段不存在。

- [ ] **步骤 3：扩展 schema 字段**

在 `backend/app/schemas/path_planner.py` 修改 `GoalCoverageData`：

```python
class GoalCoverageData(BaseModel):
    required_completed_count: int = 0
    required_total_count: int = 0
    target_completed_count: int = 0
    target_total_count: int = 0
    coverage_percent: int = 0
    threshold_percent: int = 80
    threshold_met: bool = False
    fully_completed: bool = False
    remaining_required_count: int = 0
    completion_decision: str = "pending"
    goal_achieved: bool = False
```

在 `PathData` 增加：

```python
goal_completion_decision: str = "pending"
```

- [ ] **步骤 4：实现覆盖率计算字段**

在 `backend/app/services/path_planner.py` 的目标 helper 附近增加常量：

```python
GOAL_DECISION_PENDING = "pending"
GOAL_DECISION_CONTINUE_TO_FULL = "continue_to_full"
GOAL_DECISION_FINISH_AT_THRESHOLD = "finish_at_threshold"
GOAL_COMPLETION_DECISIONS = {
    GOAL_DECISION_PENDING,
    GOAL_DECISION_CONTINUE_TO_FULL,
    GOAL_DECISION_FINISH_AT_THRESHOLD,
}
```

修改 `_goal_coverage_for_nodes`：

```python
def _goal_coverage_for_nodes(path: LearningPath, nodes: list[LearningPathNode]) -> dict:
    contract = _goal_contract(path)
    required_ids = set(contract.get("required_node_ids") or [node.knowledge_node_id for node in nodes])
    target_ids = set(contract.get("target_node_ids") or required_ids)
    completed_ids = {node.knowledge_node_id for node in nodes if node.status in ("passed", "completed", "branch_passed")}
    required_completed = len(required_ids & completed_ids)
    required_total = len(required_ids)
    target_completed = len(target_ids & completed_ids)
    target_total = len(target_ids)
    coverage_percent = round((required_completed / required_total) * 100) if required_total else 0
    raw_threshold = contract.get("completion_threshold")
    threshold = float(raw_threshold if raw_threshold is not None else 1)
    threshold = min(1.0, max(0.0, threshold))
    threshold_percent = round(threshold * 100)
    threshold_met = bool(required_total and coverage_percent >= threshold_percent)
    fully_completed = bool(required_total and required_completed == required_total)
    decision = getattr(path, "goal_completion_decision", None) or GOAL_DECISION_PENDING
    if decision not in GOAL_COMPLETION_DECISIONS:
        decision = GOAL_DECISION_PENDING
    goal_achieved = fully_completed or (threshold_met and decision == GOAL_DECISION_FINISH_AT_THRESHOLD)
    return {
        "required_completed_count": required_completed,
        "required_total_count": required_total,
        "target_completed_count": target_completed,
        "target_total_count": target_total,
        "coverage_percent": coverage_percent,
        "threshold_percent": threshold_percent,
        "threshold_met": threshold_met,
        "fully_completed": fully_completed,
        "remaining_required_count": max(0, required_total - required_completed),
        "completion_decision": decision,
        "goal_achieved": goal_achieved,
    }
```

- [ ] **步骤 5：运行测试验证通过**

运行：

```powershell
pytest tests/test_rl_path_plan.py::RLPathPlanTests::test_goal_coverage_marks_threshold_met_without_full_completion -q
```

预期：PASS。

- [ ] **步骤 6：Commit**

```powershell
git add backend/app/schemas/path_planner.py backend/app/services/path_planner.py tests/test_rl_path_plan.py
git commit -m "feat: add learning goal threshold coverage fields"
```

---

### 任务 2：持久化学生目标完成决策

**文件：**
- 修改：`backend/app/models/learning_path.py`
- 修改：`backend/app/schemas/path_planner.py`
- 修改：`backend/app/services/path_planner.py`
- 修改：`backend/app/api/path_planner.py`
- 测试：`tests/test_rl_path_plan.py`

- [ ] **步骤 1：编写失败的服务测试**

在 `tests/test_rl_path_plan.py` 新增：

```python
def test_finish_at_threshold_marks_goal_complete_without_full_completion(self):
    import json
    from app.models.learning_path import LearningPath, LearningPathNode, StudentCourseProgress
    from app.services.path_planner import set_goal_completion_decision

    session = self._sqlite_path_session()
    self.addCleanup(session.close)

    path = LearningPath(
        user_id=3,
        course_id=4,
        knowledge_base_id=1,
        status="active",
        goal_completion_decision="pending",
        goal_contract_json=json.dumps({
            "target_node_ids": ["project"],
            "required_node_ids": ["foundation", "project", "review"],
            "optional_node_ids": [],
            "completion_threshold": 0.66,
        }),
    )
    session.add(path)
    session.flush()
    session.add_all([
        LearningPathNode(path_id=path.id, knowledge_node_id="foundation", order_index=0, status="passed"),
        LearningPathNode(path_id=path.id, knowledge_node_id="project", order_index=1, status="passed"),
        LearningPathNode(path_id=path.id, knowledge_node_id="review", order_index=2, status="active"),
        StudentCourseProgress(user_id=3, course_id=4, current_node_id=None, completed_nodes_count=2, total_nodes_count=3, status="in_progress"),
    ])
    session.commit()

    response = set_goal_completion_decision(session, user_id=3, path_id=path.id, decision="finish_at_threshold")
    progress = session.query(StudentCourseProgress).filter_by(user_id=3, course_id=4).one()

    self.assertEqual(response["goal_completion_decision"], "finish_at_threshold")
    self.assertTrue(response["goal_coverage"]["threshold_met"])
    self.assertFalse(response["goal_coverage"]["fully_completed"])
    self.assertTrue(response["goal_coverage"]["goal_achieved"])
    self.assertEqual(response["status"], "completed")
    self.assertEqual(progress.status, "completed")
    self.assertIsNone(progress.current_node_id)
```

- [ ] **步骤 2：运行测试验证失败**

运行：

```powershell
pytest tests/test_rl_path_plan.py::RLPathPlanTests::test_finish_at_threshold_marks_goal_complete_without_full_completion -q
```

预期：失败，原因是字段或函数不存在。

- [ ] **步骤 3：添加模型字段和旧库迁移**

在 `backend/app/models/learning_path.py` 的 `LearningPath` 增加：

```python
goal_completion_decision = Column(String(30), default="pending")
```

在 `ensure_learning_path_schema` 的 `learning_path` 分支增加：

```python
if "goal_completion_decision" not in path_columns:
    path_statements.append("ALTER TABLE learning_path ADD COLUMN goal_completion_decision VARCHAR(30) DEFAULT 'pending'")
```

- [ ] **步骤 4：添加请求 schema**

在 `backend/app/schemas/path_planner.py` 增加：

```python
class GoalCompletionDecisionRequest(BaseModel):
    decision: str = Field(..., description="continue_to_full or finish_at_threshold")
```

- [ ] **步骤 5：实现服务函数**

在 `backend/app/services/path_planner.py` 增加：

```python
def set_goal_completion_decision(db: Session, user_id: int, path_id: int, decision: str) -> dict:
    path = db.get(LearningPath, path_id)
    if not path or path.user_id != user_id:
        return {"error": "Path not found", "status": "not_found"}
    if decision not in {GOAL_DECISION_CONTINUE_TO_FULL, GOAL_DECISION_FINISH_AT_THRESHOLD}:
        return {"error": f"Invalid decision: {decision}", "status": "invalid_decision"}
    if not _path_has_goal_contract(path):
        return {"error": "Path has no learning goal contract", "status": "missing_goal_contract"}

    nodes = _get_path_nodes(db, path.id)
    current_coverage = _goal_coverage_for_nodes(path, nodes)
    if not current_coverage.get("threshold_met"):
        return {"error": "Learning goal threshold has not been met", "status": "threshold_not_met"}

    path.goal_completion_decision = decision
    if decision == GOAL_DECISION_FINISH_AT_THRESHOLD:
        path.status = "completed"
    elif current_coverage.get("fully_completed"):
        path.status = "completed"
    else:
        path.status = "active"

    _refresh_goal_coverage(db, path, nodes)
    _update_progress_counts(db, user_id, path)
    db.commit()
    return _build_path_response(db, path, _get_path_nodes(db, path.id), "")
```

- [ ] **步骤 6：让课程进度尊重按阈值结束**

在 `_update_progress_counts` 计算 active 节点前加入完成决策判断：

```python
        finished_at_threshold = (
            _path_has_goal_contract(path)
            and getattr(path, "goal_completion_decision", None) == GOAL_DECISION_FINISH_AT_THRESHOLD
        )
        if finished_at_threshold:
            progress.current_node_id = None
            progress.status = "completed"
            progress.completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
            return
```

- [ ] **步骤 7：返回路径响应中的决策字段**

在 `_build_path_response` 返回 dict 中加入：

```python
"goal_completion_decision": getattr(path, "goal_completion_decision", None) or GOAL_DECISION_PENDING,
```

- [ ] **步骤 8：添加 API 路由**

在 `backend/app/api/path_planner.py` 导入 `GoalCompletionDecisionRequest`，并增加：

```python
@router.post("/{path_id}/goal-decision", response_model=ApiResponse)
def set_goal_completion_decision(
    path_id: int,
    req: GoalCompletionDecisionRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    result = path_service.set_goal_completion_decision(db, user.id, path_id, req.decision)
    if result.get("error"):
        return ApiResponse(code=-1, message=result["error"], data=result)
    return ApiResponse(data=result)
```

- [ ] **步骤 9：运行服务测试验证通过**

运行：

```powershell
pytest tests/test_rl_path_plan.py::RLPathPlanTests::test_finish_at_threshold_marks_goal_complete_without_full_completion -q
```

预期：PASS。

- [ ] **步骤 10：Commit**

```powershell
git add backend/app/models/learning_path.py backend/app/schemas/path_planner.py backend/app/services/path_planner.py backend/app/api/path_planner.py tests/test_rl_path_plan.py
git commit -m "feat: persist learning goal completion decision"
```

---

### 任务 3：修正节点通过后的自动完成状态机

**文件：**
- 修改：`backend/app/services/path_planner.py`
- 测试：`tests/test_rl_path_plan.py`

- [ ] **步骤 1：编写失败测试：达阈值不静默完成**

在 `tests/test_rl_path_plan.py` 新增：

```python
def test_passing_node_at_threshold_keeps_path_active_until_student_decides(self):
    import json
    from unittest.mock import patch
    from app.models.learning_path import LearningPath, LearningPathNode, StudentCourseProgress
    from app.services.path_planner import evaluate_node

    session = self._sqlite_path_session()
    self.addCleanup(session.close)

    path = LearningPath(
        user_id=3,
        course_id=4,
        knowledge_base_id=1,
        status="active",
        goal_completion_decision="pending",
        goal_contract_json=json.dumps({
            "target_node_ids": ["project"],
            "required_node_ids": ["foundation", "project", "review"],
            "completion_threshold": 0.66,
        }),
    )
    session.add(path)
    session.flush()
    session.add_all([
        LearningPathNode(path_id=path.id, knowledge_node_id="foundation", order_index=0, status="passed"),
        LearningPathNode(path_id=path.id, knowledge_node_id="project", order_index=1, status="active"),
        LearningPathNode(path_id=path.id, knowledge_node_id="review", order_index=2, status="locked"),
        StudentCourseProgress(user_id=3, course_id=4, current_node_id=None, completed_nodes_count=1, total_nodes_count=3, status="in_progress"),
    ])
    session.commit()

    active = session.query(LearningPathNode).filter_by(knowledge_node_id="project").one()
    graph_data = {"nodes": [{"id": "foundation"}, {"id": "project"}, {"id": "review"}], "edges": []}
    with patch("app.services.path_planner.get_graph_data", return_value=graph_data):
        response = evaluate_node(session, user_id=3, node_id=active.id, result="passed")

    self.assertEqual(response["status"], "active")
    self.assertTrue(response["goal_coverage"]["threshold_met"])
    self.assertFalse(response["goal_coverage"]["fully_completed"])
    self.assertFalse(response["goal_coverage"]["goal_achieved"])
    self.assertEqual(response["goal_completion_decision"], "pending")
```

- [ ] **步骤 2：运行测试验证失败**

运行：

```powershell
pytest tests/test_rl_path_plan.py::RLPathPlanTests::test_passing_node_at_threshold_keeps_path_active_until_student_decides -q
```

预期：如果旧逻辑把 `goal_achieved` 当完成条件，会失败。

- [ ] **步骤 3：修改 `_pass_node` 的完成判断**

将 `_pass_node` 中通过 `coverage.get("goal_achieved")` 直接完成的判断改成：

```python
if _path_has_goal_contract(path) and coverage.get("fully_completed"):
    path.status = "completed"
    db.flush()
    _update_progress_counts(db, user_id, path)
    db.commit()
    return _build_path_response(db, path, _get_path_nodes(db, path.id), "")
```

保留后续解锁逻辑，让阈值达标但未满 100% 时仍能继续学习，前端负责询问。

- [ ] **步骤 4：运行测试验证通过**

运行：

```powershell
pytest tests/test_rl_path_plan.py::RLPathPlanTests::test_passing_node_at_threshold_keeps_path_active_until_student_decides -q
```

预期：PASS。

- [ ] **步骤 5：运行目标路径回归测试**

运行：

```powershell
pytest tests/test_rl_path_plan.py::RLPathPlanTests::test_goal_path_completion_does_not_promote_optional_candidates tests/test_rl_path_plan.py::RLPathPlanTests::test_goal_contract_keeps_only_goal_nodes_and_prerequisites_required -q
```

预期：PASS。

- [ ] **步骤 6：Commit**

```powershell
git add backend/app/services/path_planner.py tests/test_rl_path_plan.py
git commit -m "fix: keep goal path active at threshold pending decision"
```

---

### 任务 4：前端 API 类型和进度选择器

**文件：**
- 修改：`frontend/src/api/path.ts`
- 修改：`frontend/src/lib/learningGoalProgress.ts`
- 修改：`frontend/src/lib/learningGoalProgress.test.ts`

- [ ] **步骤 1：编写失败的 Vitest 用例**

在 `frontend/src/lib/learningGoalProgress.test.ts` 新增：

```ts
it("reports threshold-met progress separately from full completion", () => {
  const learningPath = path({
    status: "active",
    nodes: [node("passed"), node("passed"), node("active")],
    goal_completion_decision: "pending",
    goal_contract: {
      goal_id: 7,
      goal_text: "完成项目目标",
      target_node_ids: ["project"],
      required_node_ids: ["foundation", "project", "review"],
      optional_node_ids: [],
      evidence: "threshold test",
      completion_threshold: 0.66,
    },
    goal_coverage: {
      required_completed_count: 2,
      required_total_count: 3,
      target_completed_count: 1,
      target_total_count: 1,
      coverage_percent: 67,
      threshold_percent: 66,
      threshold_met: true,
      fully_completed: false,
      remaining_required_count: 1,
      completion_decision: "pending",
      goal_achieved: false,
    },
  });

  expect(getLearningGoalProgress(learningPath)).toMatchObject({
    progressPercent: 67,
    thresholdPercent: 66,
    thresholdMet: true,
    fullyCompleted: false,
    remainingRequiredCount: 1,
    needsCompletionDecision: true,
    goalAchieved: false,
  });
});
```

- [ ] **步骤 2：运行测试验证失败**

运行：

```powershell
cd frontend
npx.cmd vitest --run --cache=false src/lib/learningGoalProgress.test.ts
```

预期：失败，原因是类型和选择器字段不存在。

- [ ] **步骤 3：扩展前端路径类型**

在 `frontend/src/api/path.ts` 修改 `GoalCoverage`：

```ts
export interface GoalCoverage {
  required_completed_count: number;
  required_total_count: number;
  target_completed_count: number;
  target_total_count: number;
  coverage_percent: number;
  threshold_percent?: number;
  threshold_met?: boolean;
  fully_completed?: boolean;
  remaining_required_count?: number;
  completion_decision?: "pending" | "continue_to_full" | "finish_at_threshold" | string;
  goal_achieved: boolean;
}
```

在 `LearningPath` 增加：

```ts
goal_completion_decision?: "pending" | "continue_to_full" | "finish_at_threshold" | string;
```

新增 API：

```ts
export function setGoalCompletionDecision(
  pathId: number,
  decision: "continue_to_full" | "finish_at_threshold",
) {
  return client.post<ApiResponse<LearningPath>>(`/api/path/${pathId}/goal-decision`, { decision });
}
```

- [ ] **步骤 4：扩展选择器返回值**

在 `frontend/src/lib/learningGoalProgress.ts` 的 `LearningGoalProgressSummary` 增加：

```ts
thresholdPercent: number;
thresholdMet: boolean;
fullyCompleted: boolean;
remainingRequiredCount: number;
completionDecision: string;
needsCompletionDecision: boolean;
```

在 `emptyProgress` 增加对应默认值。

在 `getLearningGoalProgress` 返回值中加入：

```ts
const thresholdPercent = path.goal_coverage?.threshold_percent ?? 100;
const thresholdMet = Boolean(path.goal_coverage?.threshold_met);
const fullyCompleted = Boolean(path.goal_coverage?.fully_completed);
const remainingRequiredCount = path.goal_coverage?.remaining_required_count ?? Math.max(0, requiredTotal - requiredCompleted);
const completionDecision = path.goal_coverage?.completion_decision || path.goal_completion_decision || "pending";
const needsCompletionDecision = thresholdMet && !fullyCompleted && completionDecision === "pending";
```

并在返回对象加入这些字段。

- [ ] **步骤 5：运行选择器测试验证通过**

运行：

```powershell
cd frontend
npx.cmd vitest --run --cache=false src/lib/learningGoalProgress.test.ts
```

预期：PASS。

- [ ] **步骤 6：Commit**

```powershell
git add frontend/src/api/path.ts frontend/src/lib/learningGoalProgress.ts frontend/src/lib/learningGoalProgress.test.ts
git commit -m "feat: expose learning goal threshold progress in frontend"
```

---

### 任务 5：学习路径页面展示和学生决策操作

**文件：**
- 修改：`frontend/src/views/learning/LearningView.vue`
- 测试：`frontend/src/lib/learningGoalProgress.test.ts`

- [ ] **步骤 1：先更新页面计算属性**

在 `LearningView.vue` 的 API import 中加入：

```ts
setGoalCompletionDecision,
```

在已有 `goalProgress` 相关 computed 附近加入：

```ts
const thresholdPercent = computed(() => goalProgress.value.thresholdPercent);
const thresholdMet = computed(() => goalProgress.value.thresholdMet);
const fullyCompleted = computed(() => goalProgress.value.fullyCompleted);
const remainingRequiredCount = computed(() => goalProgress.value.remainingRequiredCount);
const needsCompletionDecision = computed(() => goalProgress.value.needsCompletionDecision);
```

把 `currentNode` 开头的判断从：

```ts
if (path.value?.goal_coverage?.goal_achieved) return null;
```

改为：

```ts
if (path.value?.goal_coverage?.fully_completed) return null;
if (path.value?.goal_completion_decision === "finish_at_threshold") return null;
```

- [ ] **步骤 2：添加提示文案 computed**

在 `LearningView.vue` 增加：

```ts
const goalProgressHint = computed(() => {
  if (fullyCompleted.value) return "目标内任务已全部完成，后续内容可作为拓展或复习。";
  if (needsCompletionDecision.value) {
    return `已达到本次目标阈值 ${thresholdPercent.value}%，还剩 ${remainingRequiredCount.value} 个目标内任务可冲刺 100%。`;
  }
  if (thresholdMet.value) return `已达到本次目标阈值 ${thresholdPercent.value}%，正在继续完成 100%。`;
  return `距离本次目标阈值 ${thresholdPercent.value}% 还差 ${goalPendingCount.value} 个目标内任务。`;
});
```

- [ ] **步骤 3：添加学生决策动作**

在 `LearningView.vue` 增加：

```ts
async function handleGoalDecision(decision: "continue_to_full" | "finish_at_threshold") {
  if (!path.value) return;
  loading.value = true;
  try {
    const { data } = await setGoalCompletionDecision(path.value.id, decision);
    if (data.code === 0 && data.data) {
      path.value = data.data;
      message.success(decision === "continue_to_full" ? "已继续冲刺 100%" : "已按当前达标状态结束目标");
      await fetchAll();
    } else {
      message.error(data.message || "目标状态更新失败");
    }
  } catch {
    message.error("目标状态更新失败");
  } finally {
    loading.value = false;
  }
}
```

- [ ] **步骤 4：更新顶部统计卡片 UI**

在 `.stats-card` 的目标达成度卡片内，把只显示百分比的结构扩展为：

```vue
<div class="stat progress-stat">
  <div class="stat-icon green"><ApartmentOutlined /></div>
  <div>
    <span>目标达成度</span>
    <strong>{{ progressPercent }}%</strong>
    <small class="goal-progress-hint">{{ goalProgressHint }}</small>
    <div v-if="needsCompletionDecision" class="goal-decision-actions">
      <a-button size="small" type="primary" @click="handleGoalDecision('continue_to_full')">继续完成 100%</a-button>
      <a-button size="small" @click="handleGoalDecision('finish_at_threshold')">按当前达标结束</a-button>
    </div>
  </div>
  <div class="mini-progress"><i :style="{ width: `${progressPercent}%` }" /></div>
</div>
```

对应 CSS 增加：

```css
.goal-progress-hint {
  display: block;
  max-width: 280px;
  margin-top: 4px;
  color: #5f6d65;
  font-size: 12px;
  line-height: 1.45;
}
.goal-decision-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}
```

- [ ] **步骤 5：本地运行前端测试**

运行：

```powershell
cd frontend
npx.cmd vitest --run --cache=false src/lib/learningGoalProgress.test.ts
```

预期：PASS。

- [ ] **步骤 6：本地运行前端构建**

运行：

```powershell
cd frontend
npm.cmd run build
```

预期：PASS。若只出现 Vite chunk size warning，不视为失败。

- [ ] **步骤 7：Commit**

```powershell
git add frontend/src/views/learning/LearningView.vue frontend/src/api/path.ts frontend/src/lib/learningGoalProgress.ts frontend/src/lib/learningGoalProgress.test.ts
git commit -m "feat: add learning goal threshold decision UI"
```

---

### 任务 6：集成验证和收尾

**文件：**
- 修改：按前面任务产生的文件

- [ ] **步骤 1：运行后端语法检查**

运行：

```powershell
python -m py_compile backend/app/services/path_planner.py backend/app/api/path_planner.py backend/app/schemas/path_planner.py backend/app/models/learning_path.py
```

预期：无输出，退出码为 0。

- [ ] **步骤 2：运行后端目标路径测试**

运行：

```powershell
pytest tests/test_rl_path_plan.py -q
```

预期：PASS。

- [ ] **步骤 3：运行前端目标进度测试**

运行：

```powershell
cd frontend
npx.cmd vitest --run --cache=false src/lib/learningGoalProgress.test.ts
```

预期：PASS。

- [ ] **步骤 4：运行前端构建**

运行：

```powershell
cd frontend
npm.cmd run build
```

预期：PASS。若只出现 Vite chunk size warning，不视为失败。

- [ ] **步骤 5：检查 Git 变更**

运行：

```powershell
git status --short
git log --oneline -5
```

预期：工作区干净，最近提交包含本计划任务的增量提交。

- [ ] **步骤 6：最终说明**

向用户说明：

- 后端现在如何计算 `threshold_met`、`fully_completed`、`goal_achieved`。
- 学生达到阈值但未 100% 时页面如何询问。
- 运行过哪些验证命令以及结果。
