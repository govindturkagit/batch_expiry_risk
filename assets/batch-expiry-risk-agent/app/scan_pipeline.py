"""
Scan pipeline — orchestrates the full batch expiry risk scan.
Separated from agent.py to allow testing without LangGraph/SAP SDK dependencies.

Pipeline:
  M1 — Data ingestion (EWM + IBP)
  M2 — Risk scan (net risk quantity for all batches)
  M3 — Prioritisation (scoring + filtering)
  M4 — Action matching (recommend actions + draft artefacts)
  M5 — Report delivery (persist to report store)
"""
from __future__ import annotations

import logging
import uuid
from typing import List

from opentelemetry import trace

from action_engine import match_actions
from config import AgentConfig, load_config
from data_ingestion import (
    DataIngestionError,
    fetch_batch_records,
    fetch_bin_configuration,
    fetch_ibp_demand,
    fetch_open_order_quantities,
    fetch_vendor_rtv_info,
)
from models import BatchRiskItem, DataQualityException, RunReport
from report_generator import generate_report
from report_store import save_report
from risk_engine import (
    assign_confidence,
    calculate_net_risk_quantity,
    compute_total_sku_stock,
    score_batch,
    sort_and_filter,
)
from sap_api_client import IBPDataStaleError

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


@tracer.start_as_current_span("M1_data_ingestion")
async def _ingest_data(config: AgentConfig, run_id: str):
    """M1 — Fetch all input data from EWM and IBP."""
    ibp_stale = False
    ibp_age_hours = 0.0

    try:
        batches, exceptions = fetch_batch_records(config)
    except DataIngestionError as exc:
        logger.error(
            "M1.missed: data ingestion failed — source=EWM_batches, reason=%s, run_id=%s",
            exc, run_id,
        )
        raise

    warehouses = list({b.plant for b in batches}) if batches else []
    bin_map = {}
    for wh in warehouses[:5]:
        try:
            bin_map.update(fetch_bin_configuration(config, wh))
        except DataIngestionError as exc:
            logger.warning("Could not fetch bin config for warehouse %s: %s", wh, exc)

    try:
        order_qtys = fetch_open_order_quantities(config, batches)
    except DataIngestionError as exc:
        logger.error(
            "M1.missed: data ingestion failed — source=EWM_orders, reason=%s, run_id=%s",
            exc, run_id,
        )
        raise

    try:
        ibp_demand, ibp_age_hours = fetch_ibp_demand(config, batches)
    except IBPDataStaleError as exc:
        logger.warning("IBP data stale — %s. Confidence downgraded to Low.", exc)
        ibp_stale = True
        ibp_demand = {}
        ibp_age_hours = config.ibp_data_freshness_hours + 1.0
    except DataIngestionError as exc:
        logger.error(
            "M1.missed: data ingestion failed — source=IBP_demand, reason=%s, run_id=%s",
            exc, run_id,
        )
        raise

    try:
        vendor_info = fetch_vendor_rtv_info(config, batches)
    except DataIngestionError as exc:
        logger.warning(
            "Could not fetch vendor RTV info: %s. RTV recommendations may be limited.", exc
        )
        vendor_info = {}

    logger.info(
        "M1.achieved: data ingestion complete — %d batches fetched from EWM, "
        "IBP forecast age %.1fh, run_id=%s",
        len(batches), ibp_age_hours, run_id,
    )
    return batches, exceptions, bin_map, order_qtys, ibp_demand, vendor_info, ibp_age_hours, ibp_stale


@tracer.start_as_current_span("M2_risk_scan")
async def _run_risk_scan(batches, exceptions, order_qtys, ibp_demand, ibp_stale, config, run_id):
    """M2 — Calculate net risk quantity for all batches."""
    sku_totals = compute_total_sku_stock(batches)
    results = []

    for batch in batches:
        open_qty = order_qtys.get(batch.batch_id, 0.0)
        demand_key = (batch.material, batch.plant)
        ibp_qty = ibp_demand.get(demand_key, 0.0)

        if ibp_qty == 0.0 and not ibp_stale:
            exceptions.append(DataQualityException(
                batch_id=batch.batch_id,
                material=batch.material,
                plant=batch.plant,
                issue_type="MISSING_DEMAND",
                issue_detail=(
                    f"No IBP demand data found for {batch.material}/{batch.plant}"
                ),
            ))

        result = calculate_net_risk_quantity(batch, open_qty, ibp_qty, config)
        if result:
            result.total_sku_stock = sku_totals.get(
                (batch.material, batch.plant), batch.quantity
            )
            results.append(result)

    logger.info(
        "M2.achieved: risk scan complete — %d batches scanned, %d at risk, "
        "%d skipped (data exceptions), run_id=%s",
        len(batches), len(results), len(exceptions), run_id,
    )
    return results


@tracer.start_as_current_span("M3_prioritisation")
async def _prioritise(results, bin_map, ibp_stale, config, run_id):
    """M3 — Score, rank, and filter at-risk batches."""
    scored = []
    for result in results:
        bin_cfg = bin_map.get(result.batch.bin_id)
        score_batch(result, bin_cfg, config)
        assign_confidence(result, ibp_stale)
        scored.append(result)

    surfaced = sort_and_filter(scored, config)
    total_exposure = sum(r.risk_qty * r.batch.moving_avg_price for r in surfaced)

    logger.info(
        "M3.achieved: prioritisation complete — %d batches surfaced (score >= %.0f), "
        "total exposure %s %.2f, run_id=%s",
        len(surfaced), config.min_score_threshold, config.currency, total_exposure, run_id,
    )
    return surfaced


@tracer.start_as_current_span("M4_action_matching")
async def _match_all_actions(surfaced_results, bin_map, ibp_demand, vendor_info, config, run_id):
    """M4 — Match actions and generate draft artefacts for all at-risk batches."""
    risk_items: List[BatchRiskItem] = []
    rtv_count = md_count = xfr_count = 0

    for result in surfaced_results:
        location_demand = {
            loc: qty for (mat, loc), qty in ibp_demand.items()
            if mat == result.batch.material
        }
        v_info = vendor_info.get(result.batch.material)
        actions = match_actions(result, bin_map, location_demand, v_info, config)

        for a in actions:
            if a.eligible:
                if a.action_type == 4:
                    rtv_count += 1
                elif a.action_type == 3:
                    md_count += 1
                elif a.action_type in (1, 2):
                    xfr_count += 1

        risk_items.append(BatchRiskItem(
            risk_result=result,
            recommended_actions=actions,
        ))

    draft_count = sum(
        1 for item in risk_items
        for a in item.recommended_actions
        if a.eligible and a.draft_artefact
    )
    logger.info(
        "M4.achieved: action matching complete — %d actions recommended, "
        "%d draft artefacts generated (RTV=%d, markdown=%d, transfer=%d), run_id=%s",
        sum(1 for item in risk_items for a in item.recommended_actions if a.eligible),
        draft_count, rtv_count, md_count, xfr_count, run_id,
    )
    return risk_items


async def run_scan(triggered_by: str = "scheduler") -> RunReport:
    """
    Execute the full batch expiry risk scan pipeline.
    Raises on any unrecoverable data source failure — never produces a partial report silently.
    """
    run_id = str(uuid.uuid4())
    config = load_config()

    # M1 — Data ingestion
    try:
        (batches, exceptions, bin_map, order_qtys,
         ibp_demand, vendor_info, ibp_age_hours, ibp_stale) = await _ingest_data(config, run_id)
    except (DataIngestionError, Exception) as exc:
        report = RunReport(
            run_id=run_id, status="failed",
            failure_reason=str(exc), triggered_by=triggered_by,
        )
        save_report(report)
        raise

    # M2 — Risk scan
    try:
        risk_results = await _run_risk_scan(
            batches, exceptions, order_qtys, ibp_demand, ibp_stale, config, run_id
        )
    except Exception as exc:
        logger.error("M2.missed: risk scan did not complete — reason=%s, run_id=%s", exc, run_id)
        raise

    # M3 — Prioritisation
    try:
        surfaced = await _prioritise(risk_results, bin_map, ibp_stale, config, run_id)
    except Exception as exc:
        logger.error("M3.missed: prioritisation failed — reason=%s, run_id=%s", exc, run_id)
        raise

    # M4 — Action matching
    try:
        risk_items = await _match_all_actions(
            surfaced, bin_map, ibp_demand, vendor_info, config, run_id
        )
    except Exception as exc:
        logger.error(
            "M4.missed: action matching did not complete — reason=%s, run_id=%s", exc, run_id
        )
        raise

    # Assemble report
    report = generate_report(
        risk_items=risk_items,
        exceptions=exceptions,
        total_batches_scanned=len(batches),
        ibp_data_age_hours=ibp_age_hours,
        config=config,
        triggered_by=triggered_by,
    )
    report.run_id = run_id

    # M5 — Persist report
    try:
        key = save_report(report)
        logger.info(
            "M5.achieved: report delivered — run_id=%s, timestamp=%s, report_store_key=%s",
            run_id, report.timestamp.isoformat(), key,
        )
    except Exception as exc:
        logger.error("M5.missed: report delivery failed — reason=%s, run_id=%s", exc, run_id)
        raise

    return report
