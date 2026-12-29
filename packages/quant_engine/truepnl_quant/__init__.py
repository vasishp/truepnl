"""TrueP&L Quant & 3-Line Rupee Reality Engine package."""

from __future__ import annotations

from .cost_engine import (
    REGIME_FY25_26,
    REGIME_FY26_27,
    TAX_REGIMES,
    StatutoryCostEngine,
    TaxRegime,
    apply_slippage,
    compute_half_spread_slippage,
    compute_stock_option_delivery_margin,
    get_index_lot_size,
    get_tax_regime,
    round_tick,
    trading_days_between,
)
from .execution_core import FIXED_SLOT_INR, RUNAWAY_TOLERANCE_PCT, SPOT_CHECK_TIERS
from .execution_engine import (
    OPEN_MTM_SENTINEL_EMBARGO_IST,
    SUPPORTED_REACTION_LAGS,
    QuantExecutionEngine,
    simulate_tipster_claimed_curve,
)
from .market_provider import (
    IST_OFFSET,
    MarketCandleProvider,
    SeededFixtureCandleProvider,
    UpstoxBreezeLiveProvider,
    create_market_provider,
    format_ist_iso,
    parse_ist_datetime,
)
from .window_slicer import (
    ConservationInvariantError,
    WindowAuditSlice,
    WindowSlicer,
    build_audited_trade_row,
    verify_rupee_conservation_invariant,
    verify_since_joined_isolation_invariant,
)

__all__ = [
    "ConservationInvariantError",
    "FIXED_SLOT_INR",
    "IST_OFFSET",
    "MarketCandleProvider",
    "OPEN_MTM_SENTINEL_EMBARGO_IST",
    "QuantExecutionEngine",
    "REGIME_FY25_26",
    "REGIME_FY26_27",
    "RUNAWAY_TOLERANCE_PCT",
    "SPOT_CHECK_TIERS",
    "SUPPORTED_REACTION_LAGS",
    "SeededFixtureCandleProvider",
    "StatutoryCostEngine",
    "TAX_REGIMES",
    "TaxRegime",
    "UpstoxBreezeLiveProvider",
    "WindowAuditSlice",
    "WindowSlicer",
    "apply_slippage",
    "build_audited_trade_row",
    "compute_half_spread_slippage",
    "compute_stock_option_delivery_margin",
    "create_market_provider",
    "format_ist_iso",
    "get_index_lot_size",
    "get_tax_regime",
    "parse_ist_datetime",
    "round_tick",
    "simulate_tipster_claimed_curve",
    "trading_days_between",
    "verify_rupee_conservation_invariant",
    "verify_since_joined_isolation_invariant",
]
