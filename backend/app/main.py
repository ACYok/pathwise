import asyncio
import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.agents import router as agent_router
from app.api.assessment import router as assessment_router
from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.api.classroom import router as classroom_router
from app.api.code import router as code_router
from app.api.conversation import router as conversation_router
from app.api.courses import router as courses_router
from app.api.dashboard import router as dashboard_router
from app.api.feedback import router as feedback_router
from app.api.knowledge import router as knowledge_router
from app.api.knowledge_graph import router as knowledge_graph_router
from app.api.mastery import router as mastery_router
from app.api.onboarding import router as onboarding_router
from app.api.path_planner import router as path_planner_router
from app.api.profile import router as profile_router
from app.api.resource import router as resource_router
from app.api.statistics import router as statistics_router
from app.api.tutor import router as tutor_router
from app.core.config import settings
from app.core.database import Base, SessionLocal, engine
from app.core.exceptions import http_exception_handler
from app.models.assessment import (  # noqa: F401
    ConversationLog,
    CourseLearningAssessment,
    FeedbackEvent,
    PathNodeResourceMap,
    ResourceLearningEvent,
)
from app.models.conversation import ChatConversation, ChatMessage  # noqa: F401
from app.models.course_enrollment import StudentCourseEnrollment, ensure_course_enrollment_schema  # noqa: F401
from app.models.course_material import (  # noqa: F401
    CourseKnowledgeBase,
    CourseMaterial,
    CourseMaterialChunk,
)
from app.models.knowledge_point import CourseKnowledgePoint  # noqa: F401
from app.models.learning_path import (  # noqa: F401
    LearningPath,
    LearningPathBranch,
    LearningPathNode,
    StudentCourseProgress,
    ensure_learning_path_schema,
)
from app.models.mastery import StudentKnowledgeMastery, ensure_mastery_schema  # noqa: F401
from app.models.resource import (  # noqa: F401
    ResourceItem,
    ResourceTask,
    ensure_resource_schema,
)
from app.models.student_profile import (  # noqa: F401
    Course,
    StudentProfile,
    StudentProfileVersion,
    ensure_course_schema,
    ensure_student_profile_schema,
)
from app.models.study_session import DailyLearningGoal, LearningGoal, StudySession  # noqa: F401
from app.models.user import User, ensure_user_schema  # noqa: F401
from app.services.course_bootstrap import bootstrap_multi_course
from app.services.demo_course_seed import demo_course_seed_enabled, seed_demo_course

# 閰嶇疆鏃ュ織绾у埆锛氬紑鍙戠幆澧冭緭鍑?INFO 鍙婁互涓?
logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)-7s %(name)s | %(message)s",
)

MEDIA_ROOT = Path(__file__).resolve().parents[1] / "storage"
MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
(MEDIA_ROOT / "videos").mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 鍒涘缓鎵€鏈夎〃
    Base.metadata.create_all(bind=engine)
    ensure_user_schema(engine)
    ensure_mastery_schema(engine)
    ensure_student_profile_schema(engine)
    ensure_resource_schema(engine)
    ensure_learning_path_schema(engine)
    ensure_course_schema(engine)
    ensure_course_enrollment_schema(engine)
    # 多课程启动回填：标记管理员、回填课程归属与选课记录（幂等）
    with SessionLocal() as db:
        bootstrap_multi_course(db)
    # 示例社区课程：配置了 demo 密码则后台自动生成（幂等，失败不阻塞启动）
    if demo_course_seed_enabled():
        threading.Thread(target=_seed_demo_course_background, daemon=True).start()
    # 棰勫姞杞?BGE-M3 鍚戦噺妯″瀷 + Milvus collection锛堥伩鍏嶉娆¤姹傝秴鏃讹級
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, _preload_models)
    yield


def _seed_demo_course_background() -> None:
    """后台自动生成示例社区课程：失败仅记日志，不阻塞启动、不重试。"""
    try:
        with SessionLocal() as db:
            result = seed_demo_course(db)
        logging.getLogger("app.main").info("示例课程自动生成结果: %s", result.get("status"))
    except Exception:
        logging.getLogger("app.main").exception(
            "示例课程自动生成失败（依赖未就绪时可稍后执行 scripts/seed_demo_course.py）"
        )


def _preload_models():
    from app.core.milvus import get_or_create_collection

    try:
        get_or_create_collection()
        print("[preload] Milvus collection ready")
    except Exception as e:
        print(f"[preload] Milvus not available: {e}")


app = FastAPI(
    title="澶氭櫤鑳戒綋鍗忓悓瀛︿範绯荤粺",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Exception handlers
app.add_exception_handler(HTTPException, http_exception_handler)

app.mount("/media", StaticFiles(directory=str(MEDIA_ROOT)), name="media")

# Routers
app.include_router(auth_router)
app.include_router(chat_router)
app.include_router(classroom_router)
app.include_router(knowledge_router)
app.include_router(knowledge_graph_router)
app.include_router(mastery_router)
app.include_router(onboarding_router)
app.include_router(path_planner_router)
app.include_router(profile_router)
app.include_router(resource_router)
app.include_router(tutor_router)
app.include_router(assessment_router)
app.include_router(feedback_router)
app.include_router(code_router)
app.include_router(agent_router)
app.include_router(conversation_router)
app.include_router(courses_router)
app.include_router(statistics_router)
app.include_router(dashboard_router)


@app.get("/api/health")
def health_check():
    return {"code": 0, "message": "ok", "data": {"status": "running"}}
