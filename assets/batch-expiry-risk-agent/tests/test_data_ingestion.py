"""Tests for data_ingestion.py — missing SLED to exceptions, IBP stale error."""
import os
import sys
from datetime import date, timedelta
from unittest.mock import patch, MagicMock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

from config import AgentConfig
from data_ingestion import (
    DataIngestionError,
    fetch_batch_records,
    fetch_ibp_demand,
)
from sap_api_client import IBPDataStaleError


def _cfg():
    cfg = AgentConfig()
    return cfg


def _raw_batch(batch_id="B001", sled="2026-07-15", plant="1000"):
    return {
        "Batch": batch_id,
        "Material": "MAT001",
        "MaterialDescription": "Test Material",
        "Plant": plant,
        "StorageLocation": "SL01",
        "StorageBin": "BIN-C",
        "UnrestrictedStockQty": "100",
        "BaseUnit": "EA",
        "ShelfLifeExpirationDate": sled,
        "TemperatureClass": "AMBIENT",
        "StorageConditions": "",
        "HazardousMaterialNumber": "",
        "MovingAveragePrice": "25.0",
        "StorageType": "STANDARD",
    }


@patch("data_ingestion.get_batch_records")
def test_fetch_batch_records_missing_sled_goes_to_exceptions(mock_api):
    mock_api.return_value = [
        _raw_batch(batch_id="B001", sled="2026-07-15"),
        _raw_batch(batch_id="B002", sled=""),  # missing SLED
    ]
    cfg = _cfg()
    batches, exceptions = fetch_batch_records(cfg)
    batch_ids = [b.batch_id for b in batches]
    exc_ids = [e.batch_id for e in exceptions]
    assert "B001" in batch_ids
    assert "B002" not in batch_ids
    assert "B002" in exc_ids
    assert exceptions[0].issue_type == "MISSING_SLED"


@patch("data_ingestion.get_batch_records")
def test_fetch_batch_records_plant_filter(mock_api):
    mock_api.return_value = [
        _raw_batch(batch_id="B001", plant="1000"),
        _raw_batch(batch_id="B002", plant="2000"),
    ]
    cfg = _cfg()
    object.__setattr__(cfg, "plants", ["1000"])
    batches, _ = fetch_batch_records(cfg)
    assert all(b.plant == "1000" for b in batches)


@patch("data_ingestion.get_batch_records")
def test_fetch_batch_records_api_error_raises_ingestion_error(mock_api):
    mock_api.side_effect = Exception("Connection refused")
    cfg = _cfg()
    with pytest.raises(DataIngestionError, match="EWM batch records"):
        fetch_batch_records(cfg)


@patch("data_ingestion.get_ibp_demand_forecast")
def test_fetch_ibp_demand_stale_propagates(mock_ibp):
    mock_ibp.side_effect = IBPDataStaleError("Data is 30h old")
    cfg = _cfg()
    from models import BatchRecord
    batch = BatchRecord(
        batch_id="B001", material="M001", description="",
        plant="1000", storage_location="SL01", bin_id="BIN-C",
        quantity=100.0, uom="EA",
        sled=date.today() + timedelta(days=30),
        temperature_class="AMBIENT", storage_conditions="",
        hazmat_flag=False, moving_avg_price=25.0, storage_type="ST",
    )
    with pytest.raises(IBPDataStaleError):
        fetch_ibp_demand(cfg, [batch])


@patch("data_ingestion.get_ibp_demand_forecast")
def test_fetch_ibp_demand_connection_error_raises(mock_ibp):
    mock_ibp.side_effect = Exception("Timeout")
    cfg = _cfg()
    from models import BatchRecord
    batch = BatchRecord(
        batch_id="B001", material="M001", description="",
        plant="1000", storage_location="SL01", bin_id="BIN-C",
        quantity=100.0, uom="EA",
        sled=date.today() + timedelta(days=30),
        temperature_class="AMBIENT", storage_conditions="",
        hazmat_flag=False, moving_avg_price=25.0, storage_type="ST",
    )
    with pytest.raises(DataIngestionError, match="IBP demand forecast"):
        fetch_ibp_demand(cfg, [batch])
