"""Tests for risk_engine.py — net risk qty, scoring, FEFO exclusion."""
import os
import sys
from datetime import date, timedelta

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

from config import AgentConfig
from models import BatchRecord, BinConfig
from risk_engine import (
    assign_confidence,
    calculate_net_risk_quantity,
    compute_total_sku_stock,
    score_batch,
    sort_and_filter,
)


def _batch(days_to_sled=30, qty=100.0, price=10.0, temp="AMBIENT", hazmat=False):
    return BatchRecord(
        batch_id="BATCH001",
        material="MAT001",
        description="Test Material",
        plant="1000",
        storage_location="SL01",
        bin_id="BIN-C-01",
        quantity=qty,
        uom="EA",
        sled=date.today() + timedelta(days=days_to_sled),
        temperature_class=temp,
        storage_conditions="Standard",
        hazmat_flag=hazmat,
        moving_avg_price=price,
        storage_type="STANDARD",
    )


def _config(**kwargs):
    cfg = AgentConfig()
    for k, v in kwargs.items():
        object.__setattr__(cfg, k, v)
    return cfg


def test_basic_risk_qty():
    batch = _batch(days_to_sled=30, qty=100.0)
    cfg = _config(demand_horizon_days=90, residual_qty_threshold=0.10, residual_qty_absolute=5.0)
    result = calculate_net_risk_quantity(batch, 0.0, 30.0, cfg)  # 30 units demand over 90 days
    assert result is not None
    assert result.days_to_expiry == 30
    # consumption = (30/90)*30 = 10 units; net_risk = 100; risk_qty = 100 - 10 = 90
    assert abs(result.risk_qty - 90.0) < 0.1


def test_fully_covered_batch_excluded():
    batch = _batch(days_to_sled=30, qty=100.0)
    cfg = _config(demand_horizon_days=90, residual_qty_threshold=0.10, residual_qty_absolute=5.0)
    # Open orders cover 96 units: residual = 4 units (4% < 10% threshold AND 4 < 5 absolute)
    result = calculate_net_risk_quantity(batch, 96.0, 0.0, cfg)
    assert result is None


def test_partially_covered_batch_included():
    batch = _batch(days_to_sled=30, qty=100.0)
    cfg = _config(demand_horizon_days=90, residual_qty_threshold=0.10, residual_qty_absolute=50.0)
    # Open orders cover 40 units; residual = 60 (60% > 10%, and 60 > 50 absolute)
    result = calculate_net_risk_quantity(batch, 40.0, 0.0, cfg)
    assert result is not None
    assert result.net_risk_qty == 60.0


def test_missing_sled_returns_none():
    batch = _batch()
    batch.sled = None
    cfg = _config()
    result = calculate_net_risk_quantity(batch, 0.0, 0.0, cfg)
    assert result is None


def test_score_increases_with_urgency():
    batch = _batch(days_to_sled=5, qty=100.0, price=100.0)
    cfg = _config()
    result30 = calculate_net_risk_quantity(_batch(days_to_sled=30), 0.0, 0.0, cfg)
    result5 = calculate_net_risk_quantity(batch, 0.0, 0.0, cfg)
    result30.total_sku_stock = 100.0
    result5.total_sku_stock = 100.0
    score_batch(result30, None, cfg)
    score_batch(result5, None, cfg)
    assert result5.risk_score > result30.risk_score


def test_c_bin_higher_score_than_a_bin():
    batch = _batch(days_to_sled=20, qty=100.0)
    cfg = _config()
    result = calculate_net_risk_quantity(batch, 0.0, 0.0, cfg)
    result.total_sku_stock = 100.0

    bin_a = BinConfig("BIN-A", "WH01", "STANDARD", "A", "AMBIENT")
    bin_c = BinConfig("BIN-C", "WH01", "STANDARD", "C", "AMBIENT")

    import copy
    result_a = copy.deepcopy(result)
    result_c = copy.deepcopy(result)
    score_batch(result_a, bin_a, cfg)
    score_batch(result_c, bin_c, cfg)
    assert result_c.risk_score > result_a.risk_score


def test_sort_and_filter_suppresses_low_scores():
    batch = _batch(days_to_sled=55, qty=1.0, price=0.01)
    cfg = _config(min_score_threshold=20.0, risk_horizon_days=60)
    result = calculate_net_risk_quantity(batch, 0.0, 0.0, cfg)
    if result:
        result.total_sku_stock = 1.0
        score_batch(result, None, cfg)
        results = sort_and_filter([result], cfg)
        # Low-exposure, near-horizon batch may score below threshold
        for r in results:
            assert r.risk_score >= 20.0


def test_confidence_low_when_ibp_stale():
    batch = _batch()
    cfg = _config()
    result = calculate_net_risk_quantity(batch, 0.0, 0.0, cfg)
    result.total_sku_stock = 100.0
    result.risk_score = 80.0
    assign_confidence(result, ibp_stale=True)
    assert result.confidence_level == "Low"


def test_confidence_high_for_fresh_high_score():
    batch = _batch()
    cfg = _config()
    result = calculate_net_risk_quantity(batch, 0.0, 0.0, cfg)
    result.total_sku_stock = 100.0
    result.risk_score = 75.0
    assign_confidence(result, ibp_stale=False)
    assert result.confidence_level == "High"


def test_compute_total_sku_stock():
    batches = [
        _batch(qty=100.0),
        _batch(qty=50.0),
    ]
    totals = compute_total_sku_stock(batches)
    assert totals[("MAT001", "1000")] == 150.0
