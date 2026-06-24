"""Unit tests for ibp_client.py."""
import json, os, sys
from unittest.mock import AsyncMock, patch
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

class _Resp:
    def __init__(self, code=200, body=None, headers=None):
        self.status_code = code
        self._b = body or {}
        self.headers = headers or {}
        self.text = json.dumps(body or {})
    def json(self): return self._b
    def raise_for_status(self):
        if self.status_code >= 400: raise Exception(f"HTTP {self.status_code}")

def test_first_binding_no_vcap():
    from ibp_client import _first_binding
    with patch.dict(os.environ, {}, clear=True):
        assert _first_binding("destination") is None

def test_build_url_ibp():
    from ibp_client import IBPClient
    c = IBPClient.__new__(IBPClient)
    assert c._build_url("https://ibp.cloud", "/demand-forecasts") == "https://ibp.cloud/demand-forecasts"
    assert c._build_url("https://ibp.cloud", "demand-forecasts") == "https://ibp.cloud/demand-forecasts"

def test_base_headers_user_identity():
    from ibp_client import IBPClient
    c = IBPClient.__new__(IBPClient)
    h = c._base_headers("BOB")
    assert h.get("X-User-Identity") == "BOB"
    assert "X-User-Identity" not in c._base_headers(None)

@pytest.mark.asyncio
async def test_get_returns_error_on_4xx():
    from ibp_client import IBPClient, IBPDestination, _IBPDestinationResolver
    dest = IBPDestination(
        url="https://ibp", auth_type="OAuth2ClientCredentials",
        token_service_url="https://t", client_id="cid", client_sec="sec",
    )
    class _R(_IBPDestinationResolver):
        async def resolve(self, n): return dest
        async def ibp_bearer_token(self, d): return "tok"
    client = IBPClient(resolver=_R())
    with patch("ibp_client.httpx.AsyncClient") as M:
        m = AsyncMock()
        m.__aenter__ = AsyncMock(return_value=m)
        m.__aexit__ = AsyncMock(return_value=False)
        m.get = AsyncMock(return_value=_Resp(401, {}))
        M.return_value = m
        r = await client.get("/demand-forecasts")
    assert r.get("error") is True
    assert r.get("status_code") == 401

@pytest.mark.asyncio
async def test_lazy_resolver_called_once_ibp():
    from ibp_client import IBPClient, IBPDestination, _IBPDestinationResolver
    dest = IBPDestination(
        url="https://ibp", auth_type="OAuth2ClientCredentials",
        token_service_url="https://t", client_id="cid", client_sec="sec",
    )
    count = [0]
    class _R(_IBPDestinationResolver):
        async def resolve(self, n):
            count[0] += 1
            return dest
        async def ibp_bearer_token(self, d): return "tok"
    client = IBPClient(resolver=_R())
    await client.destination()
    await client.destination()
    assert count[0] == 1

@pytest.mark.asyncio
async def test_get_injects_bearer_token():
    from ibp_client import IBPClient, IBPDestination, _IBPDestinationResolver
    dest = IBPDestination(
        url="https://ibp", auth_type="OAuth2ClientCredentials",
        token_service_url="https://t", client_id="cid", client_sec="sec",
    )
    class _R(_IBPDestinationResolver):
        async def resolve(self, n): return dest
        async def ibp_bearer_token(self, d): return "my-bearer-token"
    client = IBPClient(resolver=_R())
    captured_headers = {}
    class _FH:
        def __init__(self, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, url, headers=None, params=None):
            captured_headers.update(headers or {})
            return _Resp(200, {"value": []})
    with patch("ibp_client.httpx.AsyncClient", _FH):
        await client.get("/demand-forecasts")
    assert "Bearer my-bearer-token" in captured_headers.get("Authorization", "")

@pytest.mark.asyncio
async def test_get_handles_non_json_200():
    from ibp_client import IBPClient, IBPDestination, _IBPDestinationResolver
    dest = IBPDestination(
        url="https://ibp", auth_type="OAuth2ClientCredentials",
        token_service_url="https://t", client_id="cid", client_sec="sec",
    )
    class _R(_IBPDestinationResolver):
        async def resolve(self, n): return dest
        async def ibp_bearer_token(self, d): return "tok"
    client = IBPClient(resolver=_R())
    class _BadJSON:
        status_code = 200
        text = "not-json"
        headers = {}
        def json(self): raise ValueError("not json")
    class _FH:
        def __init__(self, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, *a, **k): return _BadJSON()
    with patch("ibp_client.httpx.AsyncClient", _FH):
        r = await client.get("/demand-forecasts")
    assert r.get("error") is True

@pytest.mark.asyncio
async def test_missing_token_raises_on_bearer():
    from ibp_client import IBPClient, IBPDestination, _IBPDestinationResolver
    dest = IBPDestination(
        url="https://ibp", auth_type="OAuth2ClientCredentials",
        token_service_url=None, client_id=None, client_sec=None,
    )
    class _R(_IBPDestinationResolver):
        async def resolve(self, n): return dest
    client = IBPClient(resolver=_R())
    with pytest.raises(RuntimeError, match="missing"):
        await client.get("/demand-forecasts")
