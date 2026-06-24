# Specification

> **Guidelines**: Read [guidelines.md](./guidelines.md) before executing ANY tasks below.

Check off items as completed.

## CRITICAL — Deployment Constraint

**ALL assets in this solution target SAP BTP Cloud Foundry (CF) deployment ONLY.**
- No Joule runtime. No Joule Studio runtime. No SAP AI Launchpad agent hosting.
- No Joule-specific packages, imports, or infrastructure dependencies anywhere.
- Both the Python agent and the React/CAP dashboard are deployed as standard CF applications.
- Validate this constraint at every step — reject any bootstrap output that introduces Joule runtime dependencies.

## Solution Setup

- [x] Create asset directories:
  ```
  assets/batch-expiry-risk-agent/
  assets/batch-expiry-risk-dashboard/
  ```
- [x] `solution.yaml` and `asset.yaml` files created for both assets
- [x] No Joule runtime references in any asset.yaml
- [x] `solution.yaml`, `assets/batch-expiry-risk-agent/asset.yaml`, and `assets/batch-expiry-risk-dashboard/asset.yaml` exist and are well-formed

## Asset 1 — Batch Expiry Risk Agent (Python, BTP CF)

- [x] Execute `specification/batch-expiry-risk-agent/specification.md` — ALL items completed
  - Python agent with 51 passing tests
  - Full scan pipeline: data ingestion, risk engine, action engine, report generator, report store
  - `/health`, `/run`, `/reports/*` endpoints on CF port `$PORT`
  - CF manifest: `assets/batch-expiry-risk-agent/manifest.yml`

## Asset 2 — Batch Expiry Risk Dashboard (CAP + React, BTP CF)

- [x] Execute `specification/batch-expiry-risk-dashboard/specification.md` — ALL items completed
  - CAP project with CDS schema, OData service, custom handlers
  - Report store reader (filesystem dev / BTP Object Store prod)
  - React UI (all 4 pages: Dashboard Home, Batch Detail, Exceptions, Run History)
  - 14 passing Jest tests
  - CF manifest: `assets/batch-expiry-risk-dashboard/manifest.yml`
  - Build: `npm run build` → `app/react-ui/dist/` + `gen/` folder

## Cross-Asset Compatibility Check

- [x] **Report Store contract**: agent writes `RunReport` JSON with fields: `run_id`, `timestamp`, `batch_risk_items[]`, `exceptions[]`, `total_financial_exposure`, `currency`, `status` — matching `report-store-reader.js` mapping
- [x] **Shared BTP service**: both assets bind to `batch-expiry-objectstore` via `manifest.yml` services binding
- [x] **No direct agent-to-EWM calls from dashboard**: dashboard CAP service reads only from report store — confirmed: no SAP API calls in dashboard code
- [ ] **CF routing**: agent `/run` endpoint URL documented in deployment notes (obtain after `cf push`)
- [x] **Auth alignment**: both CF apps bind to `batch-expiry-xsuaa` (same XSUAA instance)
- [ ] **Deployment order**: deploy agent first, then dashboard — document in ops runbook
- [x] **Report store JSON schema** cross-checked: `_mapReport`, `_mapItem`, `_mapException` in `report-store-reader.js` match agent's `report_generator.py` output format

## API Spec Files (Reference — Download Failed in Sandbox)

The following SAP API spec files could not be downloaded due to sandbox network restrictions.
When executing in an environment with internet access, download EDMX files from ORD IDs:

| API | ORD ID | Purpose |
|---|---|---|
| Batch Master Record | `sap.s4:apiResource:API_BATCH_SRV:v1` | Batch data, SLED, quantity, plant, bin |
| Shelf Life Data | `sap.s4:apiResource:CT_RIMS_SLVERSION_0001:v1` | SLED per material/batch |
| Warehouse Storage Bin | `sap.s4:apiResource:WAREHOUSESTORAGEBIN_0001:v1` | Bin velocity class, temperature zone |
| Sales Order | `sap.s4:apiResource:API_SALES_ORDER_SRV:v1` | Confirmed open orders per batch |
| Reservation Document | `sap.s4:apiResource:API_RESERVATION_DOCUMENT_SRV:v1` | Open reservations per batch |
| Purchasing Info Record | `sap.s4:apiResource:API_INFORECORD_PROCESS_SRV:v1` | Vendor RTV agreements |

IBP REST APIs (no ORD ID — obtain endpoint and credentials from IBP tenant admin):
- Demand Forecast REST API
- Demand Plans REST API

For MCP translation: invoke `mcp-translation-file` skill per EDMX file once downloaded.
If `mcp-translation-file` is unavailable (not in Joule Studio env): use `sap_api_client.py` HTTP adapter pattern as documented in `specification/batch-expiry-risk-agent/specification.md`.
