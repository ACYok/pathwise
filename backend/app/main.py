import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

# 閰嶇疆鏃ュ織绾у埆锛氬紑鍙戠幆澧冭緭鍑?INFO 鍙婁互涓?
logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)-7s %(name)s | %(message)s",
)

from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.api.classroom import router as classroom_router
from app.api.knowledge import router as knowledge_router
from app.api.knowledge_graph import router as knowledge_graph_router
from app.api.mastery import router as mastery_router
from app.api.path_planner import router as path_planner_router
from app.api.profile import router as profile_router
from app.api.resource import router as resource_router
from app.api.tutor import router as tutor_router
from app.api.assessment import router as assessment_router
from app.api.feedback import router as feedback_router
from app.api.code import router as code_router
from app.api.agents import router as agent_router
from app.api.conversation import router as conversation_router
from app.api.courses import router as courses_router
from app.api.statistics import router as statistics_router
from app.api.dashboard import router as dashboard_router
from app.core.config import settings
from app.core.database import Base, engine
from app.core.exceptions import app_exception_handler, http_exception_handler
from app.models.user import User, ensure_user_schema  # noqa: F401
from app.models.student_profile import (  # noqa: F401
    ensure_student_profile_schema,
    Course,
    StudentProfile,
    StudentProfileVersion,
)
from app.models.course_material import (  # noqa: F401
    CourseKnowledgeBase,
    CourseMaterial,
    CourseMaterialChunk,
)
from app.models.learning_path import (  # noqa: F401
    ensure_learning_path_schema,
    LearningPath,
    LearningPathNode,
    LearningPathBranch,
    StudentCourseProgress,
)
from app.models.resource import (  # noqa: F401
    ensure_resource_schema,
    ResourceTask,
    ResourceItem,
)
from app.models.assessment import (  # noqa: F401
    ConversationLog,
    CourseLearningAssessment,
    FeedbackEvent,
    PathNodeResourceMap,
    ResourceLearningEvent,
)
from app.models.conversation import ChatConversation, ChatMessage  # noqa: F401
from app.models.knowledge_point import CourseKnowledgePoint  # noqa: F401
from app.models.study_session import DailyLearningGoal, LearningGoal, StudySession  # noqa: F401
from app.models.mastery import StudentKnowledgeMastery, ensure_mastery_schema  # noqa: F401

MEDIA_ROOT = Path(__file__).resolve().parents[2] / "storage"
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
    # 棰勫姞杞?BGE-M3 鍚戦噺妯″瀷 + ChromaDB collection锛堥伩鍏嶉娆¤姹傝秴鏃讹級
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, _preload_models)
    yield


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
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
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
