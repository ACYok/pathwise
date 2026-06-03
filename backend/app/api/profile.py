"""学生画像 API 路由。"""

from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from sqlalchemy import select, desc, func

from app.core.database import get_db
from app.models.student_profile import StudentProfile, StudentProfileVersion
from app.models.learning_path import LearningPath, LearningPathNode
from app.models.assessment import CourseLearningAssessment
from app.schemas.auth import ApiResponse
from app.services import auth as auth_service

router = APIRouter(prefix="/api/profile", tags=["学生画像"])
security = HTTPBearer()


@router.get("/me", response_model=ApiResponse)
def get_my_profile(
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """查询当前用户的画像。"""
    user = auth_service.get_current_user(cred.credentials, db)

    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user.id)
    ).scalar_one_or_none()

    if not profile:
        return ApiResponse(data=None)

    return ApiResponse(data={
        "id": profile.id,
        "user_id": profile.user_id,
        "major": profile.major,
        "grade": profile.grade,
        "knowledge_base": profile.knowledge_base,
        "learning_goal": profile.learning_goal,
        "learning_pace": profile.learning_pace,
        "cognitive_style": profile.cognitive_style,
        "weak_points": profile.weak_points,
        "resource_preference": profile.resource_preference,
        "status": profile.status,
        "summary": getattr(profile, "summary", ""),
        "created_at": profile.created_at.isoformat() if profile.created_at else None,
        "updated_at": profile.updated_at.isoformat() if profile.updated_at else None,
    })


@router.get("/versions", response_model=ApiResponse)
def get_profile_versions(
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取画像版本历史。"""
    user = auth_service.get_current_user(cred.credentials, db)

    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user.id)
    ).scalar_one_or_none()

    if not profile:
        return ApiResponse(data=[])

    versions = db.execute(
        select(StudentProfileVersion)
        .where(StudentProfileVersion.profile_id == profile.id)
        .order_by(desc(StudentProfileVersion.version))
    ).scalars().all()

    return ApiResponse(data=[
        {
            "id": v.id,
            "version": v.version,
            "changes_json": v.changes_json,
            "source": v.source,
            "created_at": v.created_at.isoformat() if v.created_at else None,
        }
        for v in versions
    ])


@router.get("/radar", response_model=ApiResponse)
def get_profile_radar(
    course_id: int = 1,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取知识掌握雷达图数据（5 个分类维度，0 基线，随学习逐步上升）。"""
    user = auth_service.get_current_user(cred.credentials, db)
    import json

    # 分类中文名 + 固定顺序
    cat_labels = {
        "concept": "概念理解",
        "technique": "技术方法",
        "algorithm": "算法掌握",
        "theory": "理论基础",
        "tool": "工具应用",
    }
    cat_order = ["concept", "theory", "algorithm", "technique", "tool"]

    # 获取学习路径节点
    path = db.execute(
        select(LearningPath).where(
            LearningPath.user_id == user.id,
            LearningPath.course_id == course_id,
        ).order_by(desc(LearningPath.created_at)).limit(1)
    ).scalars().first()

    if not path:
        # 无学习路径时，返回 5 个维度全部为 0
        return ApiResponse(data={
            "dimensions": [cat_labels[c] for c in cat_order],
            "requirement": [80] * 5,
            "mastery": [0] * 5,
            "max": 100,
        })

    nodes = db.execute(
        select(LearningPathNode).where(
            LearningPathNode.path_id == path.id,
        ).order_by(LearningPathNode.order_index)
    ).scalars().all()

    # 从知识点表获取分类（MySQL，Neo4j 不可用时也能工作）
    from app.models.knowledge_point import CourseKnowledgePoint
    kps = db.execute(
        select(CourseKnowledgePoint).where(CourseKnowledgePoint.course_id == course_id)
    ).scalars().all()
    node_category = {}
    for kp in kps:
        if kp.name and kp.category:
            node_category[kp.name] = kp.category

    # Neo4j 补充（优先级更高）
    try:
        from app.core.graph import get_driver
        driver = get_driver()
        with driver.session() as neo_session:
            neo_result = neo_session.run(
                "MATCH (n:KnowledgeNode) WHERE n.course_id = $cid RETURN n.node_id, n.category",
                cid=course_id,
            )
            for record in neo_result:
                node_category[record["n.node_id"]] = record["n.category"] or "concept"
    except Exception:
        pass

    # 获取课程评估中按节点维度的分数（如果存在）
    assessment = db.execute(
        select(CourseLearningAssessment).where(
            CourseLearningAssessment.user_id == user.id,
            CourseLearningAssessment.course_id == course_id,
        ).order_by(desc(CourseLearningAssessment.assessed_at)).limit(1)
    ).scalars().first()

    dim_scores = {}
    if assessment and assessment.dimension_scores_json:
        try:
            dim_scores = json.loads(assessment.dimension_scores_json)
        except (json.JSONDecodeError, TypeError):
            pass

    # 按分类聚合：每个 passed/completed 节点贡献分数（通过率 × 基准分）
    cat_total = {c: 0 for c in cat_order}   # 分类总节点数
    cat_passed = {c: 0 for c in cat_order}  # 分类已通过节点数
    cat_score_sum = {c: 0 for c in cat_order}  # 分类评估分累计

    for node in nodes:
        cat = node_category.get(node.knowledge_node_id, "concept")
        if cat not in cat_total:
            cat = "concept"
        cat_total[cat] += 1

        # 优先用真实评估分
        score = dim_scores.get(node.knowledge_node_id, -1)
        if score >= 0:
            cat_score_sum[cat] += score
            cat_passed[cat] += 1
        elif node.status in ("passed", "completed"):
            cat_passed[cat] += 1

    # 计算每个分类的掌握度
    # 有课程评估分 → 用真实分；否则用通过率 × 85 作为估算
    dimensions = [cat_labels[c] for c in cat_order]
    requirement = [80] * 5
    mastery = []
    for c in cat_order:
        if cat_total[c] == 0:
            mastery.append(0)
        elif cat_score_sum[c] > 0:
            # 有真实评估分数
            mastery.append(round(cat_score_sum[c] / cat_total[c]))
        else:
            # 没有评估分数，用通过率估算：通过率 × 85
            rate = cat_passed[c] / cat_total[c]
            mastery.append(round(rate * 85))

    return ApiResponse(data={
        "dimensions": dimensions,
        "requirement": requirement,
        "mastery": mastery,
        "max": 100,
    })
