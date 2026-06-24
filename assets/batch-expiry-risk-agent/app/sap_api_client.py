"""SAP API client -- sync facade over the async EWM and IBP destination clients.

This module retains the same public interface as the original sap_api_client.py
so that data_ingestion.py and all tests require zero changes.

Internally each function creates (or reuses) an async client instance and runs
the coroutine via asyncio.run() or the running event loop when available.

For CF: all HTTP is done via EWMClient (BTP Destination + Cloud Connector) and
IBPClient (BTP Destination OAuth2). No env-var credentials are required.

For Joule / local testing: IBD_TESTING=1 keeps the same sync facade but
data_ingestion tests mock the functions at the data_ingestion module level,
so the actual HTTP layer is never reached in unit tests.
"""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from ewm_client import (
    EWMClient,
    BATCH_ROOT,
    SHELF_LIFE_ROOT,
    WAREHOUSE_BIN_ROOT,
    SALES_ORDER_ROOT,
    RESERVATION_ROOT,
    INFO_RECORD_ROOT,
)
from ibp_client import IBPClient, DEMAND_FORECASTS_PATH, DEMAND_PLANS_PATH

logger = logging.getLogger(__name__)


class SAPAPIError(Exception):
    """Raised when a SAP API call fails."""


class IBPDataStaleError(Exception):
    """Raised when IBP forecast data exceeds the configured freshness threshold."""


# Module-level client singletons (created lazily per destination name)
_ewm_clients: Dict[str, EWMClient] = {}
_ibp_client: Optional[IBPClient] = None


def _get_ewm(destination_name: str) -> EWMClient:
    if destination_name not in _ewm_clients:
        _ewm_clients[destination_name] = EWMClient(destination_name=destination_name)
    return _ewm_clients[destination_name]


def _get_ibp() -> IBPClient:
    global _ibp_client
    if _ibp_client is None:
        _ibp_client = IBPClient()
    return _ibp_client


def _run(coro):
    """Run a coroutine synchronously from any context (sync or async caller).

    When called from within a running event loop (e.g. uvicorn/gunicorn-uvicorn),
    asyncio.run() must NOT be used because it would try to create a second event
    loop in the same thread.  Instead we offload to a dedicated worker thread
    that creates its own fresh event loop.
    """
    import concurrent.futures

    def _run_in_thread(c):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(c)
        finally:
            loop.close()

    try:
        running_loop = asyncio.get_running_loop()
    except RuntimeError:
        running_loop = None

    if running_loop is not None and running_loop.is_running():
        # We are inside an async context (uvicorn worker). Offload to a thread
        # that owns its own event loop so we do not deadlock or nest loops.
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(_run_in_thread, coro)
            return future.result()

    # Pure sync context: just run directly.
    return asyncio.run(coro)


# -- EWM OData calls -----------------------------------------------------------

def get_batch_records(
    destination_name: str,
    filter_sled_before: date,
    plants: List[str],
) -> List[Dict[str, Any]]:
    """Read batch master records from SAP EWM via OData API_BATCH_SRV."""
    client = _get_ewm(destination_name)
    sled_str = filter_sled_before.strftime("%Y-%m-%d")
    plant_filter = ""
    if plants:
        pf = " or ".join(f"Plant eq '{p}'" for p in plants)
        plant_filter = f" and ({pf})"

    flt = (
        f"ShelfLifeExpirationDate le datetime'{sled_str}T00:00:00'{plant_filter}"
    )
    params = {
        "$filter": flt,
        "$top": "1000",
        "$select": (
            "Batch,Material,MaterialDescription,Plant,StorageLocation,"
            "StorageBin,UnrestrictedStockQty,BaseUnit,ShelfLifeExpirationDate,"
            "TemperatureClass,StorageConditions,HazardousMaterialNumber,"
            "MovingAveragePrice,StorageType"
        ),
    }
    result = _run(client.get(f"{BATCH_ROOT}/Batch", params=params))
    if isinstance(result, dict) and result.get("error"):
        raise SAPAPIError(
            f"EWM batch records {result.get('status_code')}: {result.get('message')}"
        )
    return result.get("results", []) if isinstance(result, dict) else []


def get_shelf_life_data(
    destination_name: str,
    batch_ids: List[str],
) -> List[Dict[str, Any]]:
    """Read shelf life version data from CT_RIMS_SLVERSION_0001."""
    client = _get_ewm(destination_name)
    results = []
    for batch_id in batch_ids[:100]:
        params = {
            "$filter": f"Batch eq '{batch_id}'",
            "$top": "10",
            "$select": "Batch,Material,Plant,ShelfLifeExpirationDate,ManufactureDate,RemainingShelfLife",
        }
        result = _run(client.get(f"{SHELF_LIFE_ROOT}/ShelfLifeData", params=params))
        if isinstance(result, dict) and not result.get("error"):
            results.extend(result.get("results", []))
    return results


def get_warehouse_bins(
    destination_name: str,
    warehouse: str,
) -> List[Dict[str, Any]]:
    """Read warehouse storage bin configuration from WAREHOUSESTORAGEBIN_0001."""
    client = _get_ewm(destination_name)
    params = {
        "$filter": f"WarehouseNumber eq '{warehouse}'",
        "$top": "1000",
        "$select": "WarehouseNumber,StorageType,StorageBin,BinVelocityClass,TemperatureCondition",
    }
    result = _run(client.get(f"{WAREHOUSE_BIN_ROOT}/WarehouseStorageBin", params=params))
    if isinstance(result, dict) and result.get("error"):
        raise SAPAPIError(
            f"EWM warehouse bins {result.get('status_code')}: {result.get('message')}"
        )
    return result.get("results", []) if isinstance(result, dict) else []


def get_open_sales_orders(
    destination_name: str,
    material_numbers: List[str],
    plants: List[str],
) -> List[Dict[str, Any]]:
    """Read confirmed open sales orders from API_SALES_ORDER_SRV."""
    client = _get_ewm(destination_name)
    mat_filter = " or ".join(f"Material eq '{m}'" for m in material_numbers[:50])
    params = {
        "$filter": f"({mat_filter}) and OverallDeliveryStatus ne 'C'",
        "$top": "100",
        "$expand": "to_Item",
    }
    result = _run(client.get(f"{SALES_ORDER_ROOT}/A_SalesOrder", params=params))
    if isinstance(result, dict) and result.get("error"):
        raise SAPAPIError(
            f"EWM sales orders {result.get('status_code')}: {result.get('message')}"
        )
    return result.get("results", []) if isinstance(result, dict) else []


def get_open_reservations(
    destination_name: str,
    material_numbers: List[str],
) -> List[Dict[str, Any]]:
    """Read open material reservations from API_RESERVATION_DOCUMENT_SRV."""
    client = _get_ewm(destination_name)
    mat_filter = " or ".join(f"Product eq '{m}'" for m in material_numbers[:50])
    params = {
        "$filter": f"({mat_filter}) and IssuedQuantity lt OpenQuantity",
        "$top": "100",
        "$select": "Reservation,ReservationItem,Product,Plant,OpenQuantity,IssuedQuantity,BaseUnit",
    }
    result = _run(client.get(f"{RESERVATION_ROOT}/A_ReservationDocument", params=params))
    if isinstance(result, dict) and result.get("error"):
        raise SAPAPIError(
            f"EWM reservations {result.get('status_code')}: {result.get('message')}"
        )
    return result.get("results", []) if isinstance(result, dict) else []


def get_purchasing_info_records(
    destination_name: str,
    material_numbers: List[str],
) -> List[Dict[str, Any]]:
    """Read purchasing info records from API_INFORECORD_PROCESS_SRV."""
    client = _get_ewm(destination_name)
    mat_filter = " or ".join(f"Material eq '{m}'" for m in material_numbers[:50])
    params = {
        "$filter": f"({mat_filter})",
        "$top": "100",
        "$select": (
            "PurchasingInfoRecord,Material,Supplier,PurchasingOrganization,"
            "Plant,PurchasingInfoRecordCategory"
        ),
    }
    result = _run(client.get(f"{INFO_RECORD_ROOT}/A_PurchasingInfoRecord", params=params))
    if isinstance(result, dict) and result.get("error"):
        raise SAPAPIError(
            f"EWM info records {result.get('status_code')}: {result.get('message')}"
        )
    return result.get("results", []) if isinstance(result, dict) else []


# -- IBP REST calls ------------------------------------------------------------

def get_ibp_demand_forecast(
    sku_location_pairs: List[Tuple[str, str]],
    horizon_days: int,
    freshness_hours: int,
) -> Tuple[Dict[Tuple[str, str], float], float]:
    """Fetch consensus demand forecast from SAP IBP via BTP Destination."""
    client = _get_ibp()
    params = {"top": 100, "horizon": horizon_days}
    result = _run(client.get(DEMAND_FORECASTS_PATH, params=params))

    if isinstance(result, dict) and result.get("error"):
        raise SAPAPIError(
            f"IBP demand forecast {result.get('status_code')}: {result.get('message')}"
        )

    # Check data freshness
    last_updated_str = ""
    if isinstance(result, dict):
        last_updated_str = (
            result.get("lastUpdated")
            or (result.get("metadata") or {}).get("lastUpdated", "")
            or ""
        )
    data_age_hours = 0.0
    if last_updated_str:
        try:
            last_updated = datetime.fromisoformat(last_updated_str.replace("Z", "+00:00"))
            data_age_hours = (
                datetime.utcnow().replace(tzinfo=None)
                - last_updated.replace(tzinfo=None)
            ).total_seconds() / 3600
            if data_age_hours > freshness_hours:
                raise IBPDataStaleError(
                    f"IBP forecast data is {data_age_hours:.1f}h old "
                    f"(threshold: {freshness_hours}h). "
                    "All confidence ratings downgraded to Low."
                )
        except (ValueError, TypeError):
            logger.warning("Could not parse IBP lastUpdated timestamp: %s", last_updated_str)

    forecast: Dict[Tuple[str, str], float] = {}
    items = []
    if isinstance(result, dict):
        items = result.get("value", result.get("results", []))
    for item in items:
        sku = item.get("product") or item.get("material") or item.get("sku", "")
        loc = item.get("location") or item.get("plant", "")
        qty = float(item.get("quantity") or item.get("forecastQuantity", 0))
        if sku and loc:
            forecast[(sku, loc)] = forecast.get((sku, loc), 0.0) + qty

    return forecast, data_age_hours


def get_ibp_demand_plans(
    freshness_hours: int,
) -> Tuple[Dict[str, Any], float]:
    """Fetch demand plan data from SAP IBP Demand Plans REST API."""
    client = _get_ibp()
    params = {"top": 100}
    result = _run(client.get(DEMAND_PLANS_PATH, params=params))
    if isinstance(result, dict) and result.get("error"):
        raise SAPAPIError(
            f"IBP demand plans {result.get('status_code')}: {result.get('message')}"
        )
    return result if isinstance(result, dict) else {}, 0.0
