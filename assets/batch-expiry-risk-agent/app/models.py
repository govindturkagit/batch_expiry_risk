"""
Domain models (dataclasses) for the Batch Expiry Risk Agent.
Deployed on SAP BTP Cloud Foundry — no Joule runtime dependency.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Dict, List, Optional


# ─── Input models ─────────────────────────────────────────────────────────────

@dataclass
class BatchRecord:
    batch_id: str
    material: str
    description: str
    plant: str
    storage_location: str
    bin_id: str
    quantity: float
    uom: str
    sled: Optional[date]          # None → goes to exceptions list
    temperature_class: str        # e.g. "AMBIENT", "CHILLED", "FROZEN"
    storage_conditions: str       # free text from classification
    hazmat_flag: bool
    moving_avg_price: float
    storage_type: str


@dataclass
class BinConfig:
    bin_id: str
    warehouse: str
    storage_type: str
    velocity_class: str           # "A", "B", or "C"
    temperature_zone: str         # e.g. "AMBIENT", "CHILLED", "FROZEN"


@dataclass
class VendorRTVInfo:
    material: str
    vendor_id: str
    vendor_name: str
    po_reference: str
    has_active_agreement: bool
    min_return_qty: float
    return_lead_time_days: int    # days vendor needs to process return
    reason_code: str


# ─── Intermediate calculation models ──────────────────────────────────────────

@dataclass
class RiskResult:
    batch: BatchRecord
    net_risk_qty: float
    days_to_expiry: int
    consumption_rate: float       # units/day from IBP
    projected_consumption: float
    risk_qty: float
    risk_score: float
    score_breakdown: Dict[str, float]  # {expiry, exposure, value, bin}
    confidence_level: str         # "High", "Medium", "Low"
    ibp_forecast_confidence: str
    total_sku_stock: float        # total stock of this SKU across all batches


# ─── Action models ────────────────────────────────────────────────────────────

@dataclass
class Action:
    action_type: int              # 1–5
    action_label: str
    summary: str
    draft_artefact: Optional[str] = None    # DRAFT text; None if not applicable
    eligible: bool = True
    ineligible_reason: Optional[str] = None


@dataclass
class BatchRiskItem:
    item_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    risk_result: RiskResult = None
    recommended_actions: List[Action] = field(default_factory=list)


# ─── Report models ────────────────────────────────────────────────────────────

@dataclass
class DataQualityException:
    batch_id: str
    material: str
    plant: str
    issue_type: str    # "MISSING_SLED", "MISSING_DEMAND", "CLASSIFICATION_ERROR"
    issue_detail: str


@dataclass
class RunReport:
    run_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = field(default_factory=datetime.utcnow)
    triggered_by: str = "scheduler"      # "scheduler" or "on-demand"
    plants_covered: List[str] = field(default_factory=list)
    scan_horizon_days: int = 60
    total_batches_scanned: int = 0
    total_at_risk: int = 0
    total_financial_exposure: float = 0.0
    currency: str = "USD"
    status: str = "completed"             # "completed" or "failed"
    failure_reason: Optional[str] = None
    ibp_data_age_hours: float = 0.0
    batch_risk_items: List[BatchRiskItem] = field(default_factory=list)
    exceptions: List[DataQualityException] = field(default_factory=list)


@dataclass
class RunSummary:
    run_id: str
    timestamp: datetime
    status: str
    total_batches_scanned: int
    total_at_risk: int
    total_financial_exposure: float
    currency: str
    triggered_by: str
