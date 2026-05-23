from fastapi import Request
from fastapi.responses import JSONResponse


class AppException(Exception):
    def __init__(self, status_code: int, detail: str, code: int = -1):
        self.status_code = status_code
        self.detail = detail
        self.code = code


async def app_exception_handler(request: Request, exc: AppException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.code, "message": exc.detail, "data": None},
    )


async def http_exception_handler(request: Request, exc: Exception):
    from fastapi import HTTPException

    if isinstance(exc, HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": -1, "message": exc.detail, "data": None},
        )
    return JSONResponse(
        status_code=500,
        content={"code": -1, "message": "服务器内部错误", "data": None},
    )
