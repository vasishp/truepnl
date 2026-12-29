"""FastAPI router for @TruePnLBot forward-check, webhook, scoped QR link, and DPDP unlink."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Query, Request

import truepnl_contracts as c
from truepnl_telegram import WebhookAuthError

from .bootstrap import BffRuntimeState
from .bot_service import evaluate_bot_forward_check

_SIMULATE_STEP_MAP: dict[str, str] = {
    "scan": "SCANNED_PICK_CHANNEL",
    "SCANNED_PICK_CHANNEL": "SCANNED_PICK_CHANNEL",
    "expire": "EXPIRED",
    "EXPIRED": "EXPIRED",
    "flood_wait": "FLOOD_WAIT_ERROR",
    "FLOOD_WAIT_ERROR": "FLOOD_WAIT_ERROR",
}


def build_telegram_and_bot_router(
    get_runtime_fn: Callable[[Request], BffRuntimeState],
) -> APIRouter:
    router = APIRouter()

    @router.post("/api/v1/bot/forward-check")
    async def post_bot_forward_check(
        request: Request,
        body: c.BotForwardCheckRequest,
    ) -> Any:
        rt = get_runtime_fn(request)
        try:
            verdict = evaluate_bot_forward_check(rt, body)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail={"code": "INVALID_BOT_REQUEST", "message": str(exc)},
            ) from exc
        validated = c.validate_bot_quick_check_response(verdict.model_dump())
        c.assert_bns356_compliant(validated.model_dump_json())
        return validated

    @router.post("/api/v1/webhooks/telegram-bot")
    async def post_telegram_bot_webhook(
        request: Request,
        update_payload: dict[str, Any],
        x_telegram_bot_api_secret_token: str | None = Header(default=None),
        eval_clock_ist: str | None = Query(default=None),
    ) -> dict[str, Any]:
        rt = get_runtime_fn(request)
        try:
            parsed_fwd = rt.bot_parser.parse_webhook_update(
                update_payload,
                secret_token_header=x_telegram_bot_api_secret_token,
            )
        except WebhookAuthError as exc:
            raise HTTPException(
                status_code=401,
                detail={"code": "UNAUTHORIZED_WEBHOOK", "message": str(exc)},
            ) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail={"code": "INVALID_TELEGRAM_UPDATE", "message": str(exc)},
            ) from exc

        fwd_req = parsed_fwd.to_forward_check_request(eval_clock_ist=eval_clock_ist)
        try:
            verdict = evaluate_bot_forward_check(rt, fwd_req)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail={"code": "INVALID_CLOCK", "message": str(exc)},
            ) from exc
        validated = c.validate_bot_quick_check_response(verdict.model_dump())
        c.assert_bns356_compliant(validated.model_dump_json())
        return {"ok": True, "verdict": validated.model_dump()}

    @router.post("/api/v1/telegram/qr-session", response_model=c.QrSessionStartResponse)
    async def post_start_qr_session(
        request: Request,
        body: dict[str, Any],
    ) -> c.QrSessionStartResponse:
        rt = get_runtime_fn(request)
        if body.get("dpdp_consent_accepted") is not True:
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "DPDP_CONSENT_REQUIRED",
                    "message": "dpdp_consent_accepted must be true.",
                },
            )
        started = rt.qr_coordinator.start_session(dpdp_consent_accepted=True)
        return c.QrSessionStartResponse.model_validate(started.model_dump())

    @router.get("/api/v1/telegram/qr-session/{qr_session_id}")
    async def get_qr_session_status(
        request: Request,
        qr_session_id: str,
        simulate_step: str | None = Query(default=None),
    ) -> Any:
        rt = get_runtime_fn(request)
        mapped_step: str | None = None
        if simulate_step is not None and simulate_step.strip():
            mapped_step = _SIMULATE_STEP_MAP.get(simulate_step.strip())
            if mapped_step is None:
                raise HTTPException(
                    status_code=400,
                    detail={
                        "code": "INVALID_SIMULATE_STEP",
                        "message": f"Unsupported simulate_step '{simulate_step}'.",
                    },
                )
        try:
            st = rt.qr_coordinator.get_session_status(
                qr_session_id,
                simulate_step=(mapped_step if rt.env == "local" else None),
            )
        except KeyError as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "QR_SESSION_NOT_FOUND", "message": str(exc)},
            ) from exc
        return c.validate_qr_session_status(st.model_dump())

    @router.post(
        "/api/v1/telegram/qr-session/{qr_session_id}/bind",
        response_model=c.QrBoundStatus,
    )
    async def post_bind_qr_channel(
        request: Request,
        qr_session_id: str,
        body: c.QrBindChannelRequest,
    ) -> c.QrBoundStatus:
        rt = get_runtime_fn(request)
        joined_ist = rt.embargo_guard.resolve_eval_clock_ist()
        sim_trades = (
            rt.build_simulated_3line_trades_for_snapshot(body.channel_id, joined_ist)
            if body.channel_id in rt.bundles_by_channel
            else []
        )
        try:
            bound = rt.qr_coordinator.bind_channel(
                qr_session_id,
                body.channel_id,
                joined_at_ist=joined_ist,
                active_trades_for_snapshot=sim_trades,
            )
        except KeyError as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "QR_SESSION_NOT_FOUND", "message": str(exc)},
            ) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail={"code": "INVALID_QR_STATE", "message": str(exc)},
            ) from exc
        return c.QrBoundStatus.model_validate(bound.model_dump())

    @router.post("/api/v1/telegram/unlink", response_model=c.UnlinkChannelResponse)
    async def post_unlink_telegram_channel(
        request: Request,
        body: c.UnlinkChannelRequest,
    ) -> c.UnlinkChannelResponse:
        rt = get_runtime_fn(request)
        res = rt.qr_coordinator.unlink_and_erase(channel_id=body.channel_id)
        return c.UnlinkChannelResponse.model_validate(res.model_dump())

    return router
