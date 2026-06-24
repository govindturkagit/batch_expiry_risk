"""
Report store — persists and retrieves run reports.
Supports BTP Object Store (default) and local filesystem (dev/testing).
No Joule runtime dependency.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

from models import RunReport, RunSummary
from report_generator import deserialize_report_summary, serialize_report

logger = logging.getLogger(__name__)

_STORE_TYPE = os.environ.get("REPORT_STORE_TYPE", "filesystem")
_FS_DIR = os.environ.get("REPORT_STORE_FS_DIR", "/tmp/batch-expiry-reports")


class ReportStoreError(Exception):
    """Raised when report store operations fail."""


# ── Filesystem store (dev / fallback) ────────────────────────────────────────

def _fs_save(key: str, data: Dict[str, Any]) -> None:
    os.makedirs(_FS_DIR, exist_ok=True)
    path = os.path.join(_FS_DIR, f"{key}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=str)
    logger.debug("Report saved to filesystem: %s", path)


def _fs_load(key: str) -> Optional[Dict[str, Any]]:
    path = os.path.join(_FS_DIR, f"{key}.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _fs_list() -> List[str]:
    if not os.path.exists(_FS_DIR):
        return []
    return sorted(
        [f[:-5] for f in os.listdir(_FS_DIR) if f.endswith(".json")],
        reverse=True,
    )


# ── BTP Object Store ──────────────────────────────────────────────────────────

def _objectstore_client():
    """
    Build an Object Store client from VCAP_SERVICES binding.
    Uses boto3 (S3-compatible) or requests depending on service type.
    Returns a dict with {type, bucket, client}.
    """
    import json as _json
    vcap = _json.loads(os.environ.get("VCAP_SERVICES", "{}"))
    os_bindings = vcap.get("objectstore", vcap.get("object-store", []))
    if not os_bindings:
        raise ReportStoreError(
            "No objectstore VCAP_SERVICES binding. "
            "Set REPORT_STORE_TYPE=filesystem for local development."
        )
    creds = os_bindings[0]["credentials"]
    try:
        import boto3
        client = boto3.client(
            "s3",
            endpoint_url=creds.get("host", creds.get("endpoint", "")),
            aws_access_key_id=creds.get("access_key_id", ""),
            aws_secret_access_key=creds.get("secret_access_key", ""),
            region_name=creds.get("region", "us-east-1"),
        )
        return {"type": "s3", "bucket": creds.get("bucket", "batch-expiry"), "client": client}
    except ImportError as exc:
        raise ReportStoreError("boto3 required for Object Store. Add to requirements.txt.") from exc


def _os_save(key: str, data: Dict[str, Any]) -> None:
    ctx = _objectstore_client()
    body = json.dumps(data, indent=2, default=str).encode()
    ctx["client"].put_object(Bucket=ctx["bucket"], Key=f"reports/{key}.json", Body=body)
    logger.debug("Report saved to Object Store: reports/%s.json", key)


def _os_load(key: str) -> Optional[Dict[str, Any]]:
    ctx = _objectstore_client()
    try:
        resp = ctx["client"].get_object(Bucket=ctx["bucket"], Key=f"reports/{key}.json")
        return json.loads(resp["Body"].read())
    except Exception:
        return None


def _os_list(limit: int = 20) -> List[str]:
    ctx = _objectstore_client()
    resp = ctx["client"].list_objects_v2(Bucket=ctx["bucket"], Prefix="reports/", MaxKeys=limit)
    keys = [obj["Key"].replace("reports/", "").replace(".json", "")
            for obj in resp.get("Contents", [])]
    return sorted(keys, reverse=True)[:limit]


# ── Public interface ──────────────────────────────────────────────────────────

def save_report(report: RunReport) -> str:
    """Persist a RunReport. Returns the storage key (run_id)."""
    data = serialize_report(report)
    key = report.run_id
    if _STORE_TYPE == "objectstore":
        _os_save(key, data)
    else:
        _fs_save(key, data)
    logger.info("Report persisted — key=%s, status=%s", key, report.status)
    return key


def get_latest_report() -> Optional[Dict[str, Any]]:
    """Retrieve the most recent completed run report as a raw dict."""
    keys = list_run_keys(limit=5)
    for key in keys:
        data = get_report_by_id(key)
        if data and data.get("status") == "completed":
            return data
    return None


def get_report_by_id(run_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve a specific run report by run_id."""
    if _STORE_TYPE == "objectstore":
        return _os_load(run_id)
    return _fs_load(run_id)


def list_run_keys(limit: int = 20) -> List[str]:
    """List run IDs (most recent first)."""
    if _STORE_TYPE == "objectstore":
        return _os_list(limit)
    return _fs_list()[:limit]


def list_run_summaries(limit: int = 20) -> List[RunSummary]:
    """Return lightweight RunSummary objects for recent runs."""
    summaries = []
    for key in list_run_keys(limit):
        data = get_report_by_id(key)
        if data:
            try:
                summaries.append(deserialize_report_summary(data))
            except Exception as exc:
                logger.warning("Could not deserialize summary for run %s: %s", key, exc)
    return summaries
