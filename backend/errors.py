"""Unified API error contract (``docs/v2/contracts.md`` §8)."""
from __future__ import annotations

import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from engine.model import EngineError


class ApiError(Exception):
    def __init__(self, code: str, status: int, message: str, *, detail: str = "",
                 retryable: bool = False, stage: str = ""):
        super().__init__(message)
        self.code = code
        self.status = status
        self.message = message
        self.detail = detail
        self.retryable = retryable
        self.stage = stage

    def to_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "detail": self.detail,
                "retryable": self.retryable, "stage": self.stage}


def _payload(code: str, message: str, detail: str = "", *,
             retryable: bool = False, stage: str = "", request_id: str = "") -> dict:
    return {"code": code, "message": message, "detail": detail,
            "retryable": retryable, "stage": stage,
            "request_id": request_id or uuid.uuid4().hex[:12]}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError):
        return JSONResponse(status_code=exc.status,
                            content=_payload(exc.code, exc.message, exc.detail,
                                             retryable=exc.retryable,
                                             stage=exc.stage))

    @app.exception_handler(EngineError)
    async def _engine_error(request: Request, exc: EngineError):
        code = getattr(exc, "code", "ERR_INTERNAL")
        status = 422 if code in ("ERR_NO_VOICES",) else 400
        if code == "ERR_OMR":
            status = 422
        return JSONResponse(status_code=status,
                            content=_payload(code, str(exc).split("] ", 1)[-1],
                                             retryable=False, stage="engine"))

    @app.exception_handler(HTTPException)
    async def _http_error(request: Request, exc: HTTPException):
        if isinstance(exc.detail, dict):
            body = dict(exc.detail)
            body.setdefault("request_id", uuid.uuid4().hex[:12])
            return JSONResponse(status_code=exc.status_code, content=body)
        return JSONResponse(status_code=exc.status_code,
                            content=_payload("ERR_HTTP", str(exc.detail),
                                             request_id=""))

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        return JSONResponse(status_code=400,
                            content=_payload(
                                "ERR_VALIDATION",
                                f"请求参数错误：{first.get('loc', '')}",
                                detail=str(exc.errors()[:2])))
