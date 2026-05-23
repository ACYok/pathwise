from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.core.config import settings
from app.core.database import Base, engine
from app.core.exceptions import app_exception_handler, http_exception_handler
from app.models.user import User  # noqa: F401
from app.models.student_profile import (  # noqa: F401
    Course,
    StudentProfile,
    StudentProfileVersion,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动时创建所有表
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="多智能体协同学习系统",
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

# Routers
app.include_router(auth_router)
app.include_router(chat_router)


@app.get("/api/health")
def health_check():
    return {"code": 0, "message": "ok", "data": {"status": "running"}}
