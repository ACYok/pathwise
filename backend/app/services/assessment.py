"""评估服务 — 节点评估、补强生成、课程评估。"""

import asyncio
import json
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents.base import AgentInput
from app.agents.evaluator import (
    CourseAssessmentAgent,
    NodeEvaluationAgent,
    ReinforcementAgent,
)
from app.models.assessment import CourseLearningAssessment, FeedbackEvent, PathNodeResourceMap
from app.models.learning_path import LearningPathBranch, LearningPathNode
from app.models.resource import ResourceItem
from app.models.student_profile import StudentProfile
from app.services.knowledge import search_knowledge

logger = logging.getLogger(__name__)

def _run_noncritical_side_effect(db: Session, label: str, action):
    try:
        action()
    except Exception as exc:
        db.rollback()
        logger.warning("%s failed (non-critical): %s", label, exc)


def _load_published_quiz_questions(
    db: Session, knowledge_node_id: str, course_id: int, user_id: int | None = None
) -> list[dict]:
    # 用户态严格按归属取题库；user_id=None 仅供内部/迁移调用（不加归属过滤）
    owner_filter = [ResourceItem.user_id == user_id] if user_id is not None else []
    item = db.execute(
        select(ResourceItem)
        .where(
            ResourceItem.knowledge_node_id == knowledge_node_id,
            ResourceItem.course_id == course_id,
            ResourceItem.resource_type == "quiz",
            ResourceItem.status == "published",
            *owner_filter,
        )
        .order_by(ResourceItem.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if not item or not item.content:
        return []
    try:
        data = json.loads(item.content)
    except (TypeError, json.JSONDecodeError):
        return []
    questions = data.get("questions") if isinstance(data, dict) else None
    return questions if isinstance(questions, list) else []


def _answers_match(student_answer: str, correct_answer: str) -> bool:
    if not student_answer or not correct_answer:
        return False
    return (
        student_answer == correct_answer
        or student_answer.startswith(correct_answer)
        or student_answer.lower() == correct_answer.lower()
    )


def _question_answer(question: dict) -> str:
    return str(
        question.get("answer") or question.get("correct_answer") or question.get("correctAnswer") or ""
    ).strip()


def _verify_quiz_results(
    db: Session,
    node: LearningPathNode,
    course_id: int,
    user_id: int,
    quiz_results: list[dict],
) -> tuple[list[dict] | None, dict | None]:
    """按已发布题库重新判定每题对错，客户端提交的 is_correct 不作为依据。"""
    if not quiz_results:
        return None, {"error": "请先完成答题再提交评估", "status": "quiz_required"}

    questions = _load_published_quiz_questions(db, node.knowledge_node_id, course_id, user_id)
    if not questions:
        return None, {"error": "该节点暂无可用评估题，无法提交评估", "status": "quiz_missing"}

    question_texts = [str(question.get("question") or "").strip() for question in questions]
    text_to_index = {text: index for index, text in enumerate(question_texts) if text}

    verified: list[dict] = []
    used_indexes: set[int] = set()
    for index, result in enumerate(quiz_results):
        submitted_text = str(result.get("question") or "").strip()
        student_answer = str(result.get("student_answer") or "").strip()
        question_index = text_to_index.get(submitted_text) if submitted_text else None
        if question_index is None and not submitted_text and index < len(questions):
            question_index = index
        if question_index is None or question_index in used_indexes:
            verified.append({
                "question": submitted_text,
                "student_answer": student_answer,
                "correct_answer": "",
                "is_correct": False,
            })
            continue

        used_indexes.add(question_index)
        correct_answer = _question_answer(questions[question_index])
        verified.append({
            "question": question_texts[question_index] or submitted_text,
            "student_answer": student_answer,
            "correct_answer": correct_answer,
            "is_correct": _answers_match(student_answer, correct_answer),
        })

    for question_index, question in enumerate(questions):
        if question_index in used_indexes:
            continue
        verified.append({
            "question": question_texts[question_index],
            "student_answer": "",
            "correct_answer": _question_answer(question),
            "is_correct": False,
        })

    return verified, None



def _build_completed_branch_evaluation_result(
    db: Session,
    user_id: int,
    path,
    node: LearningPathNode,
    branch: LearningPathBranch,
) -> dict:
    event = db.execute(
        select(FeedbackEvent)
        .where(
            FeedbackEvent.user_id == user_id,
            FeedbackEvent.course_id == path.course_id,
            FeedbackEvent.node_id == node.id,
            FeedbackEvent.event_type == "branch_passed",
        )
        .order_by(FeedbackEvent.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    source = _safe_json_loads(event.source_data_json, {}) if event else {}

    path_response = None
    try:
        from app.services.path_planner import _build_path_response, _get_path_nodes

        path_response = _build_path_response(db, path, _get_path_nodes(db, path.id), "")
    except Exception as exc:
        logger.warning("Completed branch path response rebuild failed (non-critical): %s", exc)

    return {
        "node_id": node.id,
        "passed": True,
        "score": source.get("score", 0) or 0,
        "dimension_scores": source.get("dimension_scores", {}) or {},
        "understanding_summary": source.get("understanding_summary") or "该补强评估已完成。",
        "weak_points": source.get("weak_points", []) or [],
        "recommendation": source.get("recommendation", "") or "",
        "reinforcement_content": None,
        "branch_id": branch.id,
        "path": path_response,
        "path_adjusted": False,
        "path_adjustment": None,
    }


def evaluate_node_with_llm(
    db: Session,
    user_id: int,
    node_id: int,
    quiz_results: list[dict],
    study_duration_seconds: int = 0,
    code_practice: dict | None = None,
) -> dict:
    """使用 LLM 对学习节点进行多维评估。

    Returns:
        dict with: node_id, passed, score, dimension_scores, weak_points,
                   recommendation, reinforcement_content, branch_id
    """
    from app.services.path_planner import _pass_node

    node = db.get(LearningPathNode, node_id)
    if not node:
        return {"error": "节点不存在", "status": "not_found"}

    # 查路径权限
    from app.models.learning_path import LearningPath

    path = db.get(LearningPath, node.path_id)
    if not path or path.user_id != user_id:
        return {"error": "无权操作此节点", "status": "forbidden"}

    if node.status != "active":
        return {"error": f"节点状态为 {node.status}，无法评价", "status": "invalid_status"}

    quiz_results, quiz_error = _verify_quiz_results(db, node, path.course_id, user_id, quiz_results)
    if quiz_error:
        return quiz_error

    # 查画像
    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    ).scalar_one_or_none()

    profile_context = _build_profile_context(profile)

    # 从 Neo4j 获取节点详情
    node_name = _get_node_name(node.knowledge_node_id)
    node_description = ""

    # RAG 召回教材内容（必须限定课程，防止跨课程召回）
    chunks = search_knowledge(db, node_name, course_id=path.course_id, top_k=3)
    chunk_context = "\n\n".join(ch.get("content", "")[:1000] for ch in chunks)

    # 调用评估 Agent
    agent = NodeEvaluationAgent()
    agent_input = AgentInput(
        task_data={
            "node_name": node_name,
            "node_description": node_description,
            "quiz_results": quiz_results,
            "chunk_context": chunk_context,
            "profile_context": profile_context,
            "code_practice": code_practice,
        },
    )
    result = asyncio.run(agent.run(agent_input))

    if result.status.value == "error":
        return {"error": result.error or "评估失败", "status": "agent_error"}

    eval_data = result.data if result.data else {}
    _record_mastery_after_eval(db, user_id, path.course_id, node.knowledge_node_id, eval_data)

    if eval_data.get("passed"):
        # 通过 → 标记节点 + 增量更新画像 + 动态调整路径
        path_response = _pass_node(db, user_id, node, path)

        _incremental_update_profile(db, user_id, node_name, eval_data)

        _save_feedback(
            db, user_id, path.course_id, "node_passed", node_id,
            source_data={
                "score": eval_data.get("score"),
                "node_name": node_name,
                "dimension_scores": eval_data.get("dimension_scores", {}),
                "weak_points": eval_data.get("weak_points", []),
                "recommendation": eval_data.get("recommendation", ""),
            },
        )

        # ★ 触发动态路径调整
        path_adjustment = None
        try:
            from app.services.path_planner import adjust_path_after_evaluation
            path_adjustment = adjust_path_after_evaluation(
                db, user_id, path.id, node_id,
                {"node_name": node_name, "score": eval_data.get("score", 0),
                 "dimension_scores": eval_data.get("dimension_scores", {}),
                 "weak_points": eval_data.get("weak_points", []),
                 "recommendation": eval_data.get("recommendation", "")},
            )
        except Exception as e:
            logger.warning(f"Path adjustment failed (non-critical): {e}")

        return {
            "node_id": node_id,
            "passed": True,
            "score": eval_data.get("score", 0),
            "dimension_scores": eval_data.get("dimension_scores", {}),
            "understanding_summary": eval_data.get("understanding_summary", ""),
            "weak_points": eval_data.get("weak_points", []),
            "recommendation": eval_data.get("recommendation", ""),
            "reinforcement_content": None,
            "branch_id": None,
            "path": path_response,
            "path_adjusted": path_adjustment is not None,
            "path_adjustment": path_adjustment,
        }

    else:
        # 不通过 → 创建补强分支，只存评估数据，补强内容在进入副本时生成
        branch = _get_or_create_pending_branch(db, node, eval_data)
        node.status = "branching"
        db.commit()

        _save_feedback(
            db, user_id, path.course_id, "node_reinforced", node_id,
            source_data={
                "score": eval_data.get("score"),
                "dimension_scores": eval_data.get("dimension_scores", {}),
                "weak_points": eval_data.get("weak_points", []),
                "recommendation": eval_data.get("recommendation", ""),
                "node_name": node_name,
            },
        )

        _run_noncritical_side_effect(
            db,
            "Weak point profile update",
            lambda: _incremental_add_weak_points(db, user_id, eval_data),
        )

        return {
            "node_id": node_id,
            "passed": False,
            "score": eval_data.get("score", 0),
            "dimension_scores": eval_data.get("dimension_scores", {}),
            "understanding_summary": eval_data.get("understanding_summary", ""),
            "weak_points": eval_data.get("weak_points", []),
            "recommendation": eval_data.get("recommendation", ""),
            "reinforcement_content": None,
            "branch_id": branch.id,
        }


def evaluate_branch_with_llm(
    db: Session,
    user_id: int,
    branch_id: int,
    quiz_results: list[dict],
    study_duration_seconds: int = 0,
    code_practice: dict | None = None,
) -> dict:
    """使用 LLM 对补强分支（副本学习节点）进行多维评估。

    通过 → 原始节点 passed，解锁下一个节点。
    不通过 → 复用当前分支，根据薄弱点重新生成个性化补强内容。
    """
    from app.services.path_planner import _mark_node_branching_for_pending_branch, _pass_node

    branch = db.get(LearningPathBranch, branch_id)
    if not branch:
        return {"error": "分支不存在", "status": "not_found"}

    node = db.get(LearningPathNode, branch.node_id)
    if not node:
        return {"error": "关联节点不存在", "status": "not_found"}

    from app.models.learning_path import LearningPath

    path = db.get(LearningPath, node.path_id)
    if not path or path.user_id != user_id:
        return {"error": "无权操作此分支", "status": "forbidden"}

    if branch.status != "pending":
        if branch.status == "completed" and node.status in ("passed", "completed", "branch_passed"):
            return _build_completed_branch_evaluation_result(db, user_id, path, node, branch)
        return {"error": f"分支状态为 {branch.status}，无法继续评估", "status": "invalid_status"}

    quiz_results, quiz_error = _verify_quiz_results(db, node, path.course_id, user_id, quiz_results)
    if quiz_error:
        return quiz_error

    _mark_node_branching_for_pending_branch(node)
    db.flush()
    # 查画像
    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    ).scalar_one_or_none()

    profile_context = _build_profile_context(profile)

    # 从 Neo4j 获取节点详情
    node_name = _get_node_name(node.knowledge_node_id)

    # RAG 召回教材内容（必须限定课程，防止跨课程召回）
    chunks = search_knowledge(db, node_name, course_id=path.course_id, top_k=3)
    chunk_context = "\n\n".join(ch.get("content", "")[:1000] for ch in chunks)

    # 调用评估 Agent
    agent = NodeEvaluationAgent()
    agent_input = AgentInput(
        task_data={
            "node_name": node_name,
            "node_description": "",
            "quiz_results": quiz_results,
            "chunk_context": chunk_context,
            "profile_context": profile_context,
            "code_practice": code_practice,
        },
    )
    result = asyncio.run(agent.run(agent_input))

    if result.status.value == "error":
        return {"error": result.error or "评估失败", "status": "agent_error"}

    eval_data = result.data if result.data else {}
    _record_mastery_after_eval(db, user_id, path.course_id, node.knowledge_node_id, eval_data)
    _mark_node_branching_for_pending_branch(node)
    db.flush()

    if eval_data.get("passed"):
        # 通过 → 标记分支完成，原始节点 passed，解锁下一个 + 动态调整路径
        branch.status = "completed"
        db.flush()

        path_response = _pass_node(db, user_id, node, path)

        _run_noncritical_side_effect(
            db,
            "Profile update after branch pass",
            lambda: _incremental_update_profile(db, user_id, node_name, eval_data),
        )

        _run_noncritical_side_effect(
            db,
            "Branch passed feedback",
            lambda: _save_feedback(
                db, user_id, path.course_id, "branch_passed", node.id,
                source_data={
                    "score": eval_data.get("score"),
                    "node_name": node_name,
                    "dimension_scores": eval_data.get("dimension_scores", {}),
                    "weak_points": eval_data.get("weak_points", []),
                    "recommendation": eval_data.get("recommendation", ""),
                    "understanding_summary": eval_data.get("understanding_summary", ""),
                },
            ),
        )

        # ★ 触发动态路径调整
        path_adjustment = None
        try:
            from app.services.path_planner import adjust_path_after_evaluation
            path_adjustment = adjust_path_after_evaluation(
                db, user_id, path.id, node.id,
                {"node_name": node_name, "score": eval_data.get("score", 0),
                 "dimension_scores": eval_data.get("dimension_scores", {}),
                 "weak_points": eval_data.get("weak_points", []),
                 "recommendation": eval_data.get("recommendation", "")},
            )
        except Exception as e:
            logger.warning(f"Path adjustment failed (non-critical): {e}")

        return {
            "node_id": node.id,
            "passed": True,
            "score": eval_data.get("score", 0),
            "dimension_scores": eval_data.get("dimension_scores", {}),
            "understanding_summary": eval_data.get("understanding_summary", ""),
            "weak_points": eval_data.get("weak_points", []),
            "recommendation": eval_data.get("recommendation", ""),
            "reinforcement_content": None,
            "branch_id": branch.id,
            "path": path_response,
            "path_adjusted": path_adjustment is not None,
            "path_adjustment": path_adjustment,
        }

    else:
        # 不通过 → 复用当前分支，追加本轮评估数据，补强内容在下次进入副本时生成
        existing_reason = {}
        if branch.reason:
            try:
                existing_reason = json.loads(branch.reason)
            except json.JSONDecodeError:
                existing_reason = {}

        rounds = existing_reason.get("rounds", [])
        rounds.append({
            "round": len(rounds) + 1,
            "score": eval_data.get("score"),
            "weak_points": eval_data.get("weak_points", []),
            "recommendation": eval_data.get("recommendation", ""),
        })

        branch.reason = json.dumps({
            "weak_points": eval_data.get("weak_points", []),
            "recommendation": eval_data.get("recommendation", ""),
            "rounds": rounds,
        }, ensure_ascii=False)
        db.commit()

        _save_feedback(
            db, user_id, path.course_id, "branch_reinforced", node.id,
            source_data={
                "score": eval_data.get("score"),
                "dimension_scores": eval_data.get("dimension_scores", {}),
                "weak_points": eval_data.get("weak_points", []),
                "recommendation": eval_data.get("recommendation", ""),
                "node_name": node_name,
                "round": len(rounds),
            },
        )

        _run_noncritical_side_effect(
            db,
            "Weak point profile update after branch evaluation",
            lambda: _incremental_add_weak_points(db, user_id, eval_data),
        )

        return {
            "node_id": node.id,
            "passed": False,
            "score": eval_data.get("score", 0),
            "dimension_scores": eval_data.get("dimension_scores", {}),
            "understanding_summary": eval_data.get("understanding_summary", ""),
            "weak_points": eval_data.get("weak_points", []),
            "recommendation": eval_data.get("recommendation", ""),
            "reinforcement_content": None,
            "branch_id": branch.id,
        }


def generate_branch_content(db: Session, branch_id: int, user_id: int | None = None) -> dict:
    """为补强分支生成个性化学习内容。

    在学生进入副本学习节点时调用，根据分支中存储的评估数据
    （薄弱点、建议）生成针对性的补强材料。
    如果已有最新轮次的内容，直接返回已有资源。
    """
    branch = db.get(LearningPathBranch, branch_id)
    if not branch:
        return {"error": "分支不存在", "status": "not_found"}

    node = db.get(LearningPathNode, branch.node_id)
    if not node:
        return {"error": "关联节点不存在", "status": "not_found"}

    from app.models.learning_path import LearningPath

    path = db.get(LearningPath, node.path_id)
    if not path:
        return {"error": "关联路径不存在", "status": "not_found"}
    if user_id is not None and path.user_id != user_id:
        return {"error": "无权操作此分支", "status": "forbidden"}

    # 解析评估数据
    reason = {}
    if branch.reason:
        try:
            reason = json.loads(branch.reason)
        except json.JSONDecodeError:
            reason = {}

    rounds = reason.get("rounds", [])
    if not rounds:
        return {"error": "分支中没有评估数据", "status": "no_eval_data"}

    latest_round = rounds[-1]
    weak_points = latest_round.get("weak_points", reason.get("weak_points", []))
    recommendation = latest_round.get("recommendation", reason.get("recommendation", ""))
    round_num = latest_round.get("round", len(rounds))

    # 检查是否已有该轮次的生成内容（避免重复生成）
    existing = db.execute(
        select(ResourceItem).join(
            PathNodeResourceMap, PathNodeResourceMap.resource_item_id == ResourceItem.id
        ).where(
            PathNodeResourceMap.path_node_id == node.id,
            PathNodeResourceMap.resource_type == "doc",
            ResourceItem.resource_type == "doc",
            ResourceItem.title.like(f"%第{round_num}轮%"),
        ).order_by(ResourceItem.id.desc()).limit(1)
    ).scalar_one_or_none()

    if existing:
        return {
            "branch_id": branch_id,
            "node_name": _get_node_name(node.knowledge_node_id),
            "round": round_num,
            "content": existing.content,
            "resource_id": existing.id,
            "cached": True,
        }

    # RAG 召回教材内容（必须限定课程，防止跨课程召回）
    node_name = _get_node_name(node.knowledge_node_id)
    chunks = search_knowledge(db, node_name, course_id=path.course_id, top_k=3)
    chunk_context = "\n\n".join(ch.get("content", "")[:1000] for ch in chunks)

    # 调用 ReinforcementAgent 生成个性化补强内容
    reinf_agent = ReinforcementAgent()
    reinf_input = AgentInput(
        task_data={
            "node_name": node_name,
            "weak_points": weak_points,
            "recommendation": recommendation or "请针对性进行巩固学习",
            "chunk_context": chunk_context,
        },
    )
    reinf_result = asyncio.run(reinf_agent.run(reinf_input))
    content = ""
    if reinf_result.status.value != "error" and reinf_result.data:
        content = reinf_result.data.get("content", "")

    if not content:
        return {"error": "内容生成失败", "status": "generation_error"}

    # 存储为 ResourceItem（归属当前用户，user_id=None 仅限内部调用）
    resource = ResourceItem(
        user_id=user_id,
        knowledge_node_id=node.knowledge_node_id,
        course_id=path.course_id,
        resource_type="doc",
        difficulty="medium",
        title=f"{node_name} 补强学习材料 (第{round_num}轮)",
        content=content,
        source_model="deepseek-chat",
        status="completed",
    )
    db.add(resource)
    db.flush()

    mapping = PathNodeResourceMap(
        path_node_id=node.id,
        resource_item_id=resource.id,
        resource_type="doc",
    )
    db.add(mapping)
    db.commit()

    return {
        "branch_id": branch_id,
        "node_name": node_name,
        "round": round_num,
        "content": content,
        "resource_id": resource.id,
        "cached": False,
    }


def assess_course(db: Session, user_id: int, course_id: int) -> dict:
    """课程级综合评估。"""
    from app.models.learning_path import LearningPath, LearningPathNode
    from app.models.student_profile import Course

    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    ).scalar_one_or_none()

    if not profile:
        return {"error": "未找到学生画像", "status": "no_profile"}

    # 获取最新完成/活跃路径
    path = db.execute(
        select(LearningPath).where(
            LearningPath.user_id == user_id,
            LearningPath.course_id == course_id,
        ).order_by(LearningPath.id.desc())
    ).scalar_one_or_none()

    # 获取所有节点的评价反馈
    node_results = []
    if path:
        events = db.execute(
            select(FeedbackEvent).where(
                FeedbackEvent.user_id == user_id,
                FeedbackEvent.course_id == course_id,
                FeedbackEvent.event_type == "node_passed",
            ).order_by(FeedbackEvent.created_at)
        ).scalars().all()

        for evt in events:
            node_name = ""
            if evt.node_id:
                node = db.get(LearningPathNode, evt.node_id)
                if node:
                    node_name = _get_node_name(node.knowledge_node_id)

            source = {}
            if evt.source_data_json:
                try:
                    source = json.loads(evt.source_data_json)
                except json.JSONDecodeError:
                    pass

            node_results.append({
                "node_name": node_name,
                "score": source.get("score", 0),
                "passed": True,
                "weak_points": source.get("weak_points", []),
            })

    profile_data = {
        "major": profile.major,
        "grade": profile.grade,
        "knowledge_base": profile.knowledge_base,
        "learning_goal": profile.learning_goal,
        "learning_pace": profile.learning_pace,
        "weak_points": profile.weak_points,
    }

    course = db.get(Course, course_id)
    course_name = course.name if course else f"课程 {course_id}"

    agent = CourseAssessmentAgent()
    agent_input = AgentInput(
        task_data={
            "profile": profile_data,
            "node_results": node_results,
            "course_name": course_name,
        },
    )
    result = asyncio.run(agent.run(agent_input))

    if result.status.value == "error":
        return {"error": result.error or "课程评估失败", "status": "agent_error"}

    data = result.data if result.data else {}
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    assessment = CourseLearningAssessment(
        user_id=user_id,
        course_id=course_id,
        path_id=path.id if path else None,
        overall_score=data.get("overall_score", 0),
        dimension_scores_json=json.dumps(data.get("dimension_scores", {}), ensure_ascii=False),
        strength_areas_text=json.dumps(data.get("strength_areas", []), ensure_ascii=False),
        weakness_areas_text=json.dumps(data.get("weakness_areas", []), ensure_ascii=False),
        recommendation_text=data.get("recommendation", ""),
        assessed_at=now,
    )
    db.add(assessment)
    db.commit()

    _save_feedback(
        db, user_id, course_id, "course_completed",
        node_id=None,
        source_data={"overall_score": data.get("overall_score")},
    )

    # 全量更新画像
    from app.services.feedback import apply_feedback_to_profile
    apply_feedback_to_profile(db, user_id, course_id)

    return {
        "id": assessment.id,
        "overall_score": data.get("overall_score", 0),
        "dimension_scores": data.get("dimension_scores", {}),
        "strength_areas": data.get("strength_areas", []),
        "weakness_areas": data.get("weakness_areas", []),
        "recommendation": data.get("recommendation", ""),
        "assessed_at": now.isoformat() if now else None,
    }


def get_course_assessment(db: Session, user_id: int, course_id: int) -> dict | None:
    """获取最新课程评估。"""
    assessment = db.execute(
        select(CourseLearningAssessment).where(
            CourseLearningAssessment.user_id == user_id,
            CourseLearningAssessment.course_id == course_id,
        ).order_by(CourseLearningAssessment.id.desc())
    ).scalar_one_or_none()

    if not assessment:
        return None

    return {
        "id": assessment.id,
        "overall_score": assessment.overall_score,
        "dimension_scores": json.loads(assessment.dimension_scores_json) if assessment.dimension_scores_json else {},
        "strength_areas": json.loads(assessment.strength_areas_text) if assessment.strength_areas_text else [],
        "weakness_areas": json.loads(assessment.weakness_areas_text) if assessment.weakness_areas_text else [],
        "recommendation": assessment.recommendation_text or "",
        "assessed_at": assessment.assessed_at.isoformat() if assessment.assessed_at else None,
    }


# ---- 内部函数 ----

def _build_profile_context(profile: StudentProfile | None) -> str:
    if not profile:
        return "暂无画像信息"
    parts = []
    if profile.major:
        parts.append(f"专业: {profile.major}")
    if profile.grade:
        parts.append(f"年级: {profile.grade}")
    if profile.knowledge_base:
        parts.append(f"知识基础: {profile.knowledge_base}")
    if profile.weak_points:
        parts.append(f"薄弱点: {profile.weak_points}")
    if profile.learning_goal:
        parts.append(f"学习目标: {profile.learning_goal}")
    return "\n".join(parts) if parts else "暂无画像信息"


def _get_node_name(knowledge_node_id: str) -> str:
    try:
        from app.core.graph import get_session as get_graph_session
        from app.core.graph import query_node_detail
        with get_graph_session() as session:
            detail = query_node_detail(session, knowledge_node_id)
            if detail:
                return detail.get("name", knowledge_node_id)
    except Exception:
        pass
    return knowledge_node_id


def _save_feedback(
    db: Session,
    user_id: int,
    course_id: int,
    event_type: str,
    node_id: int | None,
    source_data: dict | None = None,
    result_data: dict | None = None,
):
    event = FeedbackEvent(
        user_id=user_id,
        course_id=course_id,
        event_type=event_type,
        node_id=node_id,
        source_data_json=json.dumps(source_data, ensure_ascii=False) if source_data else None,
        result_data_json=json.dumps(result_data, ensure_ascii=False) if result_data else None,
    )
    db.add(event)
    db.commit()


def _record_mastery_after_eval(
    db: Session,
    user_id: int,
    course_id: int,
    knowledge_node_id: str,
    eval_data: dict,
):
    try:
        from app.services.mastery import update_mastery_from_eval

        update_mastery_from_eval(db, user_id, course_id, knowledge_node_id, eval_data)
        db.flush()
    except Exception as exc:
        db.rollback()
        logger.warning("Mastery update failed (non-critical): %s", exc)


def _incremental_add_weak_points(
    db: Session,
    user_id: int,
    eval_data: dict,
):
    """评估未通过时把薄弱点增量写入画像。"""
    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    ).scalar_one_or_none()

    if not profile:
        return

    weak_points = eval_data.get("weak_points", [])
    if not isinstance(weak_points, list):
        return

    existing = profile.weak_points or ""
    additions = [
        str(weak_point).strip()
        for weak_point in weak_points
        if str(weak_point).strip() and str(weak_point).strip() not in existing
    ]
    if not additions:
        return

    profile.weak_points = "\n".join(part for part in [existing, *additions] if part)
    db.commit()

def _incremental_update_profile(
    db: Session,
    user_id: int,
    node_name: str,
    eval_data: dict,
):
    """节点通过后增量更新画像的 knowledge_base。"""
    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    ).scalar_one_or_none()

    if not profile:
        return

    current_kb = profile.knowledge_base or ""
    if node_name not in current_kb:
        new_kb = f"{current_kb}\n- 已掌握：{node_name}" if current_kb else f"已掌握：{node_name}"
        profile.knowledge_base = new_kb

    # 移除该节点相关的薄弱点
    if profile.weak_points:
        weak_points = profile.weak_points
        eval_weak = eval_data.get("weak_points", [])
        if isinstance(eval_weak, list):
            for wp in eval_weak:
                if wp in weak_points:
                    weak_points = weak_points.replace(wp, "").replace("\n\n", "\n").strip()
            profile.weak_points = weak_points

    db.commit()


def _append_branch_round(branch: LearningPathBranch, eval_data: dict) -> LearningPathBranch:
    existing_reason = _safe_json_loads(branch.reason, {})
    rounds = existing_reason.get("rounds", []) if isinstance(existing_reason, dict) else []
    if not isinstance(rounds, list):
        rounds = []
    rounds.append({
        "round": len(rounds) + 1,
        "score": eval_data.get("score"),
        "weak_points": eval_data.get("weak_points", []),
        "recommendation": eval_data.get("recommendation", ""),
    })
    branch.reason = json.dumps({
        "weak_points": eval_data.get("weak_points", []),
        "recommendation": eval_data.get("recommendation", ""),
        "rounds": rounds,
    }, ensure_ascii=False)
    return branch


def _get_or_create_pending_branch(
    db: Session,
    node: LearningPathNode,
    eval_data: dict,
) -> LearningPathBranch:
    """复用一个节点已有的待评估分支，避免重复建副本。"""
    branch = db.execute(
        select(LearningPathBranch)
        .where(
            LearningPathBranch.node_id == node.id,
            LearningPathBranch.status == "pending",
        )
        .order_by(LearningPathBranch.id.desc())
        .limit(1)
    ).scalar_one_or_none()

    if branch:
        return _append_branch_round(branch, eval_data)

    branch = LearningPathBranch(
        node_id=node.id,
        reason=json.dumps({
            "weak_points": eval_data.get("weak_points", []),
            "recommendation": eval_data.get("recommendation", ""),
            "rounds": [{
                "round": 1,
                "score": eval_data.get("score"),
                "weak_points": eval_data.get("weak_points", []),
                "recommendation": eval_data.get("recommendation", ""),
            }],
        }, ensure_ascii=False),
        status="pending",
    )
    db.add(branch)
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError:
        branch = db.execute(
            select(LearningPathBranch)
            .where(LearningPathBranch.node_id == node.id)
            .limit(1)
        ).scalar_one_or_none()
        if branch is None:
            raise
        branch.status = "pending"
        return _append_branch_round(branch, eval_data)
    return branch


def _safe_json_loads(raw: str | None, fallback):
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return fallback


def _isoformat_or_none(value):
    return value.isoformat() if value else None


def get_assessment_history(db: Session, user_id: int, course_id: int) -> dict:
    """Return a unified assessment timeline for a course."""
    from app.models.student_profile import Course

    course = db.get(Course, course_id)
    course_name = course.name if course else f"Course {course_id}"
    items: list[dict] = []

    course_assessments = db.execute(
        select(CourseLearningAssessment).where(
            CourseLearningAssessment.user_id == user_id,
            CourseLearningAssessment.course_id == course_id,
        )
    ).scalars().all()

    for assessment in course_assessments:
        assessed_at = assessment.assessed_at or assessment.created_at
        weakness_areas = _safe_json_loads(assessment.weakness_areas_text, [])
        items.append({
            "id": f"course-{assessment.id}",
            "kind": "course",
            "event_type": "course_completed",
            "title": f"{course_name}综合评估",
            "score": assessment.overall_score or 0,
            "passed": True,
            "status_label": "综合评估",
            "attempt_label": "课程综合评估",
            "node_id": None,
            "course_id": course_id,
            "dimension_scores": _safe_json_loads(assessment.dimension_scores_json, {}),
            "strength_areas": _safe_json_loads(assessment.strength_areas_text, []),
            "weak_points": weakness_areas,
            "recommendation": assessment.recommendation_text or "",
            "assessed_at": _isoformat_or_none(assessed_at),
            "sort_time": assessed_at,
        })

    event_types = [
        "node_passed",
        "node_reinforced",
        "branch_passed",
        "branch_reinforced",
        "resource_viewed",
        "resource_completed",
        "resource_feedback",
    ]
    events = db.execute(
        select(FeedbackEvent).where(
            FeedbackEvent.user_id == user_id,
            FeedbackEvent.course_id == course_id,
            FeedbackEvent.event_type.in_(event_types),
        )
    ).scalars().all()

    for event in events:
        source = _safe_json_loads(event.source_data_json, {})
        is_resource = event.event_type.startswith("resource_")
        if is_resource:
            resource_title = source.get("resource_title") or "\u5b66\u4e60\u8d44\u6e90"
            status_label = {
                "resource_viewed": "\u8d44\u6e90\u5df2\u6d4f\u89c8",
                "resource_completed": "\u8d44\u6e90\u5df2\u5b8c\u6210",
                "resource_feedback": "\u8d44\u6e90\u5df2\u53cd\u9988",
            }.get(event.event_type, "\u8d44\u6e90\u884c\u4e3a")
            rating = source.get("rating")
            score = source.get("score")
            items.append({
                "id": f"event-{event.id}",
                "kind": "resource",
                "event_type": event.event_type,
                "title": resource_title,
                "score": score if isinstance(score, (int, float)) else None,
                "passed": event.event_type == "resource_completed",
                "status_label": status_label,
                "attempt_label": f"\u8d44\u6e90\u5b66\u4e60\uff1a{source.get('resource_type', '')}" if source.get("resource_type") else "\u8d44\u6e90\u5b66\u4e60",
                "node_id": event.node_id,
                "course_id": course_id,
                "dimension_scores": {},
                "strength_areas": [],
                "weak_points": [],
                "recommendation": source.get("note", "") or (f"\u5b66\u4e60\u53cd\u9988\u8bc4\u5206 {rating}/5" if rating else ""),
                "assessed_at": _isoformat_or_none(event.created_at),
                "sort_time": event.created_at,
            })
            continue

        node_name = source.get("node_name") or "\u8bc4\u4f30\u8282\u70b9"
        is_branch = event.event_type.startswith("branch")
        passed = event.event_type in ("node_passed", "branch_passed")
        round_num = source.get("round")
        if is_branch and round_num:
            attempt_label = f"\u7b2c {round_num} \u8f6e\u8865\u5f3a"
        elif is_branch:
            attempt_label = "\u8865\u5f3a\u8bc4\u4f30"
        else:
            attempt_label = "\u8282\u70b9\u8bc4\u4f30"

        items.append({
            "id": f"event-{event.id}",
            "kind": "branch" if is_branch else "node",
            "event_type": event.event_type,
            "title": node_name,
            "score": source.get("score", 0) or 0,
            "passed": passed,
            "status_label": "\u5df2\u901a\u8fc7" if passed else "\u9700\u8981\u8865\u5f3a",
            "attempt_label": attempt_label,
            "node_id": event.node_id,
            "course_id": course_id,
            "dimension_scores": source.get("dimension_scores", {}) or {},
            "strength_areas": [],
            "weak_points": source.get("weak_points", []) or [],
            "recommendation": source.get("recommendation", "") or "",
            "assessed_at": _isoformat_or_none(event.created_at),
            "sort_time": event.created_at,
        })

    items.sort(key=lambda item: item.get("sort_time") or datetime.min, reverse=True)
    for item in items:
        item.pop("sort_time", None)

    scores = [item["score"] for item in items if isinstance(item.get("score"), (int, float))]
    weak_counts: dict[str, int] = {}
    for item in items:
        for point in item.get("weak_points", []):
            if point:
                weak_counts[point] = weak_counts.get(point, 0) + 1
    weakest_points = [point for point, _ in sorted(weak_counts.items(), key=lambda pair: (-pair[1], pair[0]))[:5]]

    latest = items[0] if items else None
    summary = {
        "total_count": len(items),
        "average_score": round(sum(scores) / len(scores)) if scores else None,
        "passed_count": sum(1 for item in items if item.get("passed") is True),
        "reinforcement_count": sum(1 for item in items if item.get("passed") is False and item.get("kind") in {"node", "branch"}),
        "latest_score": latest.get("score") if latest else None,
        "latest_assessed_at": latest.get("assessed_at") if latest else None,
        "weakest_points": weakest_points,
    }

    return {"summary": summary, "items": items}
