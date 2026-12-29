"""FastAPI Read/Write BFF and SEBI 15:45 IST Embargo Orchestrator (truepnl_api.main:app)."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import truepnl_contracts as c
from truepnl_quant import parse_ist_datetime
from truepnl_telegram import TamperVerificationError

from .audit_service import (
    build_channel_audit,
    build_channels_list,
    build_trade_proof_response,
)
from .bootstrap import BffRuntimeState
from .embargo_guard import EMBARGO_PROOF_DETAIL, EmbargoActiveError
from .routers_telegram import build_telegram_and_bot_router

_VALID_WINDOWS: frozenset[str] = frozenset(
    {"7d", "30d", "90d", "Q1", "Q2", "last_100_trades", "since_joined"}
)
_VALID_LAGS: frozenset[int] = frozenset({30, 60, 180})


def _resolve_cors_origins() -> list[str]:
    base = ["http://localhost:3000", "http://127.0.0.1:3000"]
    extra_raw = os.environ.get("TRUEPNL_CORS_ORIGINS", "")
    for item in extra_raw.split(","):
        cleaned = item.strip()
        if cleaned and cleaned not in base:
            base.append(cleaned)
    return base


def _parse_bool_param(raw: str | bool) -> bool:
    if isinstance(raw, bool):
        return raw
    low = raw.strip().lower()
    if low in ("true", "1"):
        return True
    if low in ("false", "0"):
        return False
    raise ValueError(f"Invalid boolean parameter: {raw}")


def create_app(
    *,
    env: str | None = None,
    sqlite_path: str | Path | None = None,
    seeds_dir: str | Path | None = None,
    local_ref_clock_ist: str | None = None,
    cloud_wall_clock_fn: Callable[[], str] | None = None,
    use_local_adapters_for_test: bool = False,
) -> FastAPI:
    def _ensure_runtime(target_app: FastAPI) -> BffRuntimeState:
        existing: BffRuntimeState | None = getattr(target_app.state, "runtime", None)
        if existing is not None:
            return existing
        rt = BffRuntimeState(
            env=env,
            sqlite_path=sqlite_path,
            seeds_dir=seeds_dir,
            local_ref_clock_ist=local_ref_clock_ist,
            cloud_wall_clock_fn=cloud_wall_clock_fn,
            use_local_adapters_for_test=use_local_adapters_for_test,
        )
        rt.bootstrap_seeds_and_verify()
        target_app.state.runtime = rt
        return rt

    def _get_verified_runtime(request: Request) -> BffRuntimeState:
        rt = _ensure_runtime(request.app)
        if rt.integrity_error is not None:
            raise HTTPException(
                status_code=500,
                detail={"code": "CHAIN_INTEGRITY_ERROR", "message": rt.integrity_error},
            )
        return rt

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        rt = _ensure_runtime(application)
        try:
            yield
        finally:
            rt.shutdown()
            application.state.runtime = None

    application = FastAPI(
        title="TrueP&L Read/Write BFF",
        version=str(c.SCHEMA_VERSION),
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=_resolve_cors_origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(RequestValidationError)
    async def _validation_exception_handler(
        _req: Request, exc: RequestValidationError
    ) -> JSONResponse:
        msg = "; ".join(err.get("msg", "Invalid input") for err in exc.errors())
        return JSONResponse(
            status_code=400,
            content={"detail": {"code": "INVALID_REQUEST", "message": msg}},
        )

    @application.get("/api/v1/health", response_model=c.HealthApiResponse)
    async def get_health(request: Request) -> c.HealthApiResponse:
        rt = _ensure_runtime(request.app)
        if rt.integrity_error is not None:
            raise HTTPException(
                status_code=500,
                detail={"code": "CHAIN_VERIFICATION_FAILED", "message": rt.integrity_error},
            )
        try:
            for cid in c.SEED_CHANNEL_IDS:
                rt.store.verify_channel_integrity(cid)
        except TamperVerificationError as exc:
            rt.integrity_error = str(exc)
            raise HTTPException(
                status_code=500,
                detail={"code": "CHAIN_VERIFICATION_FAILED", "message": str(exc)},
            ) from exc
        return c.HealthApiResponse(
            ok=True,
            env=rt.env,
            seeded_channels=rt.seeded_channels_count,
            schema_version=c.SCHEMA_VERSION,
        )

    @application.get("/api/v1/channels", response_model=c.ChannelsListApiResponse)
    async def list_channels(
        request: Request,
        eval_clock_ist: str | None = Query(default=None),
    ) -> c.ChannelsListApiResponse:
        rt = _get_verified_runtime(request)
        try:
            res = build_channels_list(rt, caller_eval_clock_ist=eval_clock_ist)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail={"code": "INVALID_CLOCK", "message": str(exc)},
            ) from exc
        c.assert_bns356_compliant(res.model_dump_json())
        return res

    @application.get("/api/v1/channels/{channel_id}/audit")
    async def get_channel_audit(
        request: Request,
        channel_id: str,
        window: str = Query(default="90d"),
        lag_sec: str = Query(default="60"),
        joined_at: str | None = Query(default=None),
        exclude_no_sl: str = Query(default="false"),
        eval_clock_ist: str | None = Query(default=None),
    ) -> Any:
        rt = _get_verified_runtime(request)
        if window not in _VALID_WINDOWS:
            raise HTTPException(
                status_code=400,
                detail={"code": "INVALID_WINDOW", "message": f"Unsupported window '{window}'."},
            )
        try:
            lag_int = int(lag_sec)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail={"code": "INVALID_LAG", "message": f"Invalid lag_sec '{lag_sec}'."},
            ) from exc
        if lag_int not in _VALID_LAGS:
            raise HTTPException(
                status_code=400,
                detail={"code": "INVALID_LAG", "message": f"lag_sec must be 30, 60, or 180; got {lag_int}."},
            )
        try:
            excl_bool = _parse_bool_param(exclude_no_sl)
            if joined_at is not None and joined_at.strip():
                parse_ist_datetime(joined_at)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail={"code": "INVALID_PARAMS", "message": str(exc)},
            ) from exc

        try:
            norm_cid = c.normalize_channel_id(channel_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "CHANNEL_NOT_FOUND", "message": str(exc)},
            ) from exc

        try:
            resp = build_channel_audit(
                rt,
                channel_id=norm_cid,
                window=window,  # type: ignore[arg-type]
                lag_sec=lag_int,  # type: ignore[arg-type]
                joined_at=joined_at,
                exclude_no_sl=excl_bool,
                caller_eval_clock_ist=eval_clock_ist,
            )
        except KeyError as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "CHANNEL_NOT_FOUND", "message": str(exc)},
            ) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail={"code": "INVALID_PARAMS", "message": str(exc)},
            ) from exc

        validated = c.validate_channel_audit_response(resp.model_dump())
        c.assert_bns356_compliant(validated.model_dump_json())
        return validated

    @application.get(
        "/api/v1/channels/{channel_id}/trades/{trade_id}/proof",
        response_model=c.TradeTamperAndCostProof,
    )
    async def get_trade_proof(
        request: Request,
        channel_id: str,
        trade_id: str,
        eval_clock_ist: str | None = Query(default=None),
    ) -> c.TradeTamperAndCostProof:
        rt = _get_verified_runtime(request)
        try:
            proof = build_trade_proof_response(
                rt,
                channel_id=channel_id,
                trade_id=trade_id,
                caller_eval_clock_ist=eval_clock_ist,
            )
        except EmbargoActiveError as exc:
            raise HTTPException(status_code=403, detail=EMBARGO_PROOF_DETAIL) from exc
        except KeyError as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "NOT_FOUND", "message": str(exc)},
            ) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail={"code": "INVALID_REQUEST", "message": str(exc)},
            ) from exc
        return c.TradeTamperAndCostProof.model_validate(proof.model_dump())

    @application.post(
        "/api/v1/channels/{channel_id}/trades/{trade_id}/dispute",
        response_model=c.DisputeNoteResponse,
    )
    async def post_trade_dispute(
        request: Request,
        channel_id: str,
        trade_id: str,
        body: c.DisputeNoteRequest,
    ) -> c.DisputeNoteResponse:
        rt = _get_verified_runtime(request)
        now_ist = rt.embargo_guard.resolve_eval_clock_ist()
        try:
            return rt.record_dispute(
                channel_id=channel_id,
                trade_id=trade_id,
                note=body.admin_or_user_note,
                created_at_ist=now_ist,
            )
        except KeyError as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "NOT_FOUND", "message": str(exc)},
            ) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail={"code": "INVALID_NOTE", "message": str(exc)},
            ) from exc

    application.include_router(build_telegram_and_bot_router(_get_verified_runtime))
    return application


app: FastAPI = create_app()
