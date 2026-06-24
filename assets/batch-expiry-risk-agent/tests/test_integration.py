"""
Integration test — end-to-end agent invoke with mocked SAP systems and real LLM.
AI Core env vars are available at test runtime; only SAP EWM/IBP are mocked.
"""
import os
import sys
from datetime import date, timedelta
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))


def _make_batch(batch_id="B001", days=20):
    from models import BatchRecord
    return BatchRecord(
        batch_id=batch_id, material="MAT001", description="Perishable Widget",
        plant="1000", storage_location="SL01", bin_id="BIN-C",
        quantity=150.0, uom="KG",
        sled=date.today() + timedelta(days=days),
        temperature_class="CHILLED", storage_conditions="Keep refrigerated",
        hazmat_flag=False, moving_avg_price=12.50, storage_type="CHILLED",
    )


@pytest.mark.asyncio
@patch("scan_pipeline.save_report")
@patch("scan_pipeline.fetch_vendor_rtv_info", return_value={})
@patch("scan_pipeline.fetch_ibp_demand", return_value={("MAT001", "1000"): 45.0})
@patch("scan_pipeline.fetch_open_order_quantities", return_value={"B001": 20.0})
@patch("scan_pipeline.fetch_bin_configuration", return_value={})
@patch("scan_pipeline.fetch_batch_records")
async def test_end_to_end_scan_pipeline(
    mock_batches, mock_bins, mock_orders, mock_ibp, mock_vendor, mock_save
):
    """Full scan pipeline with mocked SAP systems. Verifies report structure."""
    mock_batches.return_value = ([_make_batch()], [])
    mock_ibp.return_value = ({("MAT001", "1000"): 45.0}, 0.5)
    mock_save.return_value = "integration-test-run"

    from agent import run_scan
    report = await run_scan(triggered_by="integration-test")

    assert report.status == "completed"
    assert report.total_batches_scanned == 1
    assert report.currency == "USD"
    assert isinstance(report.batch_risk_items, list)
    assert isinstance(report.exceptions, list)

    if report.batch_risk_items:
        item = report.batch_risk_items[0]
        assert item.risk_result is not None
        assert item.risk_result.risk_score >= 0
        assert item.risk_result.confidence_level in ("High", "Medium", "Low")
        assert isinstance(item.recommended_actions, list)
        # All draft artefacts must include DRAFT marker
        for action in item.recommended_actions:
            if action.eligible and action.draft_artefact:
                assert "DRAFT" in action.draft_artefact or "DRAFT" in action.draft_artefact.upper()
