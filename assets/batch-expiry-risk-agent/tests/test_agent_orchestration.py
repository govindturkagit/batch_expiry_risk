"""Tests for agent orchestration — full pipeline, halt-on-failure, no partial reports."""
import os
import sys
from datetime import date, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))


def _raw_batch(batch_id="B001", days=25, plant="1000"):
    from datetime import date, timedelta
    sled = (date.today() + timedelta(days=days)).strftime("%Y-%m-%d")
    return {
        "Batch": batch_id, "Material": "M001", "MaterialDescription": "Widget",
        "Plant": plant, "StorageLocation": "SL01", "StorageBin": "BIN-C",
        "UnrestrictedStockQty": "100", "BaseUnit": "EA",
        "ShelfLifeExpirationDate": sled, "TemperatureClass": "AMBIENT",
        "StorageConditions": "", "HazardousMaterialNumber": "",
        "MovingAveragePrice": "30.0", "StorageType": "STANDARD",
    }


def _make_batch(batch_id="B001", days=25, qty=100.0, price=30.0):
    from models import BatchRecord
    return BatchRecord(
        batch_id=batch_id, material="M001", description="Widget",
        plant="1000", storage_location="SL01", bin_id="BIN-C",
        quantity=qty, uom="EA",
        sled=date.today() + timedelta(days=days),
        temperature_class="AMBIENT", storage_conditions="",
        hazmat_flag=False, moving_avg_price=price, storage_type="STANDARD",
    )


@pytest.mark.asyncio
@patch("data_ingestion.get_batch_records")
@patch("data_ingestion.get_warehouse_bins")
@patch("data_ingestion.get_open_sales_orders")
@patch("data_ingestion.get_open_reservations")
@patch("data_ingestion.get_ibp_demand_forecast")
@patch("data_ingestion.get_purchasing_info_records")
@patch("scan_pipeline.save_report")
async def test_full_pipeline_completes(
    mock_save, mock_pir, mock_ibp, mock_resv, mock_so, mock_bins, mock_batches
):
    mock_batches.return_value = [_raw_batch()]
    mock_bins.return_value = []
    mock_so.return_value = []
    mock_resv.return_value = []
    mock_ibp.return_value = ({("M001", "1000"): 90.0}, 1.0)
    mock_pir.return_value = []
    mock_save.return_value = "run-001"

    from scan_pipeline import run_scan
    report = await run_scan(triggered_by="on-demand")

    assert report.status == "completed"
    assert report.total_batches_scanned >= 1
    mock_save.assert_called_once()


@pytest.mark.asyncio
@patch("data_ingestion.get_batch_records")
async def test_halts_on_ewm_connection_failure(mock_batches):
    from data_ingestion import DataIngestionError
    mock_batches.side_effect = Exception("EWM unreachable")

    from scan_pipeline import run_scan
    with pytest.raises(Exception):
        await run_scan()


@pytest.mark.asyncio
@patch("data_ingestion.get_batch_records")
@patch("data_ingestion.get_warehouse_bins")
@patch("data_ingestion.get_open_sales_orders")
@patch("data_ingestion.get_open_reservations")
@patch("data_ingestion.get_ibp_demand_forecast")
@patch("data_ingestion.get_purchasing_info_records")
@patch("scan_pipeline.save_report")
async def test_ibp_stale_downgrades_confidence(
    mock_save, mock_pir, mock_ibp, mock_resv, mock_so, mock_bins, mock_batches
):
    from sap_api_client import IBPDataStaleError
    mock_batches.return_value = [_raw_batch()]
    mock_bins.return_value = []
    mock_so.return_value = []
    mock_resv.return_value = []
    mock_ibp.side_effect = IBPDataStaleError("Stale data — 26h old")
    mock_pir.return_value = []
    mock_save.return_value = "run-002"

    from scan_pipeline import run_scan
    report = await run_scan()

    assert report.status == "completed"
    # All confidence levels should be Low when IBP is stale
    for item in report.batch_risk_items:
        assert item.risk_result.confidence_level == "Low"


@pytest.mark.asyncio
@patch("data_ingestion.get_batch_records")
@patch("data_ingestion.get_warehouse_bins")
@patch("data_ingestion.get_open_sales_orders")
@patch("data_ingestion.get_open_reservations")
@patch("data_ingestion.get_ibp_demand_forecast")
@patch("data_ingestion.get_purchasing_info_records")
@patch("scan_pipeline.save_report")
async def test_save_report_failure_raises(
    mock_save, mock_pir, mock_ibp, mock_resv, mock_so, mock_bins, mock_batches
):
    mock_batches.return_value = [_raw_batch()]
    mock_bins.return_value = []
    mock_so.return_value = []
    mock_resv.return_value = []
    mock_ibp.return_value = ({}, 0.5)
    mock_pir.return_value = []
    mock_save.side_effect = Exception("Object store unavailable")

    from scan_pipeline import run_scan
    with pytest.raises(Exception, match="Object store unavailable"):
        await run_scan()


@pytest.mark.asyncio
@patch("data_ingestion.get_batch_records")
@patch("data_ingestion.get_warehouse_bins")
@patch("data_ingestion.get_open_sales_orders")
@patch("data_ingestion.get_open_reservations")
@patch("data_ingestion.get_ibp_demand_forecast")
@patch("data_ingestion.get_purchasing_info_records")
@patch("scan_pipeline.save_report")
async def test_missing_demand_adds_exception(
    mock_save, mock_pir, mock_ibp, mock_resv, mock_so, mock_bins, mock_batches
):
    """When IBP has no demand for a SKU/location, it should be added to exceptions."""
    mock_batches.return_value = [_raw_batch()]
    mock_bins.return_value = []
    mock_so.return_value = []
    mock_resv.return_value = []
    mock_ibp.return_value = ({}, 0.0)   # no demand for any SKU
    mock_pir.return_value = []
    mock_save.return_value = "run-003"

    from scan_pipeline import run_scan
    report = await run_scan()

    assert report.status == "completed"
    issue_types = [e.issue_type for e in report.exceptions]
    assert "MISSING_DEMAND" in issue_types
