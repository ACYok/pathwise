"""代码执行 API — 在线编写和运行 Python 代码。"""

import logging
import re
import subprocess

from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services import auth as auth_service

router = APIRouter(prefix="/api/code", tags=["代码执行"])
security = HTTPBearer()
logger = logging.getLogger(__name__)

FORBIDDEN_PATTERNS = [
    (r"\bos\.system\b", "os.system"),
    (r"\bos\.popen\b", "os.popen"),
    (r"\bos\.remove\b", "os.remove"),
    (r"\bos\.rmdir\b", "os.rmdir"),
    (r"\bos\.unlink\b", "os.unlink"),
    (r"\bopen\s*\(", "open()"),
    (r"\beval\s*\(", "eval()"),
    (r"\bexec\s*\(", "exec()"),
    (r"\bcompile\s*\(", "compile()"),
    (r"\b__import__\s*\(", "__import__()"),
    (r"\bsubprocess\b", "subprocess"),
    (r"\bshutil\.rmtree\b", "shutil.rmtree"),
    (r"\bshutil\.move\b", "shutil.move"),
    (r"\bshutil\.copy\b", "shutil.copy"),
    (r"\bsocket\b", "socket"),
    (r"\bhttp\b", "http"),
    (r"\burllib\b", "urllib"),
    (r"\brequests\b", "requests"),
    (r"\bftplib\b", "ftplib"),
    (r"\bsmtplib\b", "smtplib"),
]

MAX_OUTPUT_CHARS = 5000
TIMEOUT_SECONDS = 10


class RunCodeRequest(BaseModel):
    code: str = Field(default="", description="Python 代码")


class RunCodeResponse(BaseModel):
    stdout: str = ""
    stderr: str = ""
    exit_code: int = 0
    timed_out: bool = False
    blocked: bool = False
    blocked_reason: str = ""


def _scan_code(code: str) -> tuple[bool, str]:
    """扫描代码中的危险模式。"""
    for pattern, name in FORBIDDEN_PATTERNS:
        if re.search(pattern, code):
            return False, f"代码包含禁止的操作: {name}"
    return True, ""


def _run_python(code: str) -> dict:
    """在子进程中执行 Python 代码。"""
    try:
        result = subprocess.run(
            ["python", "-c", code],
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
        )
        stdout = result.stdout[:MAX_OUTPUT_CHARS] if result.stdout else ""
        stderr = result.stderr[:MAX_OUTPUT_CHARS] if result.stderr else ""
        return {
            "stdout": stdout,
            "stderr": stderr,
            "exit_code": result.returncode,
            "timed_out": False,
        }
    except subprocess.TimeoutExpired:
        return {
            "stdout": "",
            "stderr": f"代码执行超时（{TIMEOUT_SECONDS}秒）",
            "exit_code": -1,
            "timed_out": True,
        }


@router.post("/run")
def run_code(
    req: RunCodeRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """执行 Python 代码并返回输出。"""
    auth_service.get_current_user(cred.credentials, db)

    code = req.code.strip()
    if not code:
        return {"code": -1, "message": "代码为空", "data": {"blocked": True, "blocked_reason": "代码为空"}}

    safe, reason = _scan_code(code)
    if not safe:
        return {"code": 0, "message": "ok", "data": {"stdout": "", "stderr": "", "exit_code": -1, "timed_out": False, "blocked": True, "blocked_reason": reason}}

    result = _run_python(code)
    return {"code": 0, "message": "ok", "data": {**result, "blocked": False, "blocked_reason": ""}}
