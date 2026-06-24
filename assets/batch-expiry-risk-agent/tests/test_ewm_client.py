"""Unit tests for ewm_client.py."""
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
    from ewm_client import _first_binding
    with patch.dict(os.environ, {}, clear=True):
        assert _first_binding("destination") is None

def test_first_binding_invalid_json():
    from ewm_client import _first_binding
    with patch.dict(os.environ, {"VCAP_SERVICES": "bad"}):
        assert _first_binding("destination") is None

def test_first_binding_returns_credentials():
    from ewm_client import _first_binding
    v = json.dumps({"destination": [{"credentials": {"uri": "https://x"}}]})
    with patch.dict(os.environ, {"VCAP_SERVICES": v}):
        assert _first_binding("destination") == {"uri": "https://x"}

def test_build_url_with_slash():
    from ewm_client import EWMClient
    c = EWMClient.__new__(EWMClient)
    assert c._build_url("https://h", "/path") == "https://h/path"

def test_build_url_without_slash():
    from ewm_client import EWMClient
    c = EWMClient.__new__(EWMClient)
    assert c._build_url("https://h", "path") == "https://h/path"

def test_make_auth_basic():
    import httpx
    from ewm_client import EWMClient, EWMDestination
    c = EWMClient.__new__(EWMClient)
    dest = EWMDestination(url="https://x", auth_type="BasicAuthentication", user="u", pw="p")
    auth = c._make_auth(dest)
    assert isinstance(auth, httpx.BasicAuth)

def test_make_auth_none_for_missing_creds():
    from ewm_client import EWMClient, EWMDestination
    c = EWMClient.__new__(EWMClient)
    dest = EWMDestination(url="https://x", auth_type="BasicAuthentication", user=None, pw=None)
    assert c._make_auth(dest) is None

def test_make_auth_none_for_oauth():
    from ewm_client import EWMClient, EWMDestination
    c = EWMClient.__new__(EWMClient)
    dest = EWMDestination(url="https://x", auth_type="OAuth2ClientCredentials")
    assert c._make_auth(dest) is None

def test_user_identity_header():
    from ewm_client import EWMClient
    c = EWMClient.__new__(EWMClient)
    assert c._base_headers("ALICE").get("X-User-Identity") == "ALICE"
    assert "X-User-Identity" not in c._base_headers(None)

def test_inject_sap_client():
    from ewm_client import EWMClient, EWMDestination
    c = EWMClient.__new__(EWMClient)
    dest = EWMDestination(url="https://x", auth_type="Basic", sap_client="100")
    p = {}
    c._inject_mandatory_params(dest, p)
    assert p["sap-client"] == "100"

def test_inject_sap_client_not_overwritten():
    from ewm_client import EWMClient, EWMDestination
    c = EWMClient.__new__(EWMClient)
    dest = EWMDestination(url="https://x", auth_type="Basic", sap_client="100")
    p = {"sap-client": "200"}
    c._inject_mandatory_params(dest, p)
    assert p["sap-client"] == "200"

def test_unwrap_odata_d_envelope():
    from ewm_client import EWMClient
    c = EWMClient.__new__(EWMClient)
    body = {"d": {"results": [{"Batch": "B001"}]}}
    assert c._unwrap(body) == {"results": [{"Batch": "B001"}]}

def test_unwrap_passthrough():
    from ewm_client import EWMClient
    c = EWMClient.__new__(EWMClient)
    body = {"value": [1]}
    assert c._unwrap(body) == body

def test_ensure_format():
    from ewm_client import _ensure_format
    p = {}
    _ensure_format(p)
    assert p["$format"] == "json"

def test_ensure_format_no_override():
    from ewm_client import _ensure_format
    p = {"$format": "xml"}
    _ensure_format(p)
    assert p["$format"] == "xml"

def test_enforce_page_size_caps():
    from ewm_client import _enforce_page_size
    p = {"$top": "5000"}
    _enforce_page_size(p)
    assert p["$top"] == 1000

def test_enforce_page_size_small():
    from ewm_client import _enforce_page_size
    p = {"$top": "50"}
    _enforce_page_size(p)
    assert p["$top"] == 50

@pytest.mark.asyncio
async def test_get_error_on_4xx():
    from ewm_client import EWMClient, EWMDestination, _DestinationResolver
    dest = EWMDestination(url="https://ewm", auth_type="NoAuthentication", proxy_type="Internet")
    class _R(_DestinationResolver):
        async def resolve(self, n): return dest
        async def proxy_settings(self): return "http://p:80", {}
    client = EWMClient(resolver=_R())
    with patch("ewm_client.httpx.AsyncClient") as M:
        m = AsyncMock()
        m.__aenter__ = AsyncMock(return_value=m)
        m.__aexit__ = AsyncMock(return_value=False)
        m.get = AsyncMock(return_value=_Resp(404, {}))
        M.return_value = m
        r = await client.get("/BATCH_ROOT/Batch")
    assert r.get("error") is True
    assert r.get("status_code") == 404

@pytest.mark.asyncio
async def test_lazy_resolver_called_once():
    from ewm_client import EWMClient, EWMDestination, _DestinationResolver
    dest = EWMDestination(url="https://x", auth_type="NoAuthentication", proxy_type="Internet")
    count = [0]
    class _R(_DestinationResolver):
        async def resolve(self, n):
            count[0] += 1
            return dest
        async def proxy_settings(self): return "http://p:80", {}
    client = EWMClient(resolver=_R())
    await client.destination()
    await client.destination()
    assert count[0] == 1

@pytest.mark.asyncio
async def test_onpremise_wires_proxy():
    from ewm_client import EWMClient, EWMDestination, _DestinationResolver
    dest = EWMDestination(url="https://ewm", auth_type="NoAuthentication", proxy_type="OnPremise")
    class _R(_DestinationResolver):
        async def resolve(self, n): return dest
        async def proxy_settings(self): return "http://proxy.cf:20003", {"Proxy-Authorization": "Bearer tok"}
    client = EWMClient(resolver=_R())
    cap = {}
    class _FH:
        def __init__(self, **kw): cap.update(kw)
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, *a, **k): return _Resp(200, {"d": {"results": []}})
    with patch("ewm_client.httpx.AsyncClient", _FH):
        await client.get("/BATCH/Batch")
    assert "proxy" in cap
    assert "proxy.cf" in cap["proxy"]
