"""学习统计聚合服务 — 为学习统计页面提供数据。"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import func, select, case
from sqlalchemy.orm import Session

from app.models.assessment import CourseLearningAssessment, FeedbackEvent
from app.models.knowledge_point import CourseKnowledgePoint
from app.models.learning_path import (LearningPath, LearningPathNode, StudentCourseProgress)
from app.models.mastery import StudentKnowledgeMastery
from app.models.study_session import DailyLearningGoal, StudySession

COMPLETED_STATUSES = {"passed", "completed", "branch_passed"}


def _date_key(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d")


def _safe_json(value: str | None, fallback):
    if not value:
        return fallback
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return fallback


def _node_name_map(db: Session, course_id: int) -> dict[str, str]:
    """knowledge_node_id (Neo4j ID) → 知识点名称。"""
    points = db.execute(
        select(CourseKnowledgePoint).where(CourseKnowledgePoint.course_id == course_id)
    ).scalars().all()
    names: dict[str, str] = {}
    for p in points:
        if p.neo4j_node_id:
            names[p.neo4j_node_id] = p.name
        names[str(p.id)] = p.name
    return names


def _get_path_and_nodes(db: Session, user_id: int, course_id: int):
    """获取最新学习路径及其节点列表。"""
    path = db.execute(
        select(LearningPath)
        .where(LearningPath.user_id == user_id, LearningPath.course_id == course_id)
        .order_by(LearningPath.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    nodes = []
    if path:
        nodes = list(
            db.execute(
                select(LearningPathNode)
                .where(LearningPathNode.path_id == path.id)
                .order_by(LearningPathNode.order_index)
            ).scalars().all()
        )
    return path, nodes


# ──────────────────────────────────────────────
# 1. 总览（增强版：含周环比）
# ──────────────────────────────────────────────

def get_overview(db: Session, user_id: int, course_id: int, now: datetime | None = None) -> dict:
    """增强版总览：基础统计 + 周环比 + 目标达成率 + 综合掌握度。"""
    now = now or datetime.now()
    today = now.date()

    # ── 基础统计 ──
    total_seconds = db.execute(
        select(func.coalesce(func.sum(StudySession.duration_seconds), 0))
        .where(StudySession.user_id == user_id, StudySession.course_id == course_id)
    ).scalar() or 0

    study_days = db.execute(
        select(func.count(func.distinct(func.date(StudySession.created_at))))
        .where(StudySession.user_id == user_id, StudySession.course_id == course_id)
    ).scalar() or 0

    # ── 本周 vs 上周（周环比）──
    # 本周：本周一到今天
    monday = today - timedelta(days=today.weekday())
    last_monday = monday - timedelta(days=7)
    last_sunday = monday - timedelta(days=1)

    def _range_seconds(start, end):
        return db.execute(
            select(func.coalesce(func.sum(StudySession.duration_seconds), 0))
            .where(
                StudySession.user_id == user_id,
                StudySession.course_id == course_id,
                func.date(StudySession.created_at) >= start,
                func.date(StudySession.created_at) <= end,
            )
        ).scalar() or 0

    def _range_days(start, end):
        return db.execute(
            select(func.count(func.distinct(func.date(StudySession.created_at))))
            .where(
                StudySession.user_id == user_id,
                StudySession.course_id == course_id,
                func.date(StudySession.created_at) >= start,
                func.date(StudySession.created_at) <= end,
            )
        ).scalar() or 0

    this_week_seconds = _range_seconds(monday, today)
    last_week_seconds = _range_seconds(last_monday, last_sunday)
    this_week_days = _range_days(monday, today)
    last_week_days = _range_days(last_monday, last_sunday)

    # 周环比计算
    def _wow_pct(current, previous):
        if previous == 0:
            return 100.0 if current > 0 else 0.0
        return round((current - previous) / previous * 100, 1)

    def _wow_diff(current, previous):
        return current - previous

    wow_hours_pct = _wow_pct(this_week_seconds, last_week_seconds)
    wow_days = _wow_diff(this_week_days, last_week_days)

    # ── 综合掌握度 ──
    mastery_rows = list(
        db.execute(
            select(StudentKnowledgeMastery).where(
                StudentKnowledgeMastery.user_id == user_id,
                StudentKnowledgeMastery.course_id == course_id,
            )
        ).scalars().all()
    )
    mastery_score = 0
    if mastery_rows:
        mastery_score = round(
            sum(float(r.mastery_score or 0) for r in mastery_rows) * 100 / len(mastery_rows)
        )

    # 上周掌握度（通过 updated_at 推断，简化处理：取当前分数作为基准）
    # 由于没有历史快照，用 mastery 变化量近似
    assessment = db.execute(
        select(CourseLearningAssessment)
        .where(
            CourseLearningAssessment.user_id == user_id,
            CourseLearningAssessment.course_id == course_id,
        )
        .order_by(CourseLearningAssessment.id.desc())
        .limit(1)
    ).scalar_one_or_none()

    overall_score = (
        assessment.overall_score
        if assessment and assessment.overall_score is not None
        else mastery_score
    )

    # ── 目标达成率 ──
    goal = db.execute(
        select(DailyLearningGoal).where(
            DailyLearningGoal.user_id == user_id,
            DailyLearningGoal.course_id == course_id,
        )
    ).scalar_one_or_none()
    target_nodes = goal.target_nodes if goal else 3

    # 过去 7 天每天完成的节点数
    week_start = now - timedelta(days=6)
    path, path_nodes = _get_path_and_nodes(db, user_id, course_id)
    completed_by_date: dict[str, int] = defaultdict(int)
    for node in path_nodes:
        if node.completed_at:
            completed_by_date[_date_key(node.completed_at)] += 1

    met_days = 0
    total_days_in_week = 0
    for offset in range(7):
        d = week_start + timedelta(days=offset)
        dk = _date_key(d)
        if dk in completed_by_date or dk in {
            _date_key(s.created_at) for s in db.execute(
                select(StudySession)
                .where(
                    StudySession.user_id == user_id,
                    StudySession.course_id == course_id,
                    func.date(StudySession.created_at) == d,
                )
            ).scalars().all()
        }:
            total_days_in_week += 1
            if completed_by_date.get(dk, 0) >= target_nodes:
                met_days += 1

    goal_rate = round(met_days / 7 * 100) if total_days_in_week > 0 else 0
    # 如果有更多达标天，保底用 min
    goal_rate = min(goal_rate, 100)

    # wow_mastery: 简化为 0（无历史快照），如果有 assessment 可对比
    wow_mastery = 0

    return {
        "total_seconds": int(total_seconds),
        "total_hours": round(total_seconds / 3600, 1),
        "study_days": int(study_days),
        "overall_score": int(overall_score) if overall_score else 0,
        "goal_rate": goal_rate,
        "wow_hours_pct": wow_hours_pct,
        "wow_days": wow_days,
        "wow_mastery": wow_mastery,
        "wow_goal_rate": 0,  # 简化：无上周目标达成率历史
    }


# ──────────────────────────────────────────────
# 2. 学习趋势（30 天）
# ──────────────────────────────────────────────

def get_trend(db: Session, user_id: int, course_id: int, days: int = 30,
              now: datetime | None = None) -> list[dict]:
    """30 天趋势：每天的学习时长、完成节点数、评估得分。"""
    now = now or datetime.now()
    start = now - timedelta(days=days - 1)

    # 学习会话聚合
    sessions = list(
        db.execute(
            select(StudySession)
            .where(
                StudySession.user_id == user_id,
                StudySession.course_id == course_id,
                StudySession.created_at >= start,
            )
        ).scalars().all()
    )
    daily_seconds: dict[str, int] = defaultdict(int)
    for s in sessions:
        daily_seconds[_date_key(s.created_at)] += max(0, s.duration_seconds or 0)

    # 完成节点聚合
    _, path_nodes = _get_path_and_nodes(db, user_id, course_id)
    completed_by_date: dict[str, int] = defaultdict(int)
    for node in path_nodes:
        if node.completed_at and node.completed_at >= start:
            completed_by_date[_date_key(node.completed_at)] += 1

    # ── 评估得分（从 FeedbackEvent 所有含 score 的记录中获取每日平均分）──
    node_events = list(
        db.execute(
            select(FeedbackEvent)
            .where(
                FeedbackEvent.user_id == user_id,
                FeedbackEvent.course_id == course_id,
                FeedbackEvent.created_at >= start,
            )
        ).scalars().all()
    )

    # 按日期聚合：收集每天的评分，取平均值
    daily_scores: dict[str, list[float]] = defaultdict(list)
    for event in node_events:
        src = _safe_json(event.source_data_json, {})
        score = src.get("score")
        if isinstance(score, (int, float)) and 0 <= score <= 100:
            daily_scores[_date_key(event.created_at)].append(score)

    # 每天取平均值作为该日得分，当天无评估则默认0
    score_by_date: dict[str, int] = {}
    for dk, scores in daily_scores.items():
        avg = sum(scores) / len(scores)
        score_by_date[dk] = round(avg)

    result = []
    for offset in range(days):
        d = start + timedelta(days=offset)
        dk = _date_key(d)
        result.append({
            "date": dk,
            "hours": round(daily_seconds.get(dk, 0) / 3600, 1),
            "completed_nodes": completed_by_date.get(dk, 0),
            "score": score_by_date.get(dk, 0),
        })
    return result


# ──────────────────────────────────────────────
# 3. 学习日历（增强版：含完成节点数）
# ──────────────────────────────────────────────

def get_calendar(db: Session, user_id: int, course_id: int,
                 months: int = 3, now: datetime | None = None) -> list[dict]:
    """增强版日历：每天的学习时长 + 完成节点数。"""
    now = now or datetime.now()
    since = now - timedelta(days=months * 30)

    sessions = list(
        db.execute(
            select(StudySession)
            .where(
                StudySession.user_id == user_id,
                StudySession.course_id == course_id,
                StudySession.created_at >= since,
            )
        ).scalars().all()
    )
    daily_seconds: dict[str, int] = defaultdict(int)
    for s in sessions:
        daily_seconds[_date_key(s.created_at)] += max(0, s.duration_seconds or 0)

    # 完成节点
    _, path_nodes = _get_path_and_nodes(db, user_id, course_id)
    completed_by_date: dict[str, int] = defaultdict(int)
    for node in path_nodes:
        if node.completed_at and node.completed_at >= since:
            completed_by_date[_date_key(node.completed_at)] += 1

    all_dates = set(daily_seconds.keys()) | set(completed_by_date.keys())
    return [
        {
            "date": dk,
            "seconds": daily_seconds.get(dk, 0),
            "completed_nodes": completed_by_date.get(dk, 0),
        }
        for dk in sorted(all_dates)
        if dk >= _date_key(since)
    ]


# ──────────────────────────────────────────────
# 4. 知识点效率排行
# ──────────────────────────────────────────────

def get_efficiency_ranking(db: Session, user_id: int, course_id: int,
                           limit: int = 10) -> list[dict]:
    """知识点效率排行：按知识点聚合学习时长 + 评估分 + 状态。"""
    name_map = _node_name_map(db, course_id)

    # 获取 mastery 数据
    mastery_rows = list(
        db.execute(
            select(StudentKnowledgeMastery).where(
                StudentKnowledgeMastery.user_id == user_id,
                StudentKnowledgeMastery.course_id == course_id,
            )
        ).scalars().all()
    )

    # 通过 path node 映射会话时长
    _, path_nodes = _get_path_and_nodes(db, user_id, course_id)
    # path_node_id (db id) → knowledge_node_id
    lpn_id_to_kn = {node.id: node.knowledge_node_id for node in path_nodes}

    sessions = list(
        db.execute(
            select(StudySession)
            .where(
                StudySession.user_id == user_id,
                StudySession.course_id == course_id,
                StudySession.node_id.is_not(None),
            )
        ).scalars().all()
    )

    # 按 knowledge_node_id 聚合学习时长
    node_seconds: dict[str, int] = defaultdict(int)
    for s in sessions:
        kn = lpn_id_to_kn.get(s.node_id)
        if kn:
            node_seconds[kn] += max(0, s.duration_seconds or 0)

    # 合并 mastery + 时长
    items = []
    for m in mastery_rows:
        kn = m.knowledge_node_id
        name = name_map.get(kn, kn)
        hours = round(node_seconds.get(kn, 0) / 3600, 1)
        score = int(round(float(m.mastery_score or 0) * 100))

        # 状态映射
        status = m.status or "not_started"
        if status == "mastered":
            label = "已掌握"
        elif status == "weak":
            label = "需复习"
        elif status in ("learning", "not_started"):
            label = "学习中"
        else:
            label = "学习中"

        items.append({
            "node_name": name,
            "hours": hours,
            "score": score,
            "status": status,
            "status_label": label,
        })

    # 也加入有学习时长但无 mastery 的节点
    seen_kn = {m.knowledge_node_id for m in mastery_rows}
    for kn, secs in node_seconds.items():
        if kn not in seen_kn:
            items.append({
                "node_name": name_map.get(kn, kn),
                "hours": round(secs / 3600, 1),
                "score": 0,
                "status": "not_started",
                "status_label": "学习中",
            })

    # 按评估分降序，分数相同按时长降序
    items.sort(key=lambda x: (-x["score"], -x["hours"]))
    return items[:limit]


# ──────────────────────────────────────────────
# 5. 目标复盘
# ──────────────────────────────────────────────

def get_goal_review(db: Session, user_id: int, course_id: int,
                    now: datetime | None = None) -> dict:
    """目标复盘：按星期聚合达标/未达标天数，汇总统计。"""
    now = now or datetime.now()

    goal = db.execute(
        select(DailyLearningGoal).where(
            DailyLearningGoal.user_id == user_id,
            DailyLearningGoal.course_id == course_id,
        )
    ).scalar_one_or_none()
    target_nodes = goal.target_nodes if goal else 3

    # 取最近 4 周的数据来计算周目标
    lookback = now - timedelta(days=27)  # ~4 weeks

    _, path_nodes = _get_path_and_nodes(db, user_id, course_id)
    completed_by_date: dict[str, int] = defaultdict(int)
    for node in path_nodes:
        if node.completed_at and node.completed_at >= lookback:
            completed_by_date[_date_key(node.completed_at)] += 1

    # 获取有学习活动的日期
    sessions = list(
        db.execute(
            select(StudySession)
            .where(
                StudySession.user_id == user_id,
                StudySession.course_id == course_id,
                StudySession.created_at >= lookback,
            )
        ).scalars().all()
    )
    active_dates: set[str] = set()
    for s in sessions:
        active_dates.add(_date_key(s.created_at))

    # 按星期聚合（0=周一 .. 6=周日）
    weekday_labels = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    weekday_met = [0] * 7
    weekday_unmet = [0] * 7

    for offset in range(28):
        d = (now - timedelta(days=27)) + timedelta(days=offset)
        dk = _date_key(d)
        if dk not in active_dates and dk not in completed_by_date:
            continue
        dow = (d.weekday())  # 0=Monday
        if completed_by_date.get(dk, 0) >= target_nodes:
            weekday_met[dow] += 1
        else:
            weekday_unmet[dow] += 1

    # 本周达标天数
    this_week_start = now - timedelta(days=now.weekday())
    this_week_met = 0
    this_week_total = 0
    for offset in range((now.date() - this_week_start.date()).days + 1):
        d = this_week_start + timedelta(days=offset)
        dk = _date_key(d)
        if dk in active_dates or dk in completed_by_date:
            this_week_total += 1
            if completed_by_date.get(dk, 0) >= target_nodes:
                this_week_met += 1

    # 平均单次学习时长
    all_sessions = list(
        db.execute(
            select(StudySession)
            .where(
                StudySession.user_id == user_id,
                StudySession.course_id == course_id,
                StudySession.duration_seconds > 0,
            )
        ).scalars().all()
    )
    avg_minutes = 0
    if all_sessions:
        total_dur = sum(s.duration_seconds or 0 for s in all_sessions)
        avg_minutes = round(total_dur / len(all_sessions) / 60)

    return {
        "target_nodes": target_nodes,
        "weekly": [
            {
                "day": weekday_labels[i],
                "met": weekday_met[i],
                "unmet": weekday_unmet[i],
            }
            for i in range(7)
        ],
        "this_week_met": this_week_met,
        "this_week_total": this_week_total,
        "avg_session_minutes": avg_minutes,
    }


# ──────────────────────────────────────────────
# 6. 学习诊断
# ──────────────────────────────────────────────

def get_diagnosis(db: Session, user_id: int, course_id: int) -> dict:
    """学习诊断：高效时段、薄弱维度、建议动作。"""

    # ── 高效学习时段 ──
    sessions = list(
        db.execute(
            select(StudySession)
            .where(
                StudySession.user_id == user_id,
                StudySession.course_id == course_id,
                StudySession.duration_seconds > 0,
            )
        ).scalars().all()
    )

    hour_seconds: dict[int, int] = defaultdict(int)
    for s in sessions:
        h = s.created_at.hour
        hour_seconds[h] += max(0, s.duration_seconds or 0)

    total_learn_seconds = sum(hour_seconds.values()) or 1
    peak_start = 0
    peak_end = 0
    peak_total = 0

    # 滑动 2 小时窗口找最高活跃段
    for h in range(24):
        window_total = hour_seconds.get(h, 0) + hour_seconds.get((h + 1) % 24, 0)
        if window_total > peak_total:
            peak_total = window_total
            peak_start = h
            peak_end = (h + 1) % 24 if (h + 1) % 24 != 0 else 24

    peak_ratio = round(peak_total / total_learn_seconds * 100) if total_learn_seconds > 0 else 0
    peak_hours_label = f"{peak_start:02d}:00–{peak_end:02d}:00" if peak_end <= 24 else f"{peak_start:02d}:00–00:00"

    # ── 薄弱维度 ──
    mastery_rows = list(
        db.execute(
            select(StudentKnowledgeMastery).where(
                StudentKnowledgeMastery.user_id == user_id,
                StudentKnowledgeMastery.course_id == course_id,
            )
        ).scalars().all()
    )

    dim_labels = {
        "concept": "概念理解",
        "detail": "细节掌握",
        "application": "应用能力",
    }
    dim_totals = {"concept": [], "detail": [], "application": []}
    for m in mastery_rows:
        if m.concept_score is not None:
            dim_totals["concept"].append(m.concept_score)
        if m.detail_score is not None:
            dim_totals["detail"].append(m.detail_score)
        if m.application_score is not None:
            dim_totals["application"].append(m.application_score)

    dim_avgs = {}
    for key, vals in dim_totals.items():
        dim_avgs[key] = round(sum(vals) / len(vals) * 100) if vals else None

    # 找最薄弱维度
    weak_dim = None
    weak_score = 100
    for key, avg in dim_avgs.items():
        if avg is not None and avg < weak_score:
            weak_score = avg
            weak_dim = key

    weak_dimension = dim_labels.get(weak_dim, "概念边界") if weak_dim else "概念边界"
    weak_score_val = weak_score if weak_dim else 52  # fallback

    # ── 建议动作 ──
    weak_nodes = [m for m in mastery_rows if m.status == "weak"]
    review_count = min(len(weak_nodes), 10)
    if review_count == 0:
        # 找分数最低的节点
        sorted_mastery = sorted(mastery_rows, key=lambda m: m.mastery_score or 0)
        review_count = min(len(sorted_mastery), 5)

    # 预计提升空间
    if mastery_rows:
        current_avg = sum(float(m.mastery_score or 0) for m in mastery_rows) / len(mastery_rows)
        potential = min(100, round((1 - current_avg) * 100 * 0.3))  # 预估 30% 可提升
    else:
        potential = 30

    suggestions = []
    if review_count > 0:
        suggestions.append({
            "action": f"复习 {review_count} 个薄弱知识点",
            "type": "review",
            "priority": "high",
        })
    if peak_ratio < 40:
        suggestions.append({
            "action": "尝试在高效时段集中安排学习",
            "type": "schedule",
            "priority": "medium",
        })
    if weak_score_val < 60:
        suggestions.append({
            "action": f"加强「{weak_dimension}」维度训练",
            "type": "practice",
            "priority": "high",
        })

    return {
        "peak_hours": peak_hours_label,
        "peak_ratio": peak_ratio,
        "weak_dimension": weak_dimension,
        "weak_score": weak_score_val,
        "dimension_scores": {
            dim_labels[k]: v for k, v in dim_avgs.items() if v is not None
        },
        "suggestions": suggestions,
        "improvement_potential": potential,
    }
