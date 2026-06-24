"""Resolve SAP AI Core credentials from a BTP destination and create an LLM.

Single helper: init_llm_from_destination().
Reads the destination named AICORE_DESTINATION_NAME (default "aicore") via the
BTP destination service binding, pushes AICORE_* env vars that gen_ai_hub reads,
and returns a LangChain BaseChatModel via init_llm.

This module is the CF runtime path. On Joule (JOULE_RUNTIME=1), sap_cloud_sdk
handles AI Core configuration directly via set_aicore_config() in main.py.
"""
from __future__ import annotations

import logging
import os
from typing import Any

import httpx

from ewm_client import _DestinationResolver, _first_binding

logger = logging.getLogger(__name__)

# gen_ai_hub is only available on CF (sap-ai-sdk-gen installed).
# Imported lazily inside init_llm_from_destination to avoid ImportError
# in test environments where the package is not installed.

AICORE_DESTINATION_ENV = "AICORE_DESTINATION_NAME"
DEFAULT_AICORE_DESTINATION = "aicore"


async def _fetch_destination_raw(name: str) -> dict[str, Any]:
    """Fetch raw destination configuration from BTP Destination Service."""
    creds = _first_binding("destination") or {}
    if not creds:
        raise RuntimeError("No 'destination' service binding found in VCAP_SERVICES.")
    resolver = _DestinationResolver()
    bearer = await resolver.xsuaa_token()
    uri = creds["uri"].rstrip("/")
    url = f"{uri}/destination-configuration/v1/destinations/{name}"
    async with httpx.AsyncClient(timeout=20.0) as c:
        resp = await c.get(
            url,
            headers={"Authorization": f"Bearer {bearer}", "Accept": "application/json"},
        )
    if resp.status_code >= 400:
        raise RuntimeError(
            f"Destination service returned {resp.status_code} for '{name}': {resp.text}"
        )
    return resp.json()


async def init_llm_from_destination(
    model_name: str,
    *,
    temperature: float = 0.0,
    max_tokens: int | None = None,
    destination_name: str | None = None,
) -> Any:
    """
    Resolve AI Core credentials from a BTP destination and return a LangChain LLM.

    Idempotent: if AICORE_BASE_URL is already set (e.g. from a prior call or
    local env override), skips the destination fetch.

    Args:
        model_name: LLM model name (e.g. "gpt-4o"). Override at runtime with
                    AGENT_LLM_MODEL env var.
        temperature: LLM sampling temperature (0.0 = deterministic).
        max_tokens: Maximum tokens for the response (None = model default).
        destination_name: Override the BTP destination name. Defaults to the
                          AICORE_DESTINATION_NAME env var or "aicore".
    """
    name = destination_name or os.environ.get(
        AICORE_DESTINATION_ENV, DEFAULT_AICORE_DESTINATION
    )

    if not os.environ.get("AICORE_BASE_URL"):
        payload = await _fetch_destination_raw(name)
        cfg = payload.get("destinationConfiguration") or {}

        base_url = (cfg.get("URL") or "").rstrip("/")
        cid = cfg.get("clientId") or ""
        csec = cfg.get("clientSecret") or ""
        token_url = cfg.get("tokenServiceURL") or ""
        resource_group = (
            cfg.get("URL.headers.AI-Resource-Group")
            or cfg.get("AI_RESOURCE_GROUP")
            or "default"
        )

        if not (base_url and cid and csec and token_url):
            raise RuntimeError(
                f"Destination '{name}' is missing one of URL / clientId / "
                f"clientSecret / tokenServiceURL. "
                f"Got keys: {sorted(cfg.keys())}"
            )

        os.environ["AICORE_BASE_URL"] = base_url
        os.environ["AICORE_AUTH_URL"] = token_url
        os.environ["AICORE_CLIENT_ID"] = cid
        os.environ["AICORE_CLIENT_SECRET"] = csec
        os.environ["AICORE_RESOURCE_GROUP"] = resource_group
        logger.info(
            "AI Core destination '%s' resolved (base=%s, group=%s)",
            name, base_url, resource_group,
        )
    else:
        logger.debug("AICORE_BASE_URL already set, skipping destination fetch")

    # Lazy import: gen_ai_hub is only available when sap-ai-sdk-gen is installed (CF runtime)
    from gen_ai_hub.proxy import set_proxy_version  # noqa: PLC0415
    from gen_ai_hub.proxy.langchain.init_models import init_llm  # noqa: PLC0415
    set_proxy_version("gen-ai-hub")

    kwargs: dict[str, Any] = {"temperature": temperature}
    if max_tokens is not None:
        kwargs["max_tokens"] = max_tokens
    return init_llm(model_name, **kwargs)
