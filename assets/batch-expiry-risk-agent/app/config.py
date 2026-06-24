"""
Configuration module for the Batch Expiry Risk Agent.
All parameters are loaded from environment variables with documented defaults.
Deployed on SAP BTP Cloud Foundry — no Joule runtime dependency.
"""
import os
from dataclasses import dataclass, field
from typing import List


class ConfigurationError(Exception):
    """Raised when configuration is invalid."""
    pass


def _env_int(key: str, default: int) -> int:
    return int(os.environ.get(key, str(default)))


def _env_float(key: str, default: float) -> float:
    return float(os.environ.get(key, str(default)))


def _env_bool(key: str, default: bool) -> bool:
    val = os.environ.get(key, str(default)).lower()
    return val in ("1", "true", "yes")


def _env_str(key: str, default: str) -> str:
    return os.environ.get(key, default)


def _env_list_int(key: str, default: List[int]) -> List[int]:
    raw = os.environ.get(key)
    if not raw:
        return default
    return [int(x.strip()) for x in raw.split(",") if x.strip()]


def _env_list_str(key: str, default: List[str]) -> List[str]:
    raw = os.environ.get(key)
    if not raw:
        return default
    return [x.strip() for x in raw.split(",") if x.strip()]


@dataclass
class AgentConfig:
    # ── Scan horizons ──────────────────────────────────────────────────────────
    risk_horizon_days: int = field(default_factory=lambda: _env_int("RISK_HORIZON_DAYS", 60))
    demand_horizon_days: int = field(default_factory=lambda: _env_int("DEMAND_HORIZON_DAYS", 90))

    # ── Residual quantity thresholds ───────────────────────────────────────────
    residual_qty_threshold: float = field(default_factory=lambda: _env_float("RESIDUAL_QTY_THRESHOLD", 0.10))
    residual_qty_absolute: float = field(default_factory=lambda: _env_float("RESIDUAL_QTY_ABSOLUTE", 50.0))

    # ── Risk scoring ──────────────────────────────────────────────────────────
    min_risk_qty: float = field(default_factory=lambda: _env_float("MIN_RISK_QTY", 0.0))
    min_score_threshold: float = field(default_factory=lambda: _env_float("MIN_SCORE_THRESHOLD", 20.0))

    # ── Risk score weights (must sum to 100) ──────────────────────────────────
    w_expiry: float = field(default_factory=lambda: _env_float("W_EXPIRY", 40.0))
    w_exposure: float = field(default_factory=lambda: _env_float("W_EXPOSURE", 30.0))
    w_value: float = field(default_factory=lambda: _env_float("W_VALUE", 20.0))
    w_bin: float = field(default_factory=lambda: _env_float("W_BIN", 10.0))

    # ── Action eligibility ────────────────────────────────────────────────────
    min_shelf_life_post_transfer_days: int = field(default_factory=lambda: _env_int("MIN_SHELF_LIFE_POST_TRANSFER_DAYS", 14))
    transfer_buffer_days: int = field(default_factory=lambda: _env_int("TRANSFER_BUFFER_DAYS", 5))

    # ── Markdown ──────────────────────────────────────────────────────────────
    markdown_enabled: bool = field(default_factory=lambda: _env_bool("MARKDOWN_ENABLED", True))
    markdown_trigger_days: int = field(default_factory=lambda: _env_int("MARKDOWN_TRIGGER_DAYS", 30))
    markdown_min_qty: float = field(default_factory=lambda: _env_float("MARKDOWN_MIN_QTY", 1.0))
    md_tier_1: float = field(default_factory=lambda: _env_float("MD_TIER_1", 15.0))
    md_tier_2: float = field(default_factory=lambda: _env_float("MD_TIER_2", 30.0))
    md_tier_3: float = field(default_factory=lambda: _env_float("MD_TIER_3", 50.0))

    # ── Return to Vendor ──────────────────────────────────────────────────────
    rtv_min_days_remaining: int = field(default_factory=lambda: _env_int("RTV_MIN_DAYS_REMAINING", 21))
    rtv_escalation_threshold: float = field(default_factory=lambda: _env_float("RTV_ESCALATION_THRESHOLD", 5000.0))

    # ── Data freshness ────────────────────────────────────────────────────────
    ibp_data_freshness_hours: int = field(default_factory=lambda: _env_int("IBP_DATA_FRESHNESS_HOURS", 24))

    # ── Hazmat ────────────────────────────────────────────────────────────────
    hazmat_exclude: bool = field(default_factory=lambda: _env_bool("HAZMAT_EXCLUDE", True))

    # ── Reporting ─────────────────────────────────────────────────────────────
    currency: str = field(default_factory=lambda: _env_str("CURRENCY", "USD"))

    # ── Scope ─────────────────────────────────────────────────────────────────
    plants: List[str] = field(default_factory=lambda: _env_list_str("PLANTS", []))  # empty = All
    storage_types_in_scope: List[str] = field(
        default_factory=lambda: _env_list_str("STORAGE_TYPES_IN_SCOPE", [])  # empty = All
    )
    action_types_enabled: List[int] = field(
        default_factory=lambda: _env_list_int("ACTION_TYPES_ENABLED", [1, 2, 3, 4, 5])
    )

    # ── SAP connectivity (CF environment / BTP service bindings) ──────────────
    ewm_destination_name: str = field(
        default_factory=lambda: _env_str("EWM_DESTINATION_NAME", "EWM_ONPREM")
    )
    ibp_base_url: str = field(default_factory=lambda: _env_str("IBP_BASE_URL", ""))
    ibp_token_url: str = field(default_factory=lambda: _env_str("IBP_TOKEN_URL", ""))
    ibp_client_id: str = field(default_factory=lambda: _env_str("IBP_CLIENT_ID", ""))
    ibp_client_secret: str = field(default_factory=lambda: _env_str("IBP_CLIENT_SECRET", ""))

    # ── Report store ──────────────────────────────────────────────────────────
    report_store_type: str = field(
        default_factory=lambda: _env_str("REPORT_STORE_TYPE", "objectstore")
    )

    def validate(self) -> None:
        """Validate configuration. Raises ConfigurationError on invalid state."""
        weight_sum = self.w_expiry + self.w_exposure + self.w_value + self.w_bin
        if abs(weight_sum - 100.0) > 0.001:
            raise ConfigurationError(
                f"Risk score weights must sum to 100. "
                f"Current sum: {weight_sum} "
                f"(W_EXPIRY={self.w_expiry}, W_EXPOSURE={self.w_exposure}, "
                f"W_VALUE={self.w_value}, W_BIN={self.w_bin})"
            )
        if self.risk_horizon_days <= 0:
            raise ConfigurationError("RISK_HORIZON_DAYS must be > 0")
        if self.demand_horizon_days <= 0:
            raise ConfigurationError("DEMAND_HORIZON_DAYS must be > 0")
        if not (0.0 <= self.residual_qty_threshold <= 1.0):
            raise ConfigurationError("RESIDUAL_QTY_THRESHOLD must be between 0 and 1")
        if self.md_tier_1 > self.md_tier_2 or self.md_tier_2 > self.md_tier_3:
            raise ConfigurationError(
                "Markdown tiers must be ascending: MD_TIER_1 <= MD_TIER_2 <= MD_TIER_3"
            )

    def is_plant_in_scope(self, plant: str) -> bool:
        return not self.plants or plant in self.plants

    def is_storage_type_in_scope(self, storage_type: str) -> bool:
        return not self.storage_types_in_scope or storage_type in self.storage_types_in_scope

    def is_action_enabled(self, action_number: int) -> bool:
        return action_number in self.action_types_enabled


def load_config() -> AgentConfig:
    """Load and validate agent configuration from environment variables."""
    config = AgentConfig()
    config.validate()
    return config
