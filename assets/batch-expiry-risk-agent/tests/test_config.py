"""Tests for config.py — weight validation, defaults, env override."""
import os
import pytest

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

from config import AgentConfig, ConfigurationError, load_config


def test_default_weights_sum_to_100():
    cfg = AgentConfig()
    assert abs(cfg.w_expiry + cfg.w_exposure + cfg.w_value + cfg.w_bin - 100.0) < 0.001


def test_validate_raises_when_weights_wrong(monkeypatch):
    monkeypatch.setenv("W_EXPIRY", "50")
    monkeypatch.setenv("W_EXPOSURE", "30")
    monkeypatch.setenv("W_VALUE", "20")
    monkeypatch.setenv("W_BIN", "20")  # sum = 120
    with pytest.raises(ConfigurationError, match="sum to 100"):
        load_config()


def test_default_risk_horizon():
    cfg = AgentConfig()
    assert cfg.risk_horizon_days == 60


def test_env_override_risk_horizon(monkeypatch):
    monkeypatch.setenv("RISK_HORIZON_DAYS", "90")
    cfg = AgentConfig()
    assert cfg.risk_horizon_days == 90


def test_default_action_types():
    cfg = AgentConfig()
    assert set(cfg.action_types_enabled) == {1, 2, 3, 4, 5}


def test_action_enabled(monkeypatch):
    monkeypatch.setenv("ACTION_TYPES_ENABLED", "1,3,5")
    cfg = AgentConfig()
    assert cfg.is_action_enabled(1)
    assert not cfg.is_action_enabled(2)
    assert cfg.is_action_enabled(3)


def test_plant_scope_empty_means_all():
    cfg = AgentConfig()
    assert cfg.is_plant_in_scope("ANY_PLANT")


def test_plant_scope_restricted(monkeypatch):
    monkeypatch.setenv("PLANTS", "1000,2000")
    cfg = AgentConfig()
    assert cfg.is_plant_in_scope("1000")
    assert not cfg.is_plant_in_scope("3000")


def test_markdown_tiers_ascending():
    cfg = AgentConfig()
    assert cfg.md_tier_1 <= cfg.md_tier_2 <= cfg.md_tier_3


def test_validate_raises_invalid_residual_threshold(monkeypatch):
    monkeypatch.setenv("RESIDUAL_QTY_THRESHOLD", "1.5")
    with pytest.raises(ConfigurationError):
        load_config()
