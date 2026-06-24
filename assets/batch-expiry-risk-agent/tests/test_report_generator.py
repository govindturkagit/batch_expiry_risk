"""Tests for report_generator.py — serialisation, confidence, draft artefact marking."""
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

from config import AgentConfig
from models import (
    Action,
    BatchRecord,
    BatchRiskItem,
    DataQualityException,
    RiskResult,
    RunReport,
)
from report_generator import generate_report, serialize_report


def _batch():
    return BatchRecord(
        batch_id="B001", material="M001", description="Widget",
        plant="1000", storage_location="SL01", bin_id="BIN-C",
        quantity=100.0, uom="EA",
        sled=date.today() + timedelta(days=20),
        temperature_class="AMBIENT", storage_conditions="",
        hazmat_flag=False, moving_avg_price=25.0, storage_type="ST",
    )


def _result(batch):
    return RiskResult(
        batch=batch, net_risk_qty=80.0, days_to_expiry=20,
        consumption_rate=1.0, projected_consumption=20.0,
        risk_qty=60.0, risk_score=72.5,
        score_breakdown={"expiry": 70.0, "exposure": 60.0, "value": 50.0, "bin": 100.0},
        confidence_level="High", ibp_forecast_confidence="", total_sku_stock=100.0,
    )


def test_generate_report_fields():
    batch = _batch()
    result = _result(batch)
    item = BatchRiskItem(risk_result=result, recommended_actions=[])
    cfg = AgentConfig()
    report = generate_report([item], [], 50, 2.5, cfg, "on-demand", ["1000"])

    assert report.total_batches_scanned == 50
    assert report.total_at_risk == 1
    assert report.currency == "USD"
    assert report.status == "completed"
    assert report.ibp_data_age_hours == 2.5
    assert abs(report.total_financial_exposure - 60.0 * 25.0) < 0.01


def test_serialize_report_structure():
    batch = _batch()
    result = _result(batch)
    action = Action(
        action_type=3, action_label="Markdown",
        summary="Apply 15% markdown",
        draft_artefact="Markdown event for M001",
        eligible=True,
    )
    item = BatchRiskItem(risk_result=result, recommended_actions=[action])
    cfg = AgentConfig()
    report = generate_report([item], [], 50, 0.0, cfg)
    data = serialize_report(report)

    assert data["status"] == "completed"
    assert len(data["batch_risk_items"]) == 1
    serialized_item = data["batch_risk_items"][0]
    assert serialized_item["batch_id"] == "B001"
    assert serialized_item["risk_score"] == 72.5
    assert len(serialized_item["recommended_actions"]) == 1
    assert "DRAFT" in serialized_item["recommended_actions"][0]["draft_artefact"]


def test_serialize_adds_draft_marker_if_missing():
    batch = _batch()
    result = _result(batch)
    action = Action(
        action_type=4, action_label="RTV",
        summary="Return to Vendor",
        draft_artefact="Return quantity 50 units to Vendor A",
        eligible=True,
    )
    item = BatchRiskItem(risk_result=result, recommended_actions=[action])
    cfg = AgentConfig()
    report = generate_report([item], [], 10, 0.0, cfg)
    data = serialize_report(report)
    artefact = data["batch_risk_items"][0]["recommended_actions"][0]["draft_artefact"]
    assert "DRAFT" in artefact


def test_exceptions_in_report():
    cfg = AgentConfig()
    exc = DataQualityException("B002", "M002", "1000", "MISSING_SLED", "No SLED found")
    report = generate_report([], [exc], 10, 0.0, cfg)
    data = serialize_report(report)
    assert len(data["exceptions"]) == 1
    assert data["exceptions"][0]["issue_type"] == "MISSING_SLED"


def test_monetary_values_use_configured_currency():
    cfg = AgentConfig()
    object.__setattr__(cfg, "currency", "EUR")
    report = generate_report([], [], 10, 0.0, cfg)
    data = serialize_report(report)
    assert data["currency"] == "EUR"
