"""
Data ingestion layer — fetches fresh data from SAP EWM and SAP IBP.
All API calls go through sap_api_client (CF-compatible HTTP adapter).
No Joule runtime dependency.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple

from config import AgentConfig
from models import (
    BatchRecord,
    BinConfig,
    DataQualityException,
    VendorRTVInfo,
)
from sap_api_client import (
    IBPDataStaleError,
    SAPAPIError,
    get_batch_records,
    get_ibp_demand_forecast,
    get_open_reservations,
    get_open_sales_orders,
    get_purchasing_info_records,
    get_shelf_life_data,
    get_warehouse_bins,
)

logger = logging.getLogger(__name__)


class DataIngestionError(Exception):
    """Raised when a required data source cannot be fetched."""


def fetch_batch_records(
    config: AgentConfig,
) -> Tuple[List[BatchRecord], List[DataQualityException]]:
    """
    Fetch all batch master records from SAP EWM with SLED within RISK_HORIZON_DAYS.
    Returns (batches, exceptions). Batches with missing SLED go to exceptions list.
    """
    horizon_date = date.today() + timedelta(days=config.risk_horizon_days)
    try:
        raw = get_batch_records(
            config.ewm_destination_name,
            horizon_date,
            config.plants,
        )
    except Exception as exc:
        raise DataIngestionError(f"EWM batch records: {exc}") from exc

    batches: List[BatchRecord] = []
    exceptions: List[DataQualityException] = []

    for r in raw:
        batch_id = r.get("Batch") or r.get("BatchNumber", "")
        material = r.get("Material", "")
        plant = r.get("Plant", "")
        storage_type = r.get("StorageType", "")

        if not config.is_plant_in_scope(plant):
            continue
        if not config.is_storage_type_in_scope(storage_type):
            continue

        sled_raw = r.get("ShelfLifeExpirationDate") or r.get("BestBeforeDate")
        sled: Optional[date] = None
        if sled_raw:
            try:
                # SAP OData returns dates as "/Date(timestamp)/" or "YYYY-MM-DD"
                if sled_raw.startswith("/Date("):
                    ms = int(sled_raw[6:sled_raw.index(")")])
                    from datetime import datetime
                    sled = datetime.utcfromtimestamp(ms / 1000).date()
                else:
                    sled = date.fromisoformat(sled_raw[:10])
            except (ValueError, TypeError):
                sled = None

        if sled is None:
            exceptions.append(DataQualityException(
                batch_id=batch_id,
                material=material,
                plant=plant,
                issue_type="MISSING_SLED",
                issue_detail=f"Batch {batch_id}: ShelfLifeExpirationDate is missing or unparseable",
            ))
            continue

        batches.append(BatchRecord(
            batch_id=batch_id,
            material=material,
            description=r.get("MaterialDescription", r.get("ProductName", "")),
            plant=plant,
            storage_location=r.get("StorageLocation", ""),
            bin_id=r.get("StorageBin", r.get("Bin", "")),
            quantity=float(r.get("UnrestrictedStockQty") or r.get("BatchQuantity", 0)),
            uom=r.get("BaseUnit", r.get("UnitOfMeasure", "EA")),
            sled=sled,
            temperature_class=r.get("TemperatureClass", "AMBIENT"),
            storage_conditions=r.get("StorageConditions", ""),
            hazmat_flag=str(r.get("HazardousMaterialNumber", "")).strip() != "",
            moving_avg_price=float(r.get("MovingAveragePrice") or r.get("StandardPrice", 0)),
            storage_type=storage_type,
        ))

    logger.debug("Ingested %d batch records, %d exceptions", len(batches), len(exceptions))
    return batches, exceptions


def fetch_bin_configuration(
    config: AgentConfig, warehouse: str
) -> Dict[str, BinConfig]:
    """
    Fetch warehouse bin configuration (velocity class, temperature zone) from EWM.
    Returns dict keyed by bin_id.
    """
    try:
        raw = get_warehouse_bins(config.ewm_destination_name, warehouse)
    except Exception as exc:
        raise DataIngestionError(f"EWM bin configuration: {exc}") from exc

    bins: Dict[str, BinConfig] = {}
    for r in raw:
        bin_id = r.get("StorageBin", r.get("BinId", ""))
        if bin_id:
            bins[bin_id] = BinConfig(
                bin_id=bin_id,
                warehouse=warehouse,
                storage_type=r.get("StorageType", ""),
                velocity_class=r.get("BinVelocityClass") or r.get("ABCIndicator", "B"),
                temperature_zone=r.get("TemperatureZone") or r.get("TemperatureClass", "AMBIENT"),
            )
    return bins


def fetch_open_order_quantities(
    config: AgentConfig, batches: List[BatchRecord]
) -> Dict[str, float]:
    """
    Fetch total confirmed open order quantities per batch from EWM/ERP.
    Returns dict: batch_id -> confirmed_qty.
    """
    material_numbers = list({b.material for b in batches})
    plants = list({b.plant for b in batches})

    try:
        sales_orders = get_open_sales_orders(
            config.ewm_destination_name, material_numbers, plants
        )
        reservations = get_open_reservations(
            config.ewm_destination_name, material_numbers
        )
    except Exception as exc:
        raise DataIngestionError(f"EWM open orders/reservations: {exc}") from exc

    confirmed: Dict[str, float] = {}

    for order in sales_orders:
        items = order.get("to_Item", {}).get("results", [])
        for item in items:
            batch = item.get("Batch", "")
            qty = float(item.get("RequestedQuantity") or item.get("OrderQuantity", 0))
            if batch:
                confirmed[batch] = confirmed.get(batch, 0.0) + qty

    for res in reservations:
        batch = res.get("Batch", "")
        open_qty = float(res.get("OpenQuantity") or res.get("ReservationQuantity", 0))
        if batch:
            confirmed[batch] = confirmed.get(batch, 0.0) + open_qty

    return confirmed


def fetch_ibp_demand(
    config: AgentConfig, batches: List[BatchRecord]
) -> Tuple[Dict[Tuple[str, str], float], float]:
    """
    Fetch consensus demand forecast from SAP IBP.
    Returns (forecast_dict, data_age_hours).
    Raises DataIngestionError if IBP is unreachable.
    IBPDataStaleError propagates as-is (caller handles confidence downgrade).
    """
    sku_locs = list({(b.material, b.plant) for b in batches})
    try:
        return get_ibp_demand_forecast(
            sku_locs,
            config.demand_horizon_days,
            config.ibp_data_freshness_hours,
        )
    except IBPDataStaleError:
        raise  # propagate stale error; caller downgrades confidence
    except Exception as exc:
        raise DataIngestionError(f"IBP demand forecast: {exc}") from exc


def fetch_vendor_rtv_info(
    config: AgentConfig, batches: List[BatchRecord]
) -> Dict[str, VendorRTVInfo]:
    """
    Fetch purchasing info records to determine RTV eligibility per material.
    Returns dict: material -> VendorRTVInfo.
    """
    material_numbers = list({b.material for b in batches})
    try:
        raw = get_purchasing_info_records(config.ewm_destination_name, material_numbers)
    except Exception as exc:
        raise DataIngestionError(f"Purchasing info records (RTV): {exc}") from exc

    rtv_info: Dict[str, VendorRTVInfo] = {}
    for r in raw:
        material = r.get("Material", "")
        if material and material not in rtv_info:
            rtv_info[material] = VendorRTVInfo(
                material=material,
                vendor_id=r.get("Supplier", r.get("Vendor", "")),
                vendor_name=r.get("SupplierName", ""),
                po_reference=r.get("PurchasingInfoRecord", ""),
                has_active_agreement=bool(
                    r.get("SupplierReturnAllowed") or r.get("ReturnToVendorAllowed", False)
                ),
                min_return_qty=float(r.get("MinimumOrderQuantity", 1)),
                return_lead_time_days=int(r.get("PlannedDeliveryDuration", 14)),
                reason_code=r.get("ReturnReasonCode", "0005"),
            )
    return rtv_info
