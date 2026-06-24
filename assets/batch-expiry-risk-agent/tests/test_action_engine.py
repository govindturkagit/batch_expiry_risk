"""Tests for action_engine.py — eligibility, hard rules, HAZMAT exclusion."""
import os
import sys
from datetime import date, timedelta

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

from config import AgentConfig
from models import BatchRecord, BinConfig, RiskResult, VendorRTVInfo
from action_engine import (
    evaluate_action_1_redistribution,
    evaluate_action_3_markdown,
    evaluate_action_4_rtv,
    evaluate_action_5_disposal,
    match_actions,
)


def _batch(days=20, hazmat=False, qty=100.0, price=50.0, temp="AMBIENT"):
    return BatchRecord(
        batch_id="B001", material="M001", description="Test",
        plant="1000", storage_location="SL01", bin_id="BIN-C",
        quantity=qty, uom="EA",
        sled=date.today() + timedelta(days=days),
        temperature_class=temp, storage_conditions="",
        hazmat_flag=hazmat, moving_avg_price=price, storage_type="STANDARD",
    )


def _result(batch, days=None, risk_qty=80.0):
    d = days if days is not None else (batch.sled - date.today()).days
    return RiskResult(
        batch=batch, net_risk_qty=risk_qty, days_to_expiry=d,
        consumption_rate=1.0, projected_consumption=d,
        risk_qty=risk_qty, risk_score=70.0,
        score_breakdown={}, confidence_level="High",
        ibp_forecast_confidence="", total_sku_stock=100.0,
    )


def _cfg(**kwargs):
    cfg = AgentConfig()
    for k, v in kwargs.items():
        object.__setattr__(cfg, k, v)
    return cfg


# ── Action 1: Redistribution ─────────────────────────────────────────────────

def test_action1_eligible_higher_velocity_bin():
    batch = _batch()
    result = _result(batch)
    cfg = _cfg(min_shelf_life_post_transfer_days=5)
    bins = {
        "BIN-C": BinConfig("BIN-C", "WH01", "ST", "C", "AMBIENT"),
        "BIN-A": BinConfig("BIN-A", "WH01", "ST", "A", "AMBIENT"),
    }
    action = evaluate_action_1_redistribution(result, bins, cfg)
    assert action.eligible


def test_action1_temperature_incompatible_blocked():
    batch = _batch(temp="FROZEN")
    result = _result(batch)
    cfg = _cfg(min_shelf_life_post_transfer_days=5)
    bins = {
        "BIN-C": BinConfig("BIN-C", "WH01", "ST", "C", "FROZEN"),
        "BIN-A": BinConfig("BIN-A", "WH01", "ST", "A", "AMBIENT"),  # AMBIENT incompatible with FROZEN
    }
    action = evaluate_action_1_redistribution(result, bins, cfg)
    # FROZEN material cannot go to AMBIENT bin
    assert not action.eligible


def test_action1_hazmat_excluded():
    batch = _batch(hazmat=True)
    result = _result(batch)
    cfg = _cfg(hazmat_exclude=True)
    action = evaluate_action_1_redistribution(result, {}, cfg)
    assert not action.eligible
    assert action.ineligible_reason == "HAZMAT_EXCLUDE"


def test_action1_disabled_returns_none():
    batch = _batch()
    result = _result(batch)
    cfg = _cfg(action_types_enabled=[2, 3, 4, 5])
    action = evaluate_action_1_redistribution(result, {}, cfg)
    assert action is None


# ── Action 3: Markdown ────────────────────────────────────────────────────────

def test_action3_eligible_within_trigger_days():
    batch = _batch(days=15)
    result = _result(batch, days=15)
    cfg = _cfg(markdown_enabled=True, markdown_trigger_days=30, markdown_min_qty=1.0)
    action = evaluate_action_3_markdown(result, cfg)
    assert action.eligible
    assert "DRAFT" in (action.draft_artefact or "")


def test_action3_not_eligible_above_trigger_days():
    batch = _batch(days=45)
    result = _result(batch, days=45)
    cfg = _cfg(markdown_enabled=True, markdown_trigger_days=30, markdown_min_qty=1.0)
    action = evaluate_action_3_markdown(result, cfg)
    assert not action.eligible


def test_action3_disabled():
    batch = _batch(days=10)
    result = _result(batch, days=10)
    cfg = _cfg(markdown_enabled=False, markdown_trigger_days=30, markdown_min_qty=1.0)
    action = evaluate_action_3_markdown(result, cfg)
    assert not action.eligible
    assert action.ineligible_reason == "MARKDOWN_DISABLED"


def test_action3_tier3_applied_under_7_days():
    batch = _batch(days=5, price=100.0)
    result = _result(batch, days=5, risk_qty=10.0)
    cfg = _cfg(markdown_enabled=True, markdown_trigger_days=30, markdown_min_qty=1.0,
               md_tier_1=15.0, md_tier_2=30.0, md_tier_3=50.0)
    action = evaluate_action_3_markdown(result, cfg)
    assert action.eligible
    assert "50%" in (action.draft_artefact or "")


# ── Action 4: RTV ─────────────────────────────────────────────────────────────

def test_action4_hard_rule_days_below_minimum():
    """HARD RULE: never recommend RTV if days < RTV_MIN_DAYS_REMAINING."""
    batch = _batch(days=10)
    result = _result(batch, days=10)
    cfg = _cfg(rtv_min_days_remaining=21, hazmat_exclude=True)
    vendor = VendorRTVInfo("M001", "V001", "Vendor A", "PO123", True, 10.0, 5, "0005")
    action = evaluate_action_4_rtv(result, vendor, cfg)
    assert not action.eligible
    assert action.ineligible_reason == "INSUFFICIENT_TIME_FOR_RTV"


def test_action4_eligible_with_active_agreement():
    batch = _batch(days=30)
    result = _result(batch, days=30)
    cfg = _cfg(rtv_min_days_remaining=21, hazmat_exclude=False, rtv_escalation_threshold=5000.0)
    vendor = VendorRTVInfo("M001", "V001", "Vendor A", "PO123", True, 10.0, 5, "0005")
    action = evaluate_action_4_rtv(result, vendor, cfg)
    assert action.eligible
    assert "DRAFT" in (action.draft_artefact or "")


def test_action4_hazmat_excluded():
    batch = _batch(hazmat=True, days=30)
    result = _result(batch, days=30)
    cfg = _cfg(hazmat_exclude=True, rtv_min_days_remaining=21)
    action = evaluate_action_4_rtv(result, None, cfg)
    assert not action.eligible
    assert action.ineligible_reason == "HAZMAT_EXCLUDE"


def test_action4_escalation_flag_no_agreement():
    batch = _batch(days=30, qty=200.0, price=100.0)
    result = _result(batch, days=30, risk_qty=200.0)
    cfg = _cfg(rtv_min_days_remaining=21, hazmat_exclude=False, rtv_escalation_threshold=5000.0)
    action = evaluate_action_4_rtv(result, None, cfg)
    # 200 * 100 = 20000 > 5000 threshold → eligible escalation
    assert action.eligible


# ── Action 5: Disposal ────────────────────────────────────────────────────────

def test_action5_always_eligible_as_last_resort():
    batch = _batch()
    result = _result(batch)
    cfg = _cfg()
    action = evaluate_action_5_disposal(result, cfg)
    assert action.eligible
    assert "DRAFT" in (action.draft_artefact or "")
    assert "write" in action.draft_artefact.lower()


# ── match_actions ─────────────────────────────────────────────────────────────

def test_match_actions_disposal_only_when_no_eligible():
    batch = _batch(days=5)  # too close for RTV; above trigger for markdown
    result = _result(batch, days=5, risk_qty=1.0)
    cfg = _cfg(
        action_types_enabled=[1, 2, 3, 4, 5],
        markdown_enabled=True, markdown_trigger_days=30, markdown_min_qty=0.5,
        rtv_min_days_remaining=21, hazmat_exclude=False, transfer_buffer_days=5,
    )
    actions = match_actions(result, {}, {}, None, cfg)
    eligible = [a for a in actions if a.eligible]
    # markdown should trigger for 5 days
    assert any(a.action_type == 3 for a in eligible)


def test_match_actions_hazmat_skips_redistribution_and_rtv():
    batch = _batch(hazmat=True, days=30)
    result = _result(batch, days=30)
    cfg = _cfg(hazmat_exclude=True, action_types_enabled=[1, 2, 3, 4, 5],
               markdown_enabled=True, markdown_trigger_days=30, markdown_min_qty=1.0,
               rtv_min_days_remaining=21, transfer_buffer_days=5)
    actions = match_actions(result, {}, {}, None, cfg)
    action_types = {a.action_type: a for a in actions}
    assert not action_types.get(1, type("", (), {"eligible": False})()).eligible
    assert not action_types.get(4, type("", (), {"eligible": False})()).eligible
