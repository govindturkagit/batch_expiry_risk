"""
Report generator — assembles the structured RunReport from risk results and exceptions.
No Joule runtime dependency.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any, Dict, List

from config import AgentConfig
from models import (
    Action,
    BatchRiskItem,
    DataQualityException,
    RiskResult,
    RunReport,
    RunSummary,
)

logger = logging.getLogger(__name__)

_DRAFT_MARKER = "DRAFT — requires human approval before action"


def generate_report(
    risk_items: List[BatchRiskItem],
    exceptions: List[DataQualityException],
    total_batches_scanned: int,
    ibp_data_age_hours: float,
    config: AgentConfig,
    triggered_by: str = "scheduler",
    plants_covered: List[str] = None,
) -> RunReport:
    """
    Assemble a complete RunReport from scored/actioned risk items.
    """
    total_exposure = sum(
        item.risk_result.risk_qty * item.risk_result.batch.moving_avg_price
        for item in risk_items
        if item.risk_result
    )

    return RunReport(
        run_id=str(uuid.uuid4()),
        timestamp=datetime.utcnow(),
        triggered_by=triggered_by,
        plants_covered=plants_covered or list(
            {item.risk_result.batch.plant for item in risk_items if item.risk_result}
        ),
        scan_horizon_days=config.risk_horizon_days,
        total_batches_scanned=total_batches_scanned,
        total_at_risk=len(risk_items),
        total_financial_exposure=round(total_exposure, 2),
        currency=config.currency,
        status="completed",
        ibp_data_age_hours=round(ibp_data_age_hours, 2),
        batch_risk_items=risk_items,
        exceptions=exceptions,
    )


def serialize_report(report: RunReport) -> Dict[str, Any]:
    """
    Serialize a RunReport to a JSON-compatible dict for the report store.
    All draft artefacts include the DRAFT marker string.
    """
    def serialize_action(a: Action) -> Dict[str, Any]:
        artefact = a.draft_artefact
        if artefact and _DRAFT_MARKER not in artefact:
            artefact = _DRAFT_MARKER + "\n\n" + artefact
        return {
            "action_type": a.action_type,
            "action_label": a.action_label,
            "summary": a.summary,
            "eligible": a.eligible,
            "ineligible_reason": a.ineligible_reason,
            "draft_artefact": artefact,
        }

    def serialize_item(item: BatchRiskItem) -> Dict[str, Any]:
        r = item.risk_result
        b = r.batch
        return {
            "item_id": item.item_id,
            "batch_id": b.batch_id,
            "material": b.material,
            "description": b.description,
            "plant": b.plant,
            "storage_location": b.storage_location,
            "bin": b.bin_id,
            "risk_qty": r.risk_qty,
            "uom": b.uom,
            "unit_value": b.moving_avg_price,
            "total_exposure": round(r.risk_qty * b.moving_avg_price, 2),
            "sled": b.sled.isoformat() if b.sled else None,
            "days_to_expiry": r.days_to_expiry,
            "risk_score": r.risk_score,
            "score_breakdown": r.score_breakdown,
            "confidence_level": r.confidence_level,
            "ibp_forecast_confidence": r.ibp_forecast_confidence,
            "recommended_actions": [serialize_action(a) for a in item.recommended_actions],
        }

    def serialize_exception(e: DataQualityException) -> Dict[str, Any]:
        return {
            "batch_id": e.batch_id,
            "material": e.material,
            "plant": e.plant,
            "issue_type": e.issue_type,
            "issue_detail": e.issue_detail,
        }

    return {
        "run_id": report.run_id,
        "timestamp": report.timestamp.isoformat(),
        "triggered_by": report.triggered_by,
        "plants_covered": report.plants_covered,
        "scan_horizon_days": report.scan_horizon_days,
        "total_batches_scanned": report.total_batches_scanned,
        "total_at_risk": report.total_at_risk,
        "total_financial_exposure": report.total_financial_exposure,
        "currency": report.currency,
        "status": report.status,
        "failure_reason": report.failure_reason,
        "ibp_data_age_hours": report.ibp_data_age_hours,
        "batch_risk_items": [serialize_item(i) for i in report.batch_risk_items],
        "exceptions": [serialize_exception(e) for e in report.exceptions],
    }


def deserialize_report_summary(data: Dict[str, Any]) -> RunSummary:
    """Deserialize a stored report dict into a RunSummary (lightweight)."""
    from models import RunSummary
    return RunSummary(
        run_id=data["run_id"],
        timestamp=datetime.fromisoformat(data["timestamp"]),
        status=data.get("status", "completed"),
        total_batches_scanned=data.get("total_batches_scanned", 0),
        total_at_risk=data.get("total_at_risk", 0),
        total_financial_exposure=data.get("total_financial_exposure", 0.0),
        currency=data.get("currency", "USD"),
        triggered_by=data.get("triggered_by", "scheduler"),
    )
