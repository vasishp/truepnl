"""TrueP&L FastAPI Read/Write BFF & SEBI 15:45 IST Embargo Orchestrator."""

from __future__ import annotations

from .bootstrap import BffRuntimeState
from .embargo_guard import (
    EMBARGO_PROOF_DETAIL,
    NOFORWARDS_MASK_TEXT,
    EmbargoActiveError,
    EmbargoGuard,
    EmbargoLeakageError,
    assert_no_embargo_leakage,
)
from .main import app, create_app

__all__ = [
    "BffRuntimeState",
    "EMBARGO_PROOF_DETAIL",
    "EmbargoActiveError",
    "EmbargoGuard",
    "EmbargoLeakageError",
    "NOFORWARDS_MASK_TEXT",
    "app",
    "assert_no_embargo_leakage",
    "create_app",
]
