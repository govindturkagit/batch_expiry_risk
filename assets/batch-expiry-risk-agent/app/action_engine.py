"""
Action matching engine — evaluates each at-risk batch against 5 action types
in priority order and generates draft artefacts.
No Joule runtime dependency.

Hard rules (NEVER violate):
 1. Never recommend redistribution to a temperature-incompatible bin.
 2. Never recommend RTV if days_to_expiry < RTV_MIN_DAYS_REMAINING.
 3. If HAZMAT_EXCLUDE=True, skip actions 1 (redistribution) and 4 (RTV) for hazmat batches.
 4. All draft artefacts are DRAFT only — human approval required before action.
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Dict, List, Optional

from config import AgentConfig
from models import Action, BinConfig, RiskResult, VendorRTVInfo

logger = logging.getLogger(__name__)

# Temperature compatibility rules (source class → compatible target zones)
_TEMP_COMPAT: Dict[str, List[str]] = {
    "AMBIENT":  ["AMBIENT"],
    "CHILLED":  ["CHILLED", "FROZEN"],   # chilled material can go to chilled or frozen
    "FROZEN":   ["FROZEN"],
    "COOL":     ["COOL", "CHILLED", "FROZEN"],
}


def _temp_compatible(material_class: str, target_zone: str) -> bool:
    allowed = _TEMP_COMPAT.get(material_class.upper(), [material_class.upper()])
    return target_zone.upper() in allowed


def _markdown_pct(days_to_expiry: int, config: AgentConfig) -> float:
    if days_to_expiry <= 7:
        return config.md_tier_3
    elif days_to_expiry <= 14:
        return config.md_tier_2
    else:
        return config.md_tier_1


# ── Action evaluators ─────────────────────────────────────────────────────────

def evaluate_action_1_redistribution(
    result: RiskResult,
    all_bins: Dict[str, BinConfig],
    config: AgentConfig,
) -> Optional[Action]:
    """
    Action 1 — Redistribution to higher-velocity bin.
    HARD RULE: temperature zone must be compatible.
    """
    if not config.is_action_enabled(1):
        return None

    batch = result.batch
    if config.hazmat_exclude and batch.hazmat_flag:
        return Action(
            action_type=1,
            action_label="Redistribution",
            summary="HAZMAT batch — excluded from redistribution per HAZMAT_EXCLUDE policy.",
            eligible=False,
            ineligible_reason="HAZMAT_EXCLUDE",
        )

    # Find current bin velocity
    current_bin = all_bins.get(batch.bin_id)
    current_velocity = current_bin.velocity_class if current_bin else "B"

    # Find candidate higher-velocity bins in same plant, temperature-compatible
    velocity_rank = {"A": 3, "B": 2, "C": 1}
    current_rank = velocity_rank.get(current_velocity.upper(), 2)

    candidates = [
        b for b in all_bins.values()
        if (
            b.bin_id != batch.bin_id
            and velocity_rank.get(b.velocity_class.upper(), 1) > current_rank
            and _temp_compatible(batch.temperature_class, b.temperature_zone)
            and result.days_to_expiry >= config.min_shelf_life_post_transfer_days
        )
    ]

    if not candidates:
        return Action(
            action_type=1,
            action_label="Redistribution",
            summary="No eligible higher-velocity, temperature-compatible bin found at this plant.",
            eligible=False,
            ineligible_reason="NO_ELIGIBLE_BIN",
        )

    target = candidates[0]  # best candidate (first found; could be ranked further)
    shelf_life_after = result.days_to_expiry
    draft = (
        f"DRAFT — Redistribution Proposal (requires human approval)\n"
        f"Material: {batch.material} | Batch: {batch.batch_id}\n"
        f"Source bin: {batch.bin_id} (velocity {current_velocity}) → "
        f"Target bin: {target.bin_id} (velocity {target.velocity_class})\n"
        f"Quantity: {result.risk_qty} {batch.uom}\n"
        f"Plant: {batch.plant} | Storage Location: {batch.storage_location}\n"
        f"Remaining shelf life after transfer: {shelf_life_after} days\n"
        f"Temperature check: {batch.temperature_class} → {target.temperature_zone} ✓\n"
        f"Estimated pick-and-put duration: ~2 hours\n"
        f"Note: Planner must create and confirm transfer order in SAP EWM."
    )
    return Action(
        action_type=1,
        action_label="Redistribution",
        summary=f"Move {result.risk_qty:.1f} {batch.uom} from bin {batch.bin_id} "
                f"(vel. {current_velocity}) to {target.bin_id} (vel. {target.velocity_class}).",
        draft_artefact=draft,
        eligible=True,
    )


def evaluate_action_2_channel_reallocation(
    result: RiskResult,
    ibp_demand_by_location: Dict[str, float],
    config: AgentConfig,
) -> Optional[Action]:
    """
    Action 2 — Channel/plant reallocation based on IBP demand.
    """
    if not config.is_action_enabled(2):
        return None

    batch = result.batch
    # Find plant with higher demand than current location
    current_demand = ibp_demand_by_location.get(batch.plant, 0.0)
    better_locations = {
        loc: qty for loc, qty in ibp_demand_by_location.items()
        if loc != batch.plant and qty > current_demand
    }

    if not better_locations:
        return Action(
            action_type=2,
            action_label="Channel Reallocation",
            summary="No higher-demand channel or plant identified in IBP forecast.",
            eligible=False,
            ineligible_reason="NO_BETTER_CHANNEL",
        )

    best_dest = max(better_locations, key=lambda k: better_locations[k])
    # Assume 3-day inter-plant transfer lead time (configurable via config)
    lead_time = 3  # days
    if lead_time >= result.days_to_expiry - config.transfer_buffer_days:
        return Action(
            action_type=2,
            action_label="Channel Reallocation",
            summary=f"Transfer lead time ({lead_time}d) too close to expiry with buffer. Not feasible.",
            eligible=False,
            ineligible_reason="TRANSFER_LEAD_TIME_TOO_LONG",
        )

    draft = (
        f"DRAFT — Channel Reallocation Proposal (requires human approval)\n"
        f"Material: {batch.material} | Batch: {batch.batch_id}\n"
        f"Source plant: {batch.plant} → Destination plant/DC: {best_dest}\n"
        f"Quantity: {result.risk_qty} {batch.uom}\n"
        f"IBP demand reference: {better_locations[best_dest]:.1f} units "
        f"at {best_dest} over {config.demand_horizon_days} days\n"
        f"Days to expiry: {result.days_to_expiry} | Transfer lead time: {lead_time}d | "
        f"Buffer: {config.transfer_buffer_days}d\n"
        f"Note: Planner must initiate inter-plant transfer in SAP EWM/SD."
    )
    return Action(
        action_type=2,
        action_label="Channel Reallocation",
        summary=f"Transfer {result.risk_qty:.1f} {batch.uom} to {best_dest} "
                f"(higher IBP demand: {better_locations[best_dest]:.0f} units).",
        draft_artefact=draft,
        eligible=True,
    )


def evaluate_action_3_markdown(
    result: RiskResult,
    config: AgentConfig,
    llm_draft_fn=None,
) -> Optional[Action]:
    """
    Action 3 — Markdown/price promotion.
    llm_draft_fn: optional callable (str) -> str for LLM-enhanced draft text.
    """
    if not config.is_action_enabled(3):
        return None
    if not config.markdown_enabled:
        return Action(
            action_type=3,
            action_label="Markdown",
            summary="Markdown recommendations are disabled (MARKDOWN_ENABLED=False).",
            eligible=False,
            ineligible_reason="MARKDOWN_DISABLED",
        )

    batch = result.batch
    if result.days_to_expiry > config.markdown_trigger_days:
        return Action(
            action_type=3,
            action_label="Markdown",
            summary=f"Days to expiry ({result.days_to_expiry}) > trigger threshold "
                    f"({config.markdown_trigger_days}). Not yet eligible.",
            eligible=False,
            ineligible_reason="ABOVE_TRIGGER_DAYS",
        )
    if result.risk_qty < config.markdown_min_qty:
        return Action(
            action_type=3,
            action_label="Markdown",
            summary=f"Risk quantity ({result.risk_qty:.1f}) below minimum for markdown "
                    f"({config.markdown_min_qty}).",
            eligible=False,
            ineligible_reason="BELOW_MIN_QTY",
        )

    pct = _markdown_pct(result.days_to_expiry, config)
    base_draft = (
        f"DRAFT — Markdown Event Proposal (requires human approval)\n"
        f"Material: {batch.material} | Description: {batch.description}\n"
        f"Batch: {batch.batch_id} | Plant: {batch.plant}\n"
        f"Quantity at risk: {result.risk_qty:.1f} {batch.uom}\n"
        f"Current unit value: {config.currency} {batch.moving_avg_price:.2f}\n"
        f"Proposed markdown: {pct:.0f}%\n"
        f"Suggested promotional price: {config.currency} {batch.moving_avg_price * (1 - pct / 100):.2f}\n"
        f"Days to expiry: {result.days_to_expiry}\n"
        f"Financial exposure: {config.currency} {result.risk_qty * batch.moving_avg_price:.2f}\n"
        f"Markdown tier applied: "
        f"{'Tier 3 (≤7 days)' if result.days_to_expiry <= 7 else 'Tier 2 (≤14 days)' if result.days_to_expiry <= 14 else 'Tier 1 (≤30 days)'}\n"
        f"Action required: Pricing team to activate promotion event in SAP SD pricing conditions."
    )

    # Optionally enhance with LLM
    draft = llm_draft_fn(base_draft) if llm_draft_fn else base_draft

    return Action(
        action_type=3,
        action_label="Markdown",
        summary=f"Apply {pct:.0f}% markdown ({result.days_to_expiry}d to expiry). "
                f"Exposure: {config.currency} {result.risk_qty * batch.moving_avg_price:.2f}.",
        draft_artefact=draft,
        eligible=True,
    )


def evaluate_action_4_rtv(
    result: RiskResult,
    vendor_info: Optional[VendorRTVInfo],
    config: AgentConfig,
) -> Optional[Action]:
    """
    Action 4 — Return to Vendor.
    HARD RULE: NEVER recommend if days_to_expiry < RTV_MIN_DAYS_REMAINING.
    """
    if not config.is_action_enabled(4):
        return None

    batch = result.batch
    if config.hazmat_exclude and batch.hazmat_flag:
        return Action(
            action_type=4,
            action_label="Return to Vendor",
            summary="HAZMAT batch — excluded from RTV per HAZMAT_EXCLUDE policy.",
            eligible=False,
            ineligible_reason="HAZMAT_EXCLUDE",
        )

    # HARD RULE: time check
    if result.days_to_expiry < config.rtv_min_days_remaining:
        return Action(
            action_type=4,
            action_label="Return to Vendor",
            summary=(
                f"Days to expiry ({result.days_to_expiry}) < RTV minimum "
                f"({config.rtv_min_days_remaining}d). Vendor cannot process in time. "
                "Flagged for disposal instead."
            ),
            eligible=False,
            ineligible_reason="INSUFFICIENT_TIME_FOR_RTV",
        )

    if not vendor_info or not vendor_info.has_active_agreement:
        # Check if financial exposure justifies manual escalation
        exposure = result.risk_qty * batch.moving_avg_price
        if exposure >= config.rtv_escalation_threshold:
            return Action(
                action_type=4,
                action_label="Return to Vendor",
                summary=(
                    f"No active RTV agreement found. Financial exposure "
                    f"{config.currency} {exposure:.2f} ≥ escalation threshold "
                    f"{config.currency} {config.rtv_escalation_threshold:.2f}. "
                    "Flag for manual vendor negotiation."
                ),
                draft_artefact=(
                    f"DRAFT — RTV Escalation Flag (requires human approval)\n"
                    f"Material: {batch.material} | Batch: {batch.batch_id}\n"
                    f"No active return agreement found for this material/vendor.\n"
                    f"Financial exposure: {config.currency} {exposure:.2f}\n"
                    f"Recommendation: Procurement team to contact vendor for emergency return.\n"
                    f"Days to expiry: {result.days_to_expiry}"
                ),
                eligible=True,
            )
        return Action(
            action_type=4,
            action_label="Return to Vendor",
            summary="No active RTV agreement found and exposure below escalation threshold.",
            eligible=False,
            ineligible_reason="NO_RTV_AGREEMENT",
        )

    if result.risk_qty < vendor_info.min_return_qty:
        return Action(
            action_type=4,
            action_label="Return to Vendor",
            summary=(
                f"Risk quantity ({result.risk_qty:.1f}) below vendor minimum return qty "
                f"({vendor_info.min_return_qty:.1f})."
            ),
            eligible=False,
            ineligible_reason="BELOW_VENDOR_MIN_QTY",
        )

    from datetime import timedelta
    proposed_return_date = (date.today() + timedelta(days=vendor_info.return_lead_time_days))

    draft = (
        f"DRAFT — Return to Vendor Request (requires human approval)\n"
        f"Vendor: {vendor_info.vendor_name} ({vendor_info.vendor_id})\n"
        f"Material: {batch.material} | Batch: {batch.batch_id}\n"
        f"Plant: {batch.plant} | Storage Location: {batch.storage_location}\n"
        f"Return Quantity: {result.risk_qty:.1f} {batch.uom}\n"
        f"PO Reference: {vendor_info.po_reference}\n"
        f"Reason Code: {vendor_info.reason_code}\n"
        f"Proposed Return Date: {proposed_return_date.isoformat()}\n"
        f"Days to Expiry: {result.days_to_expiry} | Lead Time: {vendor_info.return_lead_time_days}d\n"
        f"Financial Exposure Recovered: "
        f"{result.risk_qty * batch.moving_avg_price:.2f} {config.currency}\n"
        f"Note: Procurement team must submit RTV in SAP and obtain vendor RA number."
    )
    return Action(
        action_type=4,
        action_label="Return to Vendor",
        summary=f"Return {result.risk_qty:.1f} {batch.uom} to {vendor_info.vendor_name}. "
                f"Proposed date: {proposed_return_date.isoformat()}.",
        draft_artefact=draft,
        eligible=True,
    )


def evaluate_action_5_disposal(
    result: RiskResult,
    config: AgentConfig,
) -> Action:
    """
    Action 5 — Quality hold / disposal. Last resort only.
    Always returns an action (eligible=True) — it is the ultimate fallback.
    """
    if not config.is_action_enabled(5):
        return Action(
            action_type=5,
            action_label="Disposal",
            summary="Disposal action type is disabled.",
            eligible=False,
            ineligible_reason="ACTION_DISABLED",
        )

    batch = result.batch
    write_off = result.risk_qty * batch.moving_avg_price
    draft = (
        f"DRAFT — Quality Hold / Disposal Recommendation (requires human approval)\n"
        f"Material: {batch.material} | Batch: {batch.batch_id}\n"
        f"Plant: {batch.plant} | Storage Location: {batch.storage_location} | Bin: {batch.bin_id}\n"
        f"Quantity: {result.risk_qty:.1f} {batch.uom}\n"
        f"SLED: {batch.sled} | Days to Expiry: {result.days_to_expiry}\n"
        f"Estimated Write-Off: {config.currency} {write_off:.2f}\n"
        f"Classification: {batch.storage_conditions}"
        + (" | HAZMAT: YES" if batch.hazmat_flag else "") + "\n"
        f"QM Notification Type: Suggested Q3 (Quality Notification for disposal)\n"
        f"Note: Quality Management team must create QM notification, post goods issue "
        f"to scrapping cost centre, and arrange compliant disposal per material classification."
    )
    return Action(
        action_type=5,
        action_label="Disposal",
        summary=f"Quality hold and disposal. Estimated write-off: "
                f"{config.currency} {write_off:.2f}.",
        draft_artefact=draft,
        eligible=True,
    )


def match_actions(
    result: RiskResult,
    all_bins: Dict[str, BinConfig],
    ibp_demand_by_location: Dict[str, float],
    vendor_info: Optional[VendorRTVInfo],
    config: AgentConfig,
    llm_draft_fn=None,
) -> List[Action]:
    """
    Evaluate all enabled action types in priority order (1→2→3→4→5).
    Returns the list of all evaluated actions (eligible and ineligible),
    ordered by action type. Ineligible actions are still returned so the
    report can show the full evaluation trail.
    """
    actions: List[Action] = []

    a1 = evaluate_action_1_redistribution(result, all_bins, config)
    if a1:
        actions.append(a1)

    a2 = evaluate_action_2_channel_reallocation(result, ibp_demand_by_location, config)
    if a2:
        actions.append(a2)

    a3 = evaluate_action_3_markdown(result, config, llm_draft_fn)
    if a3:
        actions.append(a3)

    a4 = evaluate_action_4_rtv(result, vendor_info, config)
    if a4:
        actions.append(a4)

    # Action 5 only if no other eligible action found
    eligible_actions = [a for a in actions if a.eligible]
    if not eligible_actions:
        a5 = evaluate_action_5_disposal(result, config)
        actions.append(a5)

    return actions
