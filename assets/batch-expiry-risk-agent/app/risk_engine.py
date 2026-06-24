"""
Risk calculation engine — net risk quantity, scoring, prioritisation.
Pure Python, no external dependencies. No Joule runtime dependency.
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Dict, List, Optional, Tuple

from config import AgentConfig
from models import BatchRecord, BinConfig, RiskResult

logger = logging.getLogger(__name__)

# Bin velocity score mapping: C=100 (highest risk), B=50, A=0
_BIN_VELOCITY_SCORE: Dict[str, float] = {"C": 100.0, "B": 50.0, "A": 0.0}

# Approximate max financial exposure for normalisation (USD); override via MAX_EXPOSURE_NORMALISE env var
_MAX_EXPOSURE_DEFAULT = 500_000.0


def calculate_net_risk_quantity(
    batch: BatchRecord,
    open_order_qty: float,
    ibp_demand: float,  # total demand for sku/location over DEMAND_HORIZON_DAYS
    config: AgentConfig,
) -> Optional[RiskResult]:
    """
    Calculate net risk quantity for a single batch.
    Returns None if the batch should be excluded (fully covered, below threshold, or no SLED).
    """
    if batch.sled is None:
        return None

    today = date.today()
    days_to_expiry = (batch.sled - today).days

    if days_to_expiry < 0:
        # Already expired — still flag with days_to_expiry = 0 for disposal recommendation
        days_to_expiry = 0

    # Net quantity after confirmed open orders
    net_risk_qty = max(0.0, batch.quantity - open_order_qty)

    # Check if batch is already covered: residual below BOTH thresholds
    residual_pct = net_risk_qty / batch.quantity if batch.quantity > 0 else 0.0
    pct_covered = residual_pct < config.residual_qty_threshold
    abs_covered = net_risk_qty < config.residual_qty_absolute
    if pct_covered and abs_covered and open_order_qty > 0:
        logger.debug(
            "Batch %s excluded: fully covered by orders (residual %.1f units, %.1f%%)",
            batch.batch_id, net_risk_qty, residual_pct * 100,
        )
        return None

    # Projected consumption before expiry from IBP demand
    consumption_rate = ibp_demand / config.demand_horizon_days if config.demand_horizon_days > 0 else 0.0
    projected_consumption = consumption_rate * days_to_expiry
    risk_qty = max(0.0, net_risk_qty - projected_consumption)

    if risk_qty <= config.min_risk_qty and config.min_risk_qty > 0:
        return None

    return RiskResult(
        batch=batch,
        net_risk_qty=net_risk_qty,
        days_to_expiry=days_to_expiry,
        consumption_rate=consumption_rate,
        projected_consumption=projected_consumption,
        risk_qty=risk_qty,
        risk_score=0.0,           # populated by score_batch()
        score_breakdown={},        # populated by score_batch()
        confidence_level="High",   # may be downgraded later
        ibp_forecast_confidence="",
        total_sku_stock=0.0,       # populated by caller after aggregation
    )


def score_batch(
    result: RiskResult,
    bin_config: Optional[BinConfig],
    config: AgentConfig,
    max_exposure: float = _MAX_EXPOSURE_DEFAULT,
) -> RiskResult:
    """
    Compute risk score (0–100) using configurable weighted formula.
    Modifies result in place and returns it.
    """
    # Component 1: days-to-expiry score (sooner = higher risk)
    if config.risk_horizon_days > 0:
        expiry_score = max(
            0.0,
            100.0 * (1.0 - result.days_to_expiry / config.risk_horizon_days)
        )
    else:
        expiry_score = 100.0

    # Component 2: exposure score (risk_qty as % of total SKU stock)
    if result.total_sku_stock > 0:
        exposure_score = min(100.0, (result.risk_qty / result.total_sku_stock) * 100.0)
    else:
        exposure_score = 50.0  # unknown total stock — assign mid score

    # Component 3: financial value score (risk_qty × moving_avg_price, normalised)
    financial_exposure = result.risk_qty * result.batch.moving_avg_price
    value_score = min(100.0, (financial_exposure / max(max_exposure, 1.0)) * 100.0)

    # Component 4: bin velocity score (C-bin = highest risk)
    velocity = bin_config.velocity_class if bin_config else "B"
    bin_score = _BIN_VELOCITY_SCORE.get(velocity.upper(), 50.0)

    # Weighted total
    total_score = (
        (expiry_score   * config.w_expiry)
        + (exposure_score * config.w_exposure)
        + (value_score    * config.w_value)
        + (bin_score      * config.w_bin)
    ) / 100.0

    result.risk_score = round(min(100.0, total_score), 2)
    result.score_breakdown = {
        "expiry":   round(expiry_score, 2),
        "exposure": round(exposure_score, 2),
        "value":    round(value_score, 2),
        "bin":      round(bin_score, 2),
    }
    return result


def sort_and_filter(
    results: List[RiskResult], config: AgentConfig
) -> List[RiskResult]:
    """
    Sort by risk score descending. Suppress batches below MIN_SCORE_THRESHOLD.
    """
    filtered = [r for r in results if r.risk_score >= config.min_score_threshold]
    return sorted(filtered, key=lambda r: r.risk_score, reverse=True)


def assign_confidence(result: RiskResult, ibp_stale: bool) -> RiskResult:
    """
    Assign confidence level to a risk result.
    Low if IBP data is stale or demand data is missing.
    High if score >= 70, Medium if 40–69, Low otherwise (or stale).
    """
    if ibp_stale or result.ibp_forecast_confidence == "MISSING":
        result.confidence_level = "Low"
    elif result.risk_score >= 70:
        result.confidence_level = "High"
    elif result.risk_score >= 40:
        result.confidence_level = "Medium"
    else:
        result.confidence_level = "Low"
    return result


def compute_total_sku_stock(batches: List[BatchRecord]) -> Dict[Tuple[str, str], float]:
    """
    Compute total stock per (material, plant) combination across all batches.
    Used to calculate exposure percentage in scoring.
    """
    totals: Dict[Tuple[str, str], float] = {}
    for b in batches:
        key = (b.material, b.plant)
        totals[key] = totals.get(key, 0.0) + b.quantity
    return totals
