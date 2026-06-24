# CF Migration Summary — batch-expiry-risk-agent

**Date:** 2026-06-24  
**Runtime mode:** `dual-mode` (runs on both Cloud Foundry and Joule/Kyma from one source tree)

---

## What changed

### New files
| File | Purpose |
|------|---------|
| `app/ewm_client.py` | Async OData v2 client for EWM (OnPremise via Connectivity proxy) |
| `app/ibp_client.py` | Async REST+OAuth2 client for IBP (Internet, BTP Destination) |
| `app/aicore.py` | Lazy AI Core credential resolution via BTP Destination (`aicore`) |
| `Procfile` | `gunicorn --chdir app main:application` (flat import path) |
| `runtime.txt` | `python-3.11.x` |
| `.cfignore` | Excludes `asset.yaml`, `solution.yaml`, `mcp-mock.json` from `cf push` |
| `requirements-joule.txt` | Joule/Kyma requirements (litellm, sap-cloud-sdk, click==8.1.8) |
| `tests/test_ewm_client.py` | 18 unit tests for EWMClient |
| `tests/test_ibp_client.py` | 8 unit tests for IBPClient |

### Modified files
| File | Change |
|------|--------|
| `app/sap_api_client.py` | Sync façade over async EWM+IBP clients (preserves data_ingestion.py signatures) |
| `app/agent.py` | Lazy LLM init; dual-mode decorator fallback (`try sap_cloud_sdk / except` → CF) |
| `app/agent_executor.py` | MCP import gated on `JOULE_RUNTIME` env var |
| `app/main.py` | `JOULE_RUNTIME` gate on telemetry; `application` object for gunicorn |
| `manifest.yml` | CF deployment manifest with 4 service bindings and all env vars |
| `requirements.txt` | CF deps: `sap-ai-sdk-gen==6.6.0`, `gunicorn~=22.0`, `uvicorn[standard]~=0.30`; removed litellm/sap-cloud-sdk |
| `.coveragerc` | Removed 4 absent-file references |

---

## Backend systems
| System | Destination | Protocol | Proxy |
|--------|-------------|----------|-------|
| EWM | `EWM_ONPREM` | OData v2 + CSRF | OnPremise (Connectivity) |
| IBP | `SAP_IBP` | REST + OAuth2 ClientCredentials | Internet |
| AI Core | `aicore` | LLM via BTP Destination | Internet |

---

## Test results
- **Before migration:** 51/51 passed, 47% coverage
- **After migration:** 79/79 passed, 56% coverage

---

## Key design decisions
1. **`gen_ai_hub` lazy import** — all imports inside `init_llm_from_destination()` body; never at module level (not installed in test environments)
2. **`gunicorn --chdir app main:application`** — flat imports in `app/` require `--chdir app`; `app.main:application` would fail
3. **Sync façade** in `sap_api_client.py` — wraps async clients with `asyncio.run()`; keeps `data_ingestion.py` and all existing tests unchanged
4. **JOULE_RUNTIME gate** — set this env var to `1` to activate MCP tools and litellm paths; unset for CF/gunicorn path
5. **IBP via BTP Destination** — IBP connects through `SAP_IBP` destination (not direct env vars); configurable via `IBP_DESTINATION_NAME`

---

## Deployment (Part 2 — COMPLETE ✅)

**Deployed:** 2026-06-24  
**CF Org:** `gdh-prj-vector-hackathon-amer-dev2-m1hyrzcc`  
**CF Space:** `Dev`  
**Route:** `[REDACTED]`  
**Status:** `STARTED` — 1/1 instances running

### Services bound
| Service | Offering | Plan |
|---------|----------|------|
| `proj-vector-destination-service` | destination | lite |
| `proj-vector-connectivity-service` | connectivity | lite |
| `batch-expiry-xsuaa` | xsuaa | application |

### Smoke tests
| Endpoint | Result |
|----------|--------|
| `GET /health` | ✅ HTTP 200 `{"status":"ok"}` |
| `GET /.well-known/agent.json` | ✅ HTTP 200 name=Batch Expiry Risk Agent |
| `POST / (A2A message/send)` | ✅ HTTP 200 agent responded with greeting |

### Fixes applied during deploy
- Deleted corrupted `vendor/` directory; `google-re2` now from PyPI
- Pinned `langchain~=1.2.10` + `langgraph>=1.1.10,<1.2.0` (required by `sap-ai-sdk-gen==6.6.0`)
- Changed `REPORT_STORE_TYPE=filesystem` (objectstore not in org marketplace)
- Removed `batch-expiry-objectstore` from services list
- Created `batch-expiry-xsuaa` (xsuaa/application plan)

### Next steps
- Configure BTP Destination entries: `EWM_ONPREM`, `SAP_IBP`, `aicore` in the BTP Destination service
- Deploy dashboard: `cf push` from `assets/batch-expiry-risk-dashboard/`, set `BACKEND_URL=[REDACTED]`
