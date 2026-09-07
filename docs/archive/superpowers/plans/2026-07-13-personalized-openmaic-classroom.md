# 智径个性化 OpenMAIC 课堂 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 把 OpenMAIC 从前端直连的外部生成器，改造成“智径互动课堂 Agent”：后端基于学生画像、学习路径、已生成资源和评估反馈生成个性化课堂规格，调用 OpenMAIC 适配接口，并把课堂作为可复用资源和学习事件纳入本项目闭环。

**架构：** 前端 `NodeStudyView.vue` 只调用本项目后端 `/api/classroom/*`；后端 `personalized_classroom` 服务组装 `PersonalizedClassroomSpec`、复用已有 `ResourceItem`、记录运行状态并保存 `openmaic_classroom`；OpenMAIC 新增 `/api/zhijing-classroom`，把智径规格转换为原生 `GenerateClassroomInput` 并复用现有课堂生成任务。

**技术栈：** FastAPI、SQLAlchemy、Pydantic、pytest、Vue 3、Vite/Vitest、TypeScript、Next.js 16、OpenMAIC AGPL-3.0、pnpm。

---

## 文件结构

- 创建：`backend/app/schemas/classroom.py`
  - 定义后端课堂生成、状态查询、事件上报的 Pydantic 请求和响应模型。
- 创建：`backend/app/services/openmaic_client.py`
  - 封装对 OpenMAIC `/api/zhijing-classroom` 和 `/api/generate-classroom/{jobId}` 的 HTTP 调用。
- 创建：`backend/app/services/personalized_classroom.py`
  - 构建 `PersonalizedClassroomSpec`，处理课堂复用、运行状态、生成成功后的资源保存、学习事件记录。
- 创建：`backend/app/api/classroom.py`
  - 提供 `/api/classroom/generate`、`/api/classroom/status/{run_id}`、`/api/classroom/events`。
- 修改：`backend/app/main.py`
  - 注册 `classroom_router`。
- 创建：`backend/app/agents/classroom_agent.py`
  - 暴露轻量 `PersonalizedClassroomAgent`，让比赛答辩和代码结构都能清楚看到 OpenMAIC 已进入 Agent 层。
- 创建：`tests/test_personalized_classroom_spec.py`
  - 验证个性化规格能从画像、路径节点、资源和反馈中正确组装。
- 创建：`tests/test_personalized_classroom_generation.py`
  - 验证复用已有课堂、启动 OpenMAIC、轮询成功后保存资源。
- 创建：`tests/test_classroom_api.py`
  - 验证后端 API 的鉴权后调用、响应结构和事件落库。
- 创建：`OpenMAIC/lib/server/zhijing-classroom-adapter.ts`
  - 定义 `ZhijingClassroomSpec` 类型，并转换为 OpenMAIC `GenerateClassroomInput`。
- 创建：`OpenMAIC/tests/zhijing-classroom-adapter.test.ts`
  - 验证 adapter 把学生画像、薄弱点、资源摘要和品牌约束写进 requirement/pdfContent。
- 创建：`OpenMAIC/app/api/zhijing-classroom/route.ts`
  - 接收智径规格，创建 OpenMAIC 课堂任务，返回 job 信息。
- 创建：`frontend/src/api/classroom.ts`
  - 封装本项目后端课堂生成、状态轮询、事件上报接口。
- 创建：`frontend/src/api/classroom.test.ts`
  - 验证 API 封装的 URL、方法、payload 和错误处理。
- 修改：`frontend/src/views/learning/NodeStudyView.vue`
  - 将当前直接调用 `frontend/src/api/openmaic.ts` 的生成流程切到 `frontend/src/api/classroom.ts`。
- 修改：`frontend/src/api/openmaic.ts`
  - 保留 iframe URL 解析工具，停止承载“从学习页触发生成”的主路径职责。
- 修改：`README.md` 或 `docs/openmaic-personalized-classroom.md`
  - 记录运行 OpenMAIC、本项目后端、前端的命令，以及 AGPL 许可说明。

---

## 任务 1：后端个性化课堂规格构建

**文件：**
- 创建：`backend/app/schemas/classroom.py`
- 创建：`backend/app/services/personalized_classroom.py`
- 创建：`backend/app/agents/classroom_agent.py`
- 测试：`tests/test_personalized_classroom_spec.py`

- [ ] **步骤 1：编写失败的规格构建测试**

在 `tests/test_personalized_classroom_spec.py` 写入：

```python
import json
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base
from app.models.learning_path import LearningPath, LearningPathNode
from app.models.resource import ResourceItem
from app.models.student_profile import Course, StudentProfile
from app.services.personalized_classroom import build_personalized_classroom_spec


def test_build_personalized_classroom_spec_uses_profile_path_resources_and_strategy():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add(Course(id=2, name="机器学习", description="回归、分类与模型评估"))
        db.add(StudentProfile(
            user_id=7,
            major="软件工程",
            grade="大二",
            knowledge_base="掌握 Python 基础",
            learning_goal="能独立解释线性回归并完成实验",
            learning_pace="中等",
            cognitive_style="案例驱动",
            weak_points="损失函数、梯度下降",
            resource_preference="视频+练习",
            resource_blueprint_json=json.dumps({"prefer": ["video", "quiz"], "avoid": ["long_text"]}, ensure_ascii=False),
            status="completed",
        ))
        path = LearningPath(user_id=7, course_id=2, status="active")
        db.add(path)
        db.flush()
        db.add(LearningPathNode(
            id=31,
            path_id=path.id,
            knowledge_node_id="linear-regression",
            order_index=1,
            status="active",
            depth="deep",
            personalization_strategy="remedial",
            resource_plan_json=json.dumps(["doc", "video", "quiz"], ensure_ascii=False),
            task_profile_json=json.dumps({"practice_level": "guided"}, ensure_ascii=False),
            success_criteria="能够写出 MSE 并解释参数更新",
            remediation_strategy="先用可视化演示损失函数，再给小题巩固",
            priority_score=86,
        ))
        db.add_all([
            ResourceItem(id=101, user_id=7, knowledge_node_id="linear-regression", course_id=2, resource_type="doc", title="线性回归讲义", content="MSE 是常用损失函数", status="published"),
            ResourceItem(id=102, user_id=7, knowledge_node_id="linear-regression", course_id=2, resource_type="quiz", title="线性回归测验", content='{"questions":[{"stem":"MSE 的作用是什么？"}]}', status="published"),
        ])
        db.commit()

        spec = build_personalized_classroom_spec(
            db,
            user_id=7,
            course_id=2,
            knowledge_node_id="linear-regression",
            node_name="线性回归",
        )

    assert spec["brand"]["product_name"] == "智径互动课堂"
    assert spec["course"]["name"] == "机器学习"
    assert spec["knowledge_node"]["id"] == "linear-regression"
    assert spec["knowledge_node"]["name"] == "线性回归"
    assert spec["student_profile"]["cognitive_style"] == "案例驱动"
    assert spec["student_profile"]["weak_points"] == ["损失函数", "梯度下降"]
    assert spec["learning_context"]["personalization_strategy"] == "remedial"
    assert spec["learning_context"]["success_criteria"] == "能够写出 MSE 并解释参数更新"
    assert spec["classroom_strategy"]["must_focus_on"] == ["损失函数", "梯度下降"]
    assert spec["resource_bundle"]["source_resource_ids"] == [101, 102]
    assert "线性回归讲义" in spec["resource_bundle"]["text"]
```

- [ ] **步骤 2：运行测试验证失败**

运行：`pytest tests\test_personalized_classroom_spec.py -q`

预期：FAIL，报错包含 `ModuleNotFoundError: No module named 'app.services.personalized_classroom'` 或 `ImportError`。

- [ ] **步骤 3：实现 schema、服务和 Agent 外壳**

在 `backend/app/schemas/classroom.py` 写入这些模型：

```python
from pydantic import BaseModel, Field


class GeneratePersonalizedClassroomRequest(BaseModel):
    course_id: int = Field(..., ge=1)
    knowledge_node_id: str = Field(..., min_length=1)
    node_name: str | None = None
    branch_id: int | None = Field(default=None, ge=1)
    force_regenerate: bool = False


class ClassroomRunResponse(BaseModel):
    run_id: str
    status: str
    resource_id: int | None = None
    classroom_url: str | None = None
    openmaic_job_id: str | None = None
    poll_interval_ms: int = 3000
    message: str


class ClassroomEventRequest(BaseModel):
    resource_id: int = Field(..., ge=1)
    course_id: int = Field(..., ge=1)
    knowledge_node_id: str = Field(..., min_length=1)
    event_type: str = Field(..., pattern="^(viewed|completed|feedback)$")
    progress_percent: int | None = Field(default=None, ge=0, le=100)
    duration_seconds: int | None = Field(default=None, ge=0)
    rating: int | None = Field(default=None, ge=1, le=5)
    note: str | None = Field(default=None, max_length=1000)
```

在 `backend/app/services/personalized_classroom.py` 实现：

```python
import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.learning_path import LearningPath, LearningPathNode
from app.models.resource import ResourceItem
from app.models.student_profile import Course, StudentProfile
from app.services.resource import OPENMAIC_CLASSROOM_RESOURCE_TYPE


def _split_cn_list(value: str | None) -> list[str]:
    if not value:
        return []
    normalized = value.replace("，", ",").replace("、", ",")
    return [item.strip() for item in normalized.split(",") if item.strip()]


def _json_or_none(value: str | None):
    if not value:
        return None
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return None


def _active_path_node(db: Session, user_id: int, course_id: int, knowledge_node_id: str):
    return db.execute(
        select(LearningPathNode)
        .join(LearningPath, LearningPath.id == LearningPathNode.path_id)
        .where(
            LearningPath.user_id == user_id,
            LearningPath.course_id == course_id,
            LearningPath.status == "active",
            LearningPathNode.knowledge_node_id == knowledge_node_id,
        )
        .order_by(LearningPathNode.id.desc())
        .limit(1)
    ).scalar_one_or_none()


def _published_source_resources(db: Session, user_id: int, course_id: int, knowledge_node_id: str):
    return db.execute(
        select(ResourceItem)
        .where(
            ResourceItem.user_id == user_id,
            ResourceItem.course_id == course_id,
            ResourceItem.knowledge_node_id == knowledge_node_id,
            ResourceItem.status == "published",
            ResourceItem.resource_type != OPENMAIC_CLASSROOM_RESOURCE_TYPE,
        )
        .order_by(ResourceItem.id.asc())
    ).scalars().all()


def build_personalized_classroom_spec(
    db: Session,
    user_id: int,
    course_id: int,
    knowledge_node_id: str,
    node_name: str | None = None,
    branch_id: int | None = None,
) -> dict:
    profile = db.execute(select(StudentProfile).where(StudentProfile.user_id == user_id)).scalar_one_or_none()
    course = db.get(Course, course_id)
    path_node = _active_path_node(db, user_id, course_id, knowledge_node_id)
    resources = _published_source_resources(db, user_id, course_id, knowledge_node_id)
    weak_points = _split_cn_list(profile.weak_points if profile else None)
    resource_text = "\n\n".join(
        f"## {item.title}\n类型：{item.resource_type}\n内容：{(item.content or '')[:2400]}"
        for item in resources
    )
    source_resource_ids = [item.id for item in resources]

    return {
        "brand": {"product_name": "智径互动课堂", "engine": "OpenMAIC", "adapter": "zhijing-openmaic-v1"},
        "course": {"id": course_id, "name": course.name if course else f"课程 {course_id}", "description": course.description if course else ""},
        "knowledge_node": {"id": knowledge_node_id, "name": node_name or knowledge_node_id},
        "student_profile": {
            "major": profile.major if profile else None,
            "grade": profile.grade if profile else None,
            "knowledge_base": profile.knowledge_base if profile else None,
            "learning_goal": profile.learning_goal if profile else None,
            "learning_pace": profile.learning_pace if profile else None,
            "cognitive_style": profile.cognitive_style if profile else None,
            "weak_points": weak_points,
            "resource_preference": profile.resource_preference if profile else None,
            "resource_blueprint": _json_or_none(profile.resource_blueprint_json if profile else None) or {},
        },
        "learning_context": {
            "path_node_id": path_node.id if path_node else None,
            "branch_id": branch_id,
            "depth": path_node.depth if path_node else "standard",
            "personalization_strategy": path_node.personalization_strategy if path_node else "standard",
            "resource_plan": _json_or_none(path_node.resource_plan_json if path_node else None) or [],
            "task_profile": _json_or_none(path_node.task_profile_json if path_node else None) or {},
            "success_criteria": path_node.success_criteria if path_node else "",
            "remediation_strategy": path_node.remediation_strategy if path_node else "",
            "priority_score": path_node.priority_score if path_node else 50,
        },
        "resource_bundle": {
            "source_resource_ids": source_resource_ids,
            "text": resource_text,
        },
        "classroom_strategy": {
            "language": "zh-CN",
            "must_focus_on": weak_points,
            "interaction_style": profile.cognitive_style if profile and profile.cognitive_style else "案例驱动",
            "success_criteria": path_node.success_criteria if path_node else "",
        },
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
```

在 `backend/app/agents/classroom_agent.py` 写入：

```python
from sqlalchemy.orm import Session

from app.services.personalized_classroom import build_personalized_classroom_spec


class PersonalizedClassroomAgent:
    name = "personalized_classroom_agent"
    description = "Builds a Zhijing personalized classroom specification for OpenMAIC."

    def build_spec(
        self,
        db: Session,
        user_id: int,
        course_id: int,
        knowledge_node_id: str,
        node_name: str | None = None,
        branch_id: int | None = None,
    ) -> dict:
        return build_personalized_classroom_spec(
            db,
            user_id=user_id,
            course_id=course_id,
            knowledge_node_id=knowledge_node_id,
            node_name=node_name,
            branch_id=branch_id,
        )
```

- [ ] **步骤 4：运行测试验证通过**

运行：`pytest tests\test_personalized_classroom_spec.py -q`

预期：PASS。

- [ ] **步骤 5：Commit**

```bash
git add backend/app/schemas/classroom.py backend/app/services/personalized_classroom.py backend/app/agents/classroom_agent.py tests/test_personalized_classroom_spec.py
git commit -m "feat: build personalized classroom spec"
```

---

## 任务 2：后端生成运行、复用和保存闭环

**文件：**
- 创建：`backend/app/services/openmaic_client.py`
- 修改：`backend/app/services/personalized_classroom.py`
- 测试：`tests/test_personalized_classroom_generation.py`

- [ ] **步骤 1：编写失败的生成服务测试**

在 `tests/test_personalized_classroom_generation.py` 写入：

```python
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base
from app.models.resource import ResourceItem
from app.services.personalized_classroom import (
    CLASSROOM_RUNS,
    get_personalized_classroom_status,
    start_personalized_classroom_generation,
)
from app.services.resource import OPENMAIC_CLASSROOM_RESOURCE_TYPE


class FakeOpenmaicClient:
    def __init__(self):
        self.started_specs = []

    def start_zhijing_classroom(self, spec):
        self.started_specs.append(spec)
        return {"jobId": "job_123", "pollIntervalMs": 2500}

    def get_classroom_job(self, job_id):
        return {
            "jobId": job_id,
            "status": "succeeded",
            "done": True,
            "result": {"classroomId": "cls_001", "url": "http://localhost:3000/classroom/cls_001", "scenesCount": 4},
            "error": None,
        }


def test_start_reuses_existing_published_classroom_resource():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    client = FakeOpenmaicClient()

    with Session(engine) as db:
        db.add(ResourceItem(
            id=81,
            user_id=7,
            knowledge_node_id="linear-regression",
            course_id=2,
            resource_type=OPENMAIC_CLASSROOM_RESOURCE_TYPE,
            title="智径互动课堂 - 线性回归",
            content="http://localhost:3000/classroom/existing",
            status="published",
            metadata_json={"classroom_url": "http://localhost:3000/classroom/existing"},
        ))
        db.commit()

        result = start_personalized_classroom_generation(
            db,
            user_id=7,
            course_id=2,
            knowledge_node_id="linear-regression",
            node_name="线性回归",
            client=client,
        )

    assert result["status"] == "ready"
    assert result["resource_id"] == 81
    assert result["classroom_url"] == "http://localhost:3000/classroom/existing"
    assert client.started_specs == []


def test_status_saves_resource_when_openmaic_job_succeeds():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    CLASSROOM_RUNS.clear()
    client = FakeOpenmaicClient()

    with Session(engine) as db:
        start = start_personalized_classroom_generation(
            db,
            user_id=7,
            course_id=2,
            knowledge_node_id="linear-regression",
            node_name="线性回归",
            force_regenerate=True,
            client=client,
        )
        status = get_personalized_classroom_status(db, start["run_id"], client=client)
        saved = db.query(ResourceItem).filter(ResourceItem.resource_type == OPENMAIC_CLASSROOM_RESOURCE_TYPE).one()

    assert start["status"] == "running"
    assert start["openmaic_job_id"] == "job_123"
    assert status["status"] == "ready"
    assert status["resource_id"] == saved.id
    assert saved.title == "智径互动课堂 - 线性回归"
    assert saved.metadata_json["engine"] == "OpenMAIC"
    assert saved.metadata_json["personalization_version"] == "zhijing-openmaic-v1"
```

- [ ] **步骤 2：运行测试验证失败**

运行：`pytest tests\test_personalized_classroom_generation.py -q`

预期：FAIL，报错包含 `cannot import name 'CLASSROOM_RUNS'`。

- [ ] **步骤 3：实现 OpenMAIC client 和运行状态**

在 `backend/app/services/openmaic_client.py` 写入：

```python
import requests


class OpenmaicClient:
    def __init__(self, base_url: str = "http://localhost:3000", timeout_seconds: int = 30):
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def start_zhijing_classroom(self, spec: dict) -> dict:
        response = requests.post(
            f"{self.base_url}/api/zhijing-classroom",
            json=spec,
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        if not payload.get("success"):
            raise RuntimeError(payload.get("error") or "OpenMAIC classroom generation failed")
        return payload

    def get_classroom_job(self, job_id: str) -> dict:
        response = requests.get(
            f"{self.base_url}/api/generate-classroom/{job_id}",
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        if not payload.get("success"):
            raise RuntimeError(payload.get("error") or "OpenMAIC classroom status failed")
        return payload
```

扩展 `backend/app/services/personalized_classroom.py`：

```python
import uuid

from app.services.openmaic_client import OpenmaicClient
from app.services.resource import save_openmaic_classroom_resource

CLASSROOM_RUNS: dict[str, dict] = {}


def _existing_classroom(db: Session, user_id: int, course_id: int, knowledge_node_id: str):
    return db.execute(
        select(ResourceItem)
        .where(
            ResourceItem.user_id == user_id,
            ResourceItem.course_id == course_id,
            ResourceItem.knowledge_node_id == knowledge_node_id,
            ResourceItem.resource_type == OPENMAIC_CLASSROOM_RESOURCE_TYPE,
            ResourceItem.status == "published",
        )
        .order_by(ResourceItem.id.desc())
        .limit(1)
    ).scalar_one_or_none()


def _classroom_url(item: ResourceItem) -> str | None:
    metadata = item.metadata_json or {}
    return metadata.get("classroom_url") or item.content


def start_personalized_classroom_generation(
    db: Session,
    user_id: int,
    course_id: int,
    knowledge_node_id: str,
    node_name: str | None = None,
    branch_id: int | None = None,
    force_regenerate: bool = False,
    client: OpenmaicClient | None = None,
) -> dict:
    if not force_regenerate:
        existing = _existing_classroom(db, user_id, course_id, knowledge_node_id)
        if existing:
            return {
                "run_id": f"resource-{existing.id}",
                "status": "ready",
                "resource_id": existing.id,
                "classroom_url": _classroom_url(existing),
                "openmaic_job_id": None,
                "poll_interval_ms": 3000,
                "message": "Reused existing personalized classroom",
            }

    spec = build_personalized_classroom_spec(db, user_id, course_id, knowledge_node_id, node_name, branch_id)
    openmaic = client or OpenmaicClient()
    started = openmaic.start_zhijing_classroom(spec)
    run_id = uuid.uuid4().hex
    CLASSROOM_RUNS[run_id] = {
        "status": "running",
        "openmaic_job_id": started["jobId"],
        "spec": spec,
        "user_id": user_id,
        "course_id": course_id,
        "knowledge_node_id": knowledge_node_id,
        "node_name": node_name or knowledge_node_id,
        "branch_id": branch_id,
    }
    return {
        "run_id": run_id,
        "status": "running",
        "resource_id": None,
        "classroom_url": None,
        "openmaic_job_id": started["jobId"],
        "poll_interval_ms": int(started.get("pollIntervalMs") or 3000),
        "message": "Personalized classroom generation started",
    }


def get_personalized_classroom_status(
    db: Session,
    run_id: str,
    client: OpenmaicClient | None = None,
) -> dict:
    run = CLASSROOM_RUNS.get(run_id)
    if not run:
        return {"run_id": run_id, "status": "not_found", "resource_id": None, "classroom_url": None, "openmaic_job_id": None, "poll_interval_ms": 3000, "message": "Classroom run not found"}
    if run.get("resource_id"):
        return {"run_id": run_id, "status": "ready", "resource_id": run["resource_id"], "classroom_url": run["classroom_url"], "openmaic_job_id": run["openmaic_job_id"], "poll_interval_ms": 3000, "message": "Personalized classroom is ready"}

    openmaic = client or OpenmaicClient()
    job = openmaic.get_classroom_job(run["openmaic_job_id"])
    if job.get("status") == "failed":
        run["status"] = "error"
        return {"run_id": run_id, "status": "error", "resource_id": None, "classroom_url": None, "openmaic_job_id": run["openmaic_job_id"], "poll_interval_ms": 3000, "message": job.get("error") or "OpenMAIC generation failed"}
    if not job.get("done"):
        return {"run_id": run_id, "status": "running", "resource_id": None, "classroom_url": None, "openmaic_job_id": run["openmaic_job_id"], "poll_interval_ms": int(job.get("pollIntervalMs") or 3000), "message": job.get("message") or "OpenMAIC generation running"}

    result = job["result"]
    saved = save_openmaic_classroom_resource(
        db,
        knowledge_node_id=run["knowledge_node_id"],
        course_id=run["course_id"],
        user_id=run["user_id"],
        node_name=run["node_name"],
        classroom_id=result["classroomId"],
        classroom_url=result["url"],
        job_id=run["openmaic_job_id"],
        scenes_count=result.get("scenesCount"),
        source_resource_ids=run["spec"]["resource_bundle"]["source_resource_ids"],
    )
    item = db.get(ResourceItem, saved["resource_id"])
    if item:
        item.metadata_json = {
            **(item.metadata_json or {}),
            "engine": "OpenMAIC",
            "adapter": "zhijing-openmaic-v1",
            "personalization_version": "zhijing-openmaic-v1",
            "focus_weak_points": run["spec"]["classroom_strategy"]["must_focus_on"],
            "path_node_id": run["spec"]["learning_context"]["path_node_id"],
            "branch_id": run["branch_id"],
        }
        db.commit()
    run.update({"status": "ready", "resource_id": saved["resource_id"], "classroom_url": result["url"]})
    return {"run_id": run_id, "status": "ready", "resource_id": saved["resource_id"], "classroom_url": result["url"], "openmaic_job_id": run["openmaic_job_id"], "poll_interval_ms": 3000, "message": "Personalized classroom is ready"}
```

- [ ] **步骤 4：运行测试验证通过**

运行：`pytest tests\test_personalized_classroom_generation.py -q`

预期：PASS。

- [ ] **步骤 5：Commit**

```bash
git add backend/app/services/openmaic_client.py backend/app/services/personalized_classroom.py tests/test_personalized_classroom_generation.py
git commit -m "feat: orchestrate personalized classroom generation"
```

---

## 任务 3：后端课堂 API

**文件：**
- 创建：`backend/app/api/classroom.py`
- 修改：`backend/app/main.py`
- 测试：`tests/test_classroom_api.py`

- [ ] **步骤 1：编写失败的 API 测试**

在 `tests/test_classroom_api.py` 写入：

```python
import sys
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app
from app.api import classroom as classroom_api


def test_generate_classroom_api_returns_backend_run(monkeypatch):
    monkeypatch.setattr(classroom_api.auth_service, "get_current_user", lambda token, db: SimpleNamespace(id=7))
    monkeypatch.setattr(classroom_api.classroom_service, "start_personalized_classroom_generation", lambda db, **kwargs: {
        "run_id": "run_1",
        "status": "running",
        "resource_id": None,
        "classroom_url": None,
        "openmaic_job_id": "job_1",
        "poll_interval_ms": 3000,
        "message": "Personalized classroom generation started",
    })

    response = TestClient(app).post(
        "/api/classroom/generate",
        headers={"Authorization": "Bearer test-token"},
        json={"course_id": 2, "knowledge_node_id": "linear-regression", "node_name": "线性回归"},
    )

    assert response.status_code == 200
    assert response.json()["data"]["run_id"] == "run_1"
    assert response.json()["data"]["openmaic_job_id"] == "job_1"


def test_status_api_returns_not_found_as_404(monkeypatch):
    monkeypatch.setattr(classroom_api.auth_service, "get_current_user", lambda token, db: SimpleNamespace(id=7))
    monkeypatch.setattr(classroom_api.classroom_service, "get_personalized_classroom_status", lambda db, run_id: {
        "run_id": run_id,
        "status": "not_found",
        "resource_id": None,
        "classroom_url": None,
        "openmaic_job_id": None,
        "poll_interval_ms": 3000,
        "message": "Classroom run not found",
    })

    response = TestClient(app).get(
        "/api/classroom/status/missing",
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 404
```

- [ ] **步骤 2：运行测试验证失败**

运行：`pytest tests\test_classroom_api.py -q`

预期：FAIL，报错包含 `cannot import name 'classroom' from 'app.api'` 或接口返回 404。

- [ ] **步骤 3：实现课堂 API 并注册路由**

在 `backend/app/api/classroom.py` 写入：

```python
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.auth import ApiResponse
from app.schemas.classroom import (
    ClassroomEventRequest,
    GeneratePersonalizedClassroomRequest,
)
from app.services import auth as auth_service
from app.services import personalized_classroom as classroom_service

router = APIRouter(prefix="/api/classroom", tags=["personalized_classroom"])
security = HTTPBearer()


@router.post("/generate", response_model=ApiResponse)
def generate_personalized_classroom(
    req: GeneratePersonalizedClassroomRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    result = classroom_service.start_personalized_classroom_generation(
        db,
        user_id=user.id,
        course_id=req.course_id,
        knowledge_node_id=req.knowledge_node_id,
        node_name=req.node_name,
        branch_id=req.branch_id,
        force_regenerate=req.force_regenerate,
    )
    return ApiResponse(data=result)


@router.get("/status/{run_id}", response_model=ApiResponse)
def get_personalized_classroom_status(
    run_id: str,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    auth_service.get_current_user(cred.credentials, db)
    result = classroom_service.get_personalized_classroom_status(db, run_id)
    if result.get("status") == "not_found":
        raise HTTPException(status_code=404, detail=result["message"])
    return ApiResponse(data=result)


@router.post("/events", response_model=ApiResponse)
def record_personalized_classroom_event(
    req: ClassroomEventRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    result = classroom_service.record_personalized_classroom_event(
        db,
        user_id=user.id,
        resource_id=req.resource_id,
        event_type=req.event_type,
        progress_percent=req.progress_percent,
        duration_seconds=req.duration_seconds,
        rating=req.rating,
        note=req.note,
    )
    if result.get("error"):
        raise HTTPException(status_code=404 if result.get("status") == "not_found" else 400, detail=result["error"])
    return ApiResponse(data=result)
```

在 `backend/app/main.py` 增加导入和注册：

```python
from app.api.classroom import router as classroom_router
```

```python
app.include_router(classroom_router)
```

- [ ] **步骤 4：实现事件代理函数**

在 `backend/app/services/personalized_classroom.py` 增加：

```python
from app.services.resource import record_resource_learning_event


def record_personalized_classroom_event(
    db: Session,
    user_id: int,
    resource_id: int,
    event_type: str,
    progress_percent: int | None = None,
    duration_seconds: int | None = None,
    rating: int | None = None,
    note: str | None = None,
) -> dict:
    return record_resource_learning_event(
        db,
        user_id=user_id,
        resource_id=resource_id,
        event_type=event_type,
        progress_percent=progress_percent,
        duration_seconds=duration_seconds,
        rating=rating,
        note=note,
    )
```

- [ ] **步骤 5：运行测试验证通过**

运行：`pytest tests\test_classroom_api.py tests\test_personalized_classroom_generation.py -q`

预期：PASS。

- [ ] **步骤 6：Commit**

```bash
git add backend/app/api/classroom.py backend/app/main.py backend/app/services/personalized_classroom.py tests/test_classroom_api.py
git commit -m "feat: expose personalized classroom api"
```

---

## 任务 4：OpenMAIC 智径适配接口

**文件：**
- 创建：`OpenMAIC/lib/server/zhijing-classroom-adapter.ts`
- 创建：`OpenMAIC/tests/zhijing-classroom-adapter.test.ts`
- 创建：`OpenMAIC/app/api/zhijing-classroom/route.ts`

- [ ] **步骤 1：编写失败的 adapter 测试**

在 `OpenMAIC/tests/zhijing-classroom-adapter.test.ts` 写入：

```typescript
import { describe, expect, it } from 'vitest';
import { buildZhijingGenerateClassroomInput } from '@/lib/server/zhijing-classroom-adapter';

describe('buildZhijingGenerateClassroomInput', () => {
  it('adds Zhijing personalization and source resources to OpenMAIC input', () => {
    const input = buildZhijingGenerateClassroomInput({
      brand: { product_name: '智径互动课堂', engine: 'OpenMAIC', adapter: 'zhijing-openmaic-v1' },
      course: { id: 2, name: '机器学习', description: '回归与分类' },
      knowledge_node: { id: 'linear-regression', name: '线性回归' },
      student_profile: {
        major: '软件工程',
        grade: '大二',
        learning_goal: '能独立解释线性回归',
        cognitive_style: '案例驱动',
        weak_points: ['损失函数', '梯度下降'],
        resource_preference: '视频+练习',
      },
      learning_context: {
        path_node_id: 31,
        branch_id: null,
        depth: 'deep',
        personalization_strategy: 'remedial',
        success_criteria: '能够写出 MSE',
        remediation_strategy: '先可视化再练习',
      },
      resource_bundle: {
        source_resource_ids: [101, 102],
        text: '## 线性回归讲义\nMSE 是常用损失函数',
      },
      classroom_strategy: {
        language: 'zh-CN',
        must_focus_on: ['损失函数', '梯度下降'],
        interaction_style: '案例驱动',
        success_criteria: '能够写出 MSE',
      },
      created_at: '2026-07-13T00:00:00Z',
    });

    expect(input.agentMode).toBe('generate');
    expect(input.requirement).toContain('智径互动课堂 - 线性回归');
    expect(input.requirement).toContain('必须聚焦薄弱点：损失函数、梯度下降');
    expect(input.requirement).toContain('个性化策略：remedial');
    expect(input.pdfContent?.text).toContain('MSE 是常用损失函数');
  });
});
```

- [ ] **步骤 2：运行测试验证失败**

运行：`cd OpenMAIC; pnpm.cmd vitest run tests/zhijing-classroom-adapter.test.ts`

预期：FAIL，报错包含 `Cannot find module '@/lib/server/zhijing-classroom-adapter'`。

- [ ] **步骤 3：实现 adapter helper**

在 `OpenMAIC/lib/server/zhijing-classroom-adapter.ts` 写入：

```typescript
import type { GenerateClassroomInput } from '@/lib/server/classroom-generation';

export interface ZhijingClassroomSpec {
  brand: { product_name: string; engine: string; adapter: string };
  course: { id: number; name: string; description?: string | null };
  knowledge_node: { id: string; name: string };
  student_profile: Record<string, unknown> & {
    learning_goal?: string | null;
    cognitive_style?: string | null;
    weak_points?: string[];
    resource_preference?: string | null;
  };
  learning_context: Record<string, unknown> & {
    depth?: string | null;
    personalization_strategy?: string | null;
    success_criteria?: string | null;
    remediation_strategy?: string | null;
  };
  resource_bundle: { source_resource_ids: number[]; text: string };
  classroom_strategy: {
    language: string;
    must_focus_on: string[];
    interaction_style: string;
    success_criteria?: string | null;
  };
  created_at: string;
}

export function buildZhijingGenerateClassroomInput(spec: ZhijingClassroomSpec): GenerateClassroomInput {
  const weakPoints = spec.classroom_strategy.must_focus_on.join('、') || '当前知识点核心概念';
  const requirement = [
    `${spec.brand.product_name} - ${spec.knowledge_node.name}`,
    `课程：${spec.course.name}`,
    `知识点：${spec.knowledge_node.name} (${spec.knowledge_node.id})`,
    `学生目标：${spec.student_profile.learning_goal || '掌握本知识点并完成练习'}`,
    `认知风格：${spec.student_profile.cognitive_style || spec.classroom_strategy.interaction_style}`,
    `资源偏好：${spec.student_profile.resource_preference || '多模态讲解与互动练习'}`,
    `个性化策略：${spec.learning_context.personalization_strategy || 'standard'}`,
    `学习深度：${spec.learning_context.depth || 'standard'}`,
    `必须聚焦薄弱点：${weakPoints}`,
    `补救策略：${spec.learning_context.remediation_strategy || '先讲清关键概念，再通过互动检查理解'}`,
    `达成标准：${spec.classroom_strategy.success_criteria || spec.learning_context.success_criteria || '学生能解释概念并完成课堂互动题'}`,
    '课堂要求：使用中文；生成 3 到 5 个多智能体互动场景；必须体现教师引导、学生追问、练习反馈；不要把 OpenMAIC 作为品牌名展示给学习者。',
  ].join('\n');

  return {
    requirement,
    pdfContent: {
      text: [
        '# 智径个性化课堂上下文',
        `来源资源 ID：${spec.resource_bundle.source_resource_ids.join(', ')}`,
        '',
        spec.resource_bundle.text || '当前节点没有可用的已生成资源，请根据个性化规格生成基础课堂。',
      ].join('\n'),
      images: [],
    },
    enableWebSearch: true,
    enableImageGeneration: false,
    enableVideoGeneration: false,
    enableTTS: false,
    agentMode: 'generate',
  };
}
```

- [ ] **步骤 4：实现 OpenMAIC API route**

在 `OpenMAIC/app/api/zhijing-classroom/route.ts` 写入：

```typescript
import { after, type NextRequest } from 'next/server';
import { nanoid } from 'nanoid';
import { apiError, apiSuccess } from '@/lib/server/api-response';
import { runClassroomGenerationJob } from '@/lib/server/classroom-job-runner';
import { createClassroomGenerationJob } from '@/lib/server/classroom-job-store';
import { buildRequestOrigin } from '@/lib/server/classroom-storage';
import { buildZhijingGenerateClassroomInput, type ZhijingClassroomSpec } from '@/lib/server/zhijing-classroom-adapter';

export const maxDuration = 30;

export async function POST(req: NextRequest) {
  try {
    const spec = (await req.json()) as ZhijingClassroomSpec;
    if (!spec?.knowledge_node?.name || !spec?.brand?.adapter) {
      return apiError('INVALID_ZHIJING_SPEC', 400, 'Invalid Zhijing classroom specification');
    }

    const body = buildZhijingGenerateClassroomInput(spec);
    const baseUrl = buildRequestOrigin(req);
    const jobId = nanoid(10);
    const job = await createClassroomGenerationJob(jobId, body);
    const pollUrl = `${baseUrl}/api/generate-classroom/${jobId}`;

    after(() => runClassroomGenerationJob(jobId, body, baseUrl));

    return apiSuccess(
      {
        jobId,
        status: job.status,
        step: job.step,
        message: job.message,
        pollUrl,
        pollIntervalMs: 5000,
        adapter: spec.brand.adapter,
      },
      202,
    );
  } catch (error) {
    return apiError(
      'INTERNAL_ERROR',
      500,
      'Failed to create Zhijing classroom generation job',
      error instanceof Error ? error.message : String(error),
    );
  }
}
```

- [ ] **步骤 5：运行 OpenMAIC 测试**

运行：`cd OpenMAIC; pnpm.cmd vitest run tests/zhijing-classroom-adapter.test.ts`

预期：PASS。

- [ ] **步骤 6：Commit**

```bash
git add OpenMAIC/lib/server/zhijing-classroom-adapter.ts OpenMAIC/tests/zhijing-classroom-adapter.test.ts OpenMAIC/app/api/zhijing-classroom/route.ts
git commit -m "feat: add zhijing OpenMAIC classroom adapter"
```

---

## 任务 5：前端课堂 API 封装

**文件：**
- 创建：`frontend/src/api/classroom.ts`
- 创建：`frontend/src/api/classroom.test.ts`

- [ ] **步骤 1：编写失败的前端 API 测试**

在 `frontend/src/api/classroom.test.ts` 写入：

```typescript
import { afterEach, describe, expect, it, vi } from 'vitest';
import { generatePersonalizedClassroom, getPersonalizedClassroomStatus, recordClassroomEvent } from './classroom';

const fetchMock = vi.fn();
globalThis.fetch = fetchMock;

afterEach(() => {
  fetchMock.mockReset();
});

describe('classroom api', () => {
  it('posts generation request to project backend', async () => {
    fetchMock.mockResolvedValueOnce({
      ok: true,
      json: async () => ({ code: 0, data: { run_id: 'run_1', status: 'running' } }),
    });

    const result = await generatePersonalizedClassroom({
      course_id: 2,
      knowledge_node_id: 'linear-regression',
      node_name: '线性回归',
    });

    expect(fetchMock).toHaveBeenCalledWith('/api/classroom/generate', expect.objectContaining({ method: 'POST' }));
    expect(result.run_id).toBe('run_1');
  });

  it('polls classroom status and records completion event', async () => {
    fetchMock
      .mockResolvedValueOnce({ ok: true, json: async () => ({ code: 0, data: { run_id: 'run_1', status: 'ready' } }) })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ code: 0, data: { event_type: 'completed' } }) });

    await getPersonalizedClassroomStatus('run_1');
    await recordClassroomEvent({ resource_id: 5, course_id: 2, knowledge_node_id: 'linear-regression', event_type: 'completed', progress_percent: 100 });

    expect(fetchMock).toHaveBeenNthCalledWith(1, '/api/classroom/status/run_1', expect.objectContaining({ method: 'GET' }));
    expect(fetchMock).toHaveBeenNthCalledWith(2, '/api/classroom/events', expect.objectContaining({ method: 'POST' }));
  });
});
```

- [ ] **步骤 2：运行测试验证失败**

运行：`cd frontend; npx.cmd vitest --run --cache=false src/api/classroom.test.ts`

预期：FAIL，报错包含 `Failed to resolve import "./classroom"`。

- [ ] **步骤 3：实现前端 API**

在 `frontend/src/api/classroom.ts` 写入：

```typescript
interface ApiResponse<T> {
  code: number;
  message?: string;
  data: T;
}

export interface GeneratePersonalizedClassroomPayload {
  course_id: number;
  knowledge_node_id: string;
  node_name?: string;
  branch_id?: number;
  force_regenerate?: boolean;
}

export interface ClassroomRun {
  run_id: string;
  status: 'running' | 'ready' | 'error' | 'not_found';
  resource_id?: number | null;
  classroom_url?: string | null;
  openmaic_job_id?: string | null;
  poll_interval_ms?: number;
  message?: string;
}

export interface ClassroomEventPayload {
  resource_id: number;
  course_id: number;
  knowledge_node_id: string;
  event_type: 'viewed' | 'completed' | 'feedback';
  progress_percent?: number;
  duration_seconds?: number;
  rating?: number;
  note?: string;
}

async function request<T>(url: string, options: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
  });
  const json = (await res.json()) as ApiResponse<T>;
  if (!res.ok || json.code !== 0) {
    throw new Error(json.message || '课堂接口请求失败');
  }
  return json.data;
}

export function generatePersonalizedClassroom(payload: GeneratePersonalizedClassroomPayload): Promise<ClassroomRun> {
  return request<ClassroomRun>('/api/classroom/generate', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function getPersonalizedClassroomStatus(runId: string): Promise<ClassroomRun> {
  return request<ClassroomRun>(`/api/classroom/status/${encodeURIComponent(runId)}`, {
    method: 'GET',
  });
}

export function recordClassroomEvent(payload: ClassroomEventPayload): Promise<unknown> {
  return request<unknown>('/api/classroom/events', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}
```

- [ ] **步骤 4：运行测试验证通过**

运行：`cd frontend; npx.cmd vitest --run --cache=false src/api/classroom.test.ts`

预期：PASS。

- [ ] **步骤 5：Commit**

```bash
git add frontend/src/api/classroom.ts frontend/src/api/classroom.test.ts
git commit -m "feat: add personalized classroom frontend api"
```

---

## 任务 6：学习页切换到后端课堂 Agent

**文件：**
- 修改：`frontend/src/views/learning/NodeStudyView.vue`
- 修改：`frontend/src/api/openmaic.ts`
- 测试：`frontend/src/api/openmaic.test.ts`
- 测试：`frontend/src/views/learning/NodeStudyView.layout.test.ts`

- [ ] **步骤 1：编写或调整失败测试**

在 `frontend/src/api/openmaic.test.ts` 保留 `resolveClassroomUrl` 相关测试，删除对“学习页生成必须调用 OpenMAIC API”的断言。新增断言：

```typescript
import { describe, expect, it } from 'vitest';
import { resolveClassroomUrl } from './openmaic';

describe('resolveClassroomUrl', () => {
  it('keeps absolute classroom urls returned by backend saved resource', () => {
    expect(resolveClassroomUrl({ classroomId: 'cls_1', url: 'http://localhost:3000/classroom/cls_1' })).toBe('http://localhost:3000/classroom/cls_1');
  });
});
```

在 `frontend/src/views/learning/NodeStudyView.layout.test.ts` 增加一个静态导入约束测试：

```typescript
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

describe('NodeStudyView classroom integration', () => {
  it('uses project backend classroom api for generation', () => {
    const source = readFileSync(resolve(__dirname, 'NodeStudyView.vue'), 'utf-8');
    expect(source).toContain("from '@/api/classroom'");
    expect(source).not.toContain('generateClassroom');
    expect(source).not.toContain('pollClassroomJob');
  });
});
```

- [ ] **步骤 2：运行测试验证失败**

运行：`cd frontend; npx.cmd vitest --run --cache=false src/api/openmaic.test.ts src/views/learning/NodeStudyView.layout.test.ts`

预期：FAIL，`NodeStudyView.vue` 仍包含 `generateClassroom` 或 `pollClassroomJob`。

- [ ] **步骤 3：替换 NodeStudyView 生成流程**

在 `frontend/src/views/learning/NodeStudyView.vue`：

1. 删除这些导入：

```typescript
import { generateClassroom, pollClassroomJob, resolveClassroomUrl } from '@/api/openmaic';
import { buildOpenmaicResourceBundle, canStartOpenmaicClassroom, findOpenmaicClassroomResource, getOpenmaicClassroomUrl } from '@/lib/openmaicResourceBundle';
```

2. 增加这些导入：

```typescript
import { generatePersonalizedClassroom, getPersonalizedClassroomStatus, recordClassroomEvent } from '@/api/classroom';
import { resolveClassroomUrl } from '@/api/openmaic';
import { findOpenmaicClassroomResource, getOpenmaicClassroomUrl } from '@/lib/openmaicResourceBundle';
```

3. 将 `ensureClassroom()` 中构建 bundle 和直连 OpenMAIC 的代码替换为：

```typescript
const start = await generatePersonalizedClassroom({
  course_id: courseId.value,
  knowledge_node_id: currentNode.value.knowledge_node_id,
  node_name: currentNode.value.knowledge_node_name,
  branch_id: currentBranch.value?.id,
  force_regenerate: false,
});

if (start.status === 'ready' && start.classroom_url) {
  classroomUrl.value = start.classroom_url;
  classroomResourceId.value = start.resource_id ?? null;
  return;
}

let status = start;
while (status.status === 'running') {
  await new Promise((resolve) => window.setTimeout(resolve, status.poll_interval_ms ?? 3000));
  status = await getPersonalizedClassroomStatus(status.run_id);
}

if (status.status !== 'ready' || !status.classroom_url) {
  throw new Error(status.message || '个性化课堂生成失败');
}

classroomUrl.value = resolveClassroomUrl({
  classroomId: status.openmaic_job_id || String(status.resource_id || ''),
  url: status.classroom_url,
});
classroomResourceId.value = status.resource_id ?? null;
```

4. 在 iframe 加载完成或用户完成课堂按钮所在位置调用：

```typescript
if (classroomResourceId.value) {
  await recordClassroomEvent({
    resource_id: classroomResourceId.value,
    course_id: courseId.value,
    knowledge_node_id: currentNode.value.knowledge_node_id,
    event_type: 'completed',
    progress_percent: 100,
  });
}
```

- [ ] **步骤 4：运行前端测试和构建**

运行：

```bash
cd frontend
npx.cmd vitest --run --cache=false src/api/classroom.test.ts src/api/openmaic.test.ts src/views/learning/NodeStudyView.layout.test.ts
npm.cmd run build
```

预期：Vitest PASS；Vite build PASS，可接受已有 chunk size warning。

- [ ] **步骤 5：Commit**

```bash
git add frontend/src/views/learning/NodeStudyView.vue frontend/src/api/openmaic.ts frontend/src/api/openmaic.test.ts frontend/src/views/learning/NodeStudyView.layout.test.ts
git commit -m "feat: route learning classroom generation through backend"
```

---

## 任务 7：文档、许可和演示启动说明

**文件：**
- 创建：`docs/openmaic-personalized-classroom.md`
- 修改：`README.md`

- [ ] **步骤 1：编写文档内容**

在 `docs/openmaic-personalized-classroom.md` 写入：

```markdown
# 智径互动课堂 OpenMAIC 个性化集成

## 定位

本项目把 OpenMAIC 作为“智径互动课堂 Agent”的生成引擎使用。学生在学习路径节点中点击互动课堂时，前端只调用本项目后端；后端基于学生画像、路径节点、已生成资源和评估反馈构建个性化课堂规格，再调用 OpenMAIC 的智径适配接口。

## 个性化输入

- 学生画像：专业、年级、知识基础、学习目标、节奏、认知风格、薄弱点、资源偏好。
- 学习路径：当前知识点、路径节点、学习深度、个性化策略、成功标准、补救策略。
- 资源上下文：讲义、测验、视频、思维导图、代码案例等已发布资源。
- 学习闭环：课堂完成事件会写回资源学习事件和评价时间线。

## 启动

```powershell
cd D:\26soft\OpenMAIC
pnpm.cmd dev

cd D:\26soft\backend
uvicorn app.main:app --reload

cd D:\26soft\frontend
npm.cmd run dev
```

## 许可说明

OpenMAIC 使用 AGPL-3.0 许可证。本仓库保留 OpenMAIC 原始许可证，并在答辩材料中说明：智径项目新增的是后端个性化规格构建、课堂 Agent 编排、学习事件闭环和前端集成；OpenMAIC 作为互动课堂生成与播放引擎被适配使用。
```

在 `README.md` 增加一节：

```markdown
## 智径互动课堂

学习路径节点中的互动课堂由本项目后端 `/api/classroom/*` 统一编排。后端构建个性化课堂规格后调用 OpenMAIC `/api/zhijing-classroom`，生成结果保存为 `openmaic_classroom` 资源，可在学习页、资源页和复习页复用。详细说明见 `docs/openmaic-personalized-classroom.md`。
```

- [ ] **步骤 2：运行文档检查**

运行：`git diff --check`

预期：无输出。

- [ ] **步骤 3：Commit**

```bash
git add docs/openmaic-personalized-classroom.md README.md
git commit -m "docs: document personalized OpenMAIC classroom workflow"
```

---

## 任务 8：总体验证

**文件：**
- 修改：无，除非验证发现明确失败点。

- [ ] **步骤 1：后端静态编译**

运行：

```bash
python -m py_compile backend\app\main.py backend\app\api\classroom.py backend\app\services\personalized_classroom.py backend\app\services\openmaic_client.py backend\app\agents\classroom_agent.py backend\app\schemas\classroom.py
```

预期：无输出且退出码 0。

- [ ] **步骤 2：后端测试**

运行：

```bash
pytest tests\test_personalized_classroom_spec.py tests\test_personalized_classroom_generation.py tests\test_classroom_api.py tests\test_resource_learning_events.py -q
```

预期：PASS。允许已有第三方库 warning。

- [ ] **步骤 3：前端测试和构建**

运行：

```bash
cd frontend
npx.cmd vitest --run --cache=false src/api/classroom.test.ts src/api/openmaic.test.ts src/views/learning/NodeStudyView.layout.test.ts
npm.cmd run build
```

预期：Vitest PASS；Vite build PASS。允许已有 chunk size warning。

- [ ] **步骤 4：OpenMAIC adapter 测试**

运行：

```bash
cd OpenMAIC
pnpm.cmd vitest run tests/zhijing-classroom-adapter.test.ts
```

预期：PASS。

- [ ] **步骤 5：端到端手工验收**

启动：

```powershell
cd D:\26soft\OpenMAIC
pnpm.cmd dev
```

```powershell
cd D:\26soft\backend
uvicorn app.main:app --reload
```

```powershell
cd D:\26soft\frontend
npm.cmd run dev
```

验收路径：

1. 登录前端，进入学习路径中的一个节点。
2. 确认该节点已经生成至少一个普通资源。
3. 点击互动课堂。
4. 后端日志应出现 `/api/classroom/generate`，OpenMAIC 日志应出现 `/api/zhijing-classroom`。
5. 课堂生成完成后，数据库 `resource_item.resource_type` 应有 `openmaic_classroom`，`metadata_json.adapter` 应为 `zhijing-openmaic-v1`。
6. 重新进入同一节点，前端应复用已保存课堂，不再触发 OpenMAIC 新 job。
7. 完成课堂后，评价历史或资源学习事件中应出现该课堂完成记录。

- [ ] **步骤 6：最终状态检查**

运行：

```bash
git status --short
git log --oneline -5
```

预期：工作区只包含本计划内文件改动；最近提交包含本计划任务提交。

---

## 自检结果

- 规格覆盖：设计文档中的后端 Agent、OpenMAIC adapter、前端调用替换、资源复用、事件闭环、许可说明都已对应到任务。
- 类型一致：计划中统一使用 `GeneratePersonalizedClassroomRequest`、`ClassroomRunResponse`、`ClassroomEventRequest`、`build_personalized_classroom_spec`、`start_personalized_classroom_generation`、`get_personalized_classroom_status`、`record_personalized_classroom_event`。
- 风险控制：不新建数据库表，优先复用 `ResourceItem`、`ResourceLearningEvent`、`FeedbackEvent` 和现有 OpenMAIC job store；生成状态采用后端进程内 run map，课堂成品落库后可长期复用。
