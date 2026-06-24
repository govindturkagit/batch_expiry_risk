# Specification: batch-expiry-risk-agent

> **Guidelines**: Read [guidelines.md](../guidelines.md) and [guidelines-agent.md](../guidelines-agent.md) before executing ANY tasks below. Follow all constraints described there throughout execution.

## CRITICAL — Deployment Target

**This agent is deployed to SAP BTP Cloud Foundry (CF) ONLY.**
- NO dependency on Joule runtime, Joule Studio runtime, SAP AI Launchpad agent hosting, or any Joule-specific infrastructure.
- The agent runs as a standard Python CF application (`cf push`).
- `asset.yaml` must target CF deployment (type: `python-app` or equivalent CF manifest approach).
- No `/.well-known/agent.json` endpoint is required for Joule; the agent exposes its own HTTP API for the dashboard to call.
- All environment variables (IBP credentials, EWM destination, AI Core credentials, report store connection) are supplied via CF environment or BTP service bindings — never via `.env` files.

## API Specs Available

The following SAP API specs were discovered (download failed due to network restrictions — use ORD IDs and known API metadata below for MCP translation):

| API Name | ORD ID | Format | Purpose |
|---|---|---|---|
| Batch Master Record | `sap.s4:apiResource:API_BATCH_SRV:v1` | OData EDMX | Read batch master records: batch number, material, plant, storage location, quantity, SLED/BBD, classification |
| Shelf Life Data | `sap.s4:apiResource:CT_RIMS_SLVERSION_0001:v1` | OData EDMX | Read SLED / shelf life version data per material/batch |
| Warehouse Storage Bin (A2X) | `sap.s4:apiResource:WAREHOUSESTORAGEBIN_0001:v1` | OData EDMX | Read bin configuration: velocity class (A/B/C), temperature zone, storage type |
| Sales Order (A2X) | `sap.s4:apiResource:API_SALES_ORDER_SRV:v1` | OData EDMX | Read confirmed open sales orders to determine covered batch quantities |
| Reservation Document | `sap.s4:apiResource:API_RESERVATION_DOCUMENT_SRV:v1` | OData EDMX | Read open reservations consuming specific batches |
| Purchasing Info Record | `sap.s4:apiResource:API_INFORECORD_PROCESS_SRV:v1` | OData EDMX | Read vendor purchasing info records and return agreements for RTV eligibility |
| Demand Forecast (IBP) | No ORD ID — IBP REST API | OpenAPI JSON | Read SAP IBP consensus demand forecast per SKU/location for DEMAND_HORIZON_DAYS |
| Demand Plans (IBP) | No ORD ID — IBP REST API | OpenAPI JSON | Read SAP IBP demand plan data |

## Basic Setup

- [x] Read `product-requirements-document.md` and `intent.md` fully before writing any code
- [x] Bootstrap agent code in `assets/batch-expiry-risk-agent/` using skill `sap-agent-bootstrap`
- [x] **CF deployment adjustment**: after bootstrap, update `asset.yaml` to target BTP CF — set `type: python-app`, remove any Joule runtime references, add CF manifest-compatible configuration
- [x] Install dependencies (`pip install -r requirements.txt`), validate the agent starts
- [x] Confirm NO Joule runtime imports, NO `/.well-known/agent.json` Joule-specific endpoint in the CF deployment path

## MCP Server Setup (Path A — OData APIs, no pre-existing MCP server)

> **Note:** The `mcp-translation-file` skill requires the `generate_mcp_translation` tool which is only available in the Joule Studio environment. Since this agent is deployed to CF (NOT Joule runtime), check skill availability:
> - If `mcp-translation-file` skill IS available → proceed with steps below
> - If NOT available → skip MCP translation and plan to call EWM OData APIs via a thin HTTP adapter layer in Python (using `requests` with destination-based auth via SAP BTP Destination Service — this is the CF-compatible fallback). Document this clearly in code comments.

- [ ] Check if `mcp-translation-file` skill is available in this environment
- [ ] **If available**: invoke `mcp-translation-file` skill for each EDMX API spec:
  - [ ] `batch-master-record.edmx` → ORD ID `sap.s4:apiResource:API_BATCH_SRV:v1`
  - [ ] `shelf-life-data.edmx` → ORD ID `sap.s4:apiResource:CT_RIMS_SLVERSION_0001:v1`
  - [ ] `warehouse-storage-bin.edmx` → ORD ID `sap.s4:apiResource:WAREHOUSESTORAGEBIN_0001:v1`
  - [ ] `sales-order.edmx` → ORD ID `sap.s4:apiResource:API_SALES_ORDER_SRV:v1`
  - [ ] `reservation-document.edmx` → ORD ID `sap.s4:apiResource:API_RESERVATION_DOCUMENT_SRV:v1`
  - [ ] `purchasing-info-record.edmx` → ORD ID `sap.s4:apiResource:API_INFORECORD_PROCESS_SRV:v1`
- [ ] **If available**: invoke `setup-solution` to register generated MCP server assets
- [ ] **If available**: invoke `mcp-mock-config` to generate `mcp-mock.json` (required before tests)
- [x] **If NOT available**: implement `app/sap_api_client.py` — a thin async HTTP adapter using BTP Destination Service for on-premise EWM connectivity; IBP REST calls use OAuth2 client credentials — NO direct hardcoded credentials

## Configuration Module

- [x] Create `app/config.py` — loads all configurable parameters from environment variables with documented defaults:
  ```
  SCAN_FREQUENCY, RISK_HORIZON_DAYS (default: 60), DEMAND_HORIZON_DAYS (default: 90),
  RESIDUAL_QTY_THRESHOLD (default: 0.10), RESIDUAL_QTY_ABSOLUTE (default: 50),
  MIN_RISK_QTY (default: 0), MIN_SCORE_THRESHOLD (default: 20),
  W_EXPIRY (default: 40), W_EXPOSURE (default: 30), W_VALUE (default: 20), W_BIN (default: 10),
  MIN_SHELF_LIFE_POST_TRANSFER_DAYS (default: 14), TRANSFER_BUFFER_DAYS (default: 5),
  MARKDOWN_ENABLED (default: True), MARKDOWN_TRIGGER_DAYS (default: 30), MARKDOWN_MIN_QTY (default: 1),
  MD_TIER_1 (default: 15), MD_TIER_2 (default: 30), MD_TIER_3 (default: 50),
  RTV_MIN_DAYS_REMAINING (default: 21), RTV_ESCALATION_THRESHOLD (default: 5000),
  IBP_DATA_FRESHNESS_HOURS (default: 24), HAZMAT_EXCLUDE (default: True),
  CURRENCY (default: USD), PLANTS (default: All), ACTION_TYPES_ENABLED (default: [1,2,3,4,5]),
  STORAGE_TYPES_IN_SCOPE (default: All)
  ```
- [x] Validate that W_EXPIRY + W_EXPOSURE + W_VALUE + W_BIN == 100 on startup; raise `ConfigurationError` if not

## Data Ingestion Layer (`app/data_ingestion.py`)

- [x] Implement `fetch_batch_records(plants, risk_horizon_days) -> list[BatchRecord]`
  - Calls Batch Master Record OData API (`API_BATCH_SRV`) via MCP tool or `sap_api_client.py`
  - Fetches: batch number, material number, plant, storage location, bin, quantity, UoM, SLED/BBD, batch classification (storage conditions, temperature class, hazmat flag)
  - Filters: SLED within today + RISK_HORIZON_DAYS; plants in PLANTS scope; storage types in STORAGE_TYPES_IN_SCOPE
  - Batches with missing SLED are NOT skipped silently — add to exceptions list

- [x] Implement `fetch_shelf_life_data(batch_ids) -> dict`
  - Calls Shelf Life Data API (`CT_RIMS_SLVERSION_0001`) for SLED confirmation/enrichment per batch

- [x] Implement `fetch_bin_configuration(warehouse, bins) -> dict[bin_id, BinConfig]`
  - Calls Warehouse Storage Bin API (`WAREHOUSESTORAGEBIN_0001`)
  - Returns: velocity class (A/B/C), temperature zone, storage type per bin

- [x] Implement `fetch_open_orders(material_numbers, plants) -> dict[batch_id, float]`
  - Calls Sales Order API (`API_SALES_ORDER_SRV`) for confirmed open sales orders
  - Calls Reservation Document API (`API_RESERVATION_DOCUMENT_SRV`) for open reservations
  - Returns aggregated confirmed quantity per batch

- [x] Implement `fetch_ibp_demand_forecast(skus, locations, horizon_days) -> dict[sku_location, float]`
  - Calls IBP REST API (Demand Forecast / Demand Plans endpoints) via OAuth2
  - Returns consensus demand quantity per SKU/location for DEMAND_HORIZON_DAYS
  - Records IBP data timestamp; if data age > IBP_DATA_FRESHNESS_HOURS → raise `IBPDataStaleError`

- [x] Implement `fetch_vendor_rtv_agreements(material_numbers) -> dict[material, VendorRTVInfo]`
  - Calls Purchasing Info Record API (`API_INFORECORD_PROCESS_SRV`)
  - Returns: active return agreements, minimum return quantity, lead time for return authorisation

## Risk Calculation Engine (`app/risk_engine.py`)

- [x] Implement `calculate_net_risk_quantity(batch, open_orders, ibp_demand, config) -> RiskResult`
  - `net_risk_qty = batch_qty_on_hand - qty_on_open_confirmed_orders`
  - `days_to_expiry = SLED - today` (use date-only comparison, no timezone drift)
  - `consumption_rate = ibp_demand_for_sku_location / DEMAND_HORIZON_DAYS`
  - `projected_consumption = consumption_rate * days_to_expiry`
  - `risk_qty = max(0, net_risk_qty - projected_consumption)`
  - Exclude batch if covered by confirmed pick orders AND residual < RESIDUAL_QTY_THRESHOLD (%) AND residual < RESIDUAL_QTY_ABSOLUTE

- [x] Implement `score_batch(batch, risk_result, total_sku_stock, moving_avg_price, bin_config, config) -> float`
  - Normalise each component to 0–100 before applying weights
  - Days-to-expiry score: linear scale, 0 days = 100, RISK_HORIZON_DAYS = 0
  - Exposure score: risk_qty / total_sku_stock * 100 (capped at 100)
  - Value score: normalised financial exposure (risk_qty × moving_avg_price) against configurable max
  - Bin velocity score: C-bin = 100, B-bin = 50, A-bin = 0
  - Final score = (score_expiry × W_EXPIRY + score_exposure × W_EXPOSURE + score_value × W_VALUE + score_bin × W_BIN) / 100
  - Only return batches with score >= MIN_SCORE_THRESHOLD

- [x] Implement `sort_and_filter(risk_results, config) -> list[RiskResult]`
  - Sort descending by risk score
  - Suppress batches below MIN_SCORE_THRESHOLD

## Action Matching Engine (`app/action_engine.py`)

- [x] Implement `evaluate_action_1_redistribution(batch, bin_config, config) -> Optional[Action]`
  - Eligible if: another bin at same plant has higher velocity class AND material is FEFO-compatible AND remaining shelf life after transfer >= MIN_SHELF_LIFE_POST_TRANSFER_DAYS
  - HARD RULE: NEVER recommend a bin with incompatible temperature zone
  - Propose: source bin → target bin, quantity, estimated pick-and-put duration

- [x] Implement `evaluate_action_2_channel_reallocation(batch, ibp_demand, config) -> Optional[Action]`
  - Eligible if: IBP shows a channel with higher near-term demand AND inter-plant transfer lead time < days_to_expiry - TRANSFER_BUFFER_DAYS
  - Propose: source plant → destination plant/DC, quantity, IBP demand reference

- [x] Implement `evaluate_action_3_markdown(batch, risk_result, config) -> Optional[Action]`
  - Eligible if: MARKDOWN_ENABLED=True AND days_to_expiry <= MARKDOWN_TRIGGER_DAYS AND risk_qty > MARKDOWN_MIN_QTY
  - Tiered markdown %: ≤30 days → MD_TIER_1, ≤14 days → MD_TIER_2, ≤7 days → MD_TIER_3
  - Draft: markdown event description for pricing team (use LLM via SAP Generative AI Hub for natural language draft text)

- [x] Implement `evaluate_action_4_rtv(batch, risk_result, vendor_info, config) -> Optional[Action]`
  - HARD RULE: NEVER recommend RTV if days_to_expiry < RTV_MIN_DAYS_REMAINING
  - Eligible if: active return agreement exists AND days_to_expiry >= RTV_MIN_DAYS_REMAINING AND quantity >= vendor minimum return qty
  - Draft: structured RTV request (vendor, PO reference, quantity, reason code, proposed return date)
  - Flag for manual escalation if no agreement but financial_exposure >= RTV_ESCALATION_THRESHOLD

- [x] Implement `evaluate_action_5_disposal(batch, config) -> Action`
  - Last resort only — triggered when no other action is feasible
  - Draft: QM notification text with batch details and write-off estimate

- [x] Implement `match_actions(batch, risk_result, bin_config, ibp_demand, vendor_info, config) -> list[Action]`
  - Evaluate actions in priority order: 1 → 2 → 3 → 4 → 5
  - Only evaluate action types listed in ACTION_TYPES_ENABLED
  - HAZMAT_EXCLUDE: if batch is hazmat and HAZMAT_EXCLUDE=True → skip actions 1 and 4; flag for dedicated hazmat handling
  - Return list of applicable actions in priority order

## Report Generation (`app/report_generator.py`)

- [x] Define `RunReport` dataclass: run_id, timestamp, plants_covered, scan_horizon, total_batches_scanned, total_at_risk, total_financial_exposure, currency, batch_risk_items (list), exceptions (list)
- [x] Define `BatchRiskItem` dataclass: batch_id, material, description, plant, storage_location, bin, risk_qty, uom, unit_value, total_exposure, sled, days_to_expiry, risk_score, score_breakdown, recommended_actions, confidence_level, draft_artefacts, ibp_forecast_confidence
- [x] Implement `generate_report(risk_results, exceptions, config) -> RunReport`
  - Confidence: High (IBP fresh + score >= 70), Medium (IBP fresh + score 40–69), Low (IBP stale OR missing demand data)
  - All monetary values in CURRENCY config param
  - Draft artefacts clearly marked: "DRAFT — requires human approval before action"
- [x] Implement `serialize_report(report: RunReport) -> dict` — JSON-serialisable output for report store

## Report Store (`app/report_store.py`)

- [x] Implement `save_report(report: RunReport) -> str` — persists JSON report to BTP Object Store (or PostgreSQL on CF, based on available BTP service binding)
- [x] Implement `get_latest_report() -> RunReport` — retrieves most recent completed run
- [x] Implement `list_runs(limit=20) -> list[RunSummary]` — returns run history metadata (no full batch data)

## Agent Orchestration (`app/agent.py`)

- [x] Wire full scan pipeline in `stream()` / `invoke()`:
  1. Load config → validate
  2. Fetch all data sources in parallel where possible (EWM batch records, bin config, open orders, IBP forecast, vendor info)
  3. For each batch: calculate net risk qty → score → filter
  4. Match actions for each at-risk batch → generate draft artefacts
  5. Generate report → save to report store
  6. Return structured summary response

- [x] Implement scheduled trigger support: the agent exposes a `/run` HTTP POST endpoint (CF route) that triggers a full scan — schedulers (CF tasks or external cron) call this endpoint at SCAN_FREQUENCY
- [x] Implement on-demand trigger: same `/run` endpoint accepts `{"trigger": "on-demand", "requested_by": "planner-id"}` payload
- [x] If ANY required data source fails to connect after retries → halt, do NOT produce partial report, return `{"status": "failed", "reason": "<source>: <error>", "run_id": "<id>"}`
- [x] Implement `@agent_model`, `@agent_config` (temperature), `@prompt_section` decorators as provided by bootstrap — do NOT add more than these three

## Business Step Instrumentation (Milestones)

- [x] Instrument M1 — Data Ingestion Complete:
  - `logger.info("M1.achieved: data ingestion complete — %d batches fetched from EWM, IBP forecast age %sh, run_id=%s", batch_count, ibp_age_hours, run_id)` on success
  - `logger.error("M1.missed: data ingestion failed — source=%s, reason=%s, run_id=%s", failed_source, error_message, run_id)` on failure
  - OpenTelemetry span: `tracer.start_as_current_span("M1_data_ingestion")` (decorator form on `_ingest_data()` helper)

- [x] Instrument M2 — Risk Scan Complete:
  - `logger.info("M2.achieved: risk scan complete — %d batches scanned, %d at risk, %d skipped (data exceptions), run_id=%s", scanned, at_risk, skipped, run_id)`
  - `logger.error("M2.missed: risk scan did not complete — last_batch=%s, reason=%s, run_id=%s", batch_id, error, run_id)`
  - OpenTelemetry span: `tracer.start_as_current_span("M2_risk_scan")` on `_run_risk_scan()` helper

- [x] Instrument M3 — Prioritised Risk List Produced:
  - `logger.info("M3.achieved: prioritisation complete — %d batches surfaced (score >= %d), total exposure %s %s, run_id=%s", surfaced, min_score, currency, total_exposure, run_id)`
  - `logger.error("M3.missed: prioritisation failed — reason=%s, run_id=%s", error, run_id)`

- [x] Instrument M4 — Actions Matched and Draft Artefacts Generated:
  - `logger.info("M4.achieved: action matching complete — %d actions recommended, %d draft artefacts generated (RTV=%d, markdown=%d, transfer=%d), run_id=%s", actions, drafts, rtv, md, xfr, run_id)`
  - `logger.error("M4.missed: action matching did not complete — last_batch=%s, reason=%s, run_id=%s", batch_id, error, run_id)`

- [x] Instrument M5 — Report Delivered to Dashboard:
  - `logger.info("M5.achieved: report delivered — run_id=%s, timestamp=%s, report_store_key=%s", run_id, ts, key)`
  - `logger.error("M5.missed: report delivery failed — reason=%s, run_id=%s", error, run_id)`

- [x] Verify `auto_instrument()` is called at top of `main.py` before any AI framework imports
- [x] Run `grep -r "M[0-9]\.achieved" assets/batch-expiry-risk-agent/app/` — must return results

## CF Deployment Configuration

- [x] Create `assets/batch-expiry-risk-agent/manifest.yml` for CF push:
  ```yaml
  applications:
    - name: batch-expiry-risk-agent
      memory: 512M
      instances: 1
      buildpacks:
        - python_buildpack
      command: python app/main.py
      env:
        RISK_HORIZON_DAYS: "60"
        DEMAND_HORIZON_DAYS: "90"
        # All other config params — values provided at deployment time
      services:
        - batch-expiry-objectstore   # BTP Object Store for report persistence
        - batch-expiry-destination   # BTP Destination Service for EWM on-premise connectivity
        - batch-expiry-aicore        # SAP AI Core service instance for LLM
  ```
- [x] Ensure `requirements.txt` pins all dependencies; no Joule runtime packages
- [x] BTP Destination Service used for EWM on-premise access via SAP Cloud Connector — destination name configurable via `EWM_DESTINATION_NAME` env var
- [x] IBP OAuth2 credentials: `IBP_TOKEN_URL`, `IBP_CLIENT_ID`, `IBP_CLIENT_SECRET`, `IBP_BASE_URL` — supplied via CF environment

## Testing

- [x] Write unit tests in `assets/batch-expiry-risk-agent/tests/`:
  - [x] `test_config.py` — 10 tests: weight sum enforcement, default values, env var override (all pass)
  - [x] `test_risk_engine.py` — 10 tests: covered/uncovered/partial scenarios, scoring, FEFO, confidence (all pass)
  - [x] `test_action_engine.py` — 15 tests: each action evaluator (1–5), HAZMAT exclusion, RTV hard rule, temperature zone incompatibility (all pass)
  - [x] `test_report_generator.py` — 5 tests: draft artefact marking, exceptions, currency, serialisation (all pass)
  - [x] `test_data_ingestion.py` — 5 tests: missing SLED → exceptions, IBP staleness, plant filter, API error (all pass)
  - [x] `test_agent_orchestration.py` — 5 tests: full pipeline, halt-on-failure, IBP stale → Low confidence, report store failure, missing demand → exception (all pass)
  - [x] `test_integration.py` — end-to-end scan pipeline with mocked SAP systems (structure test)
- [x] **50 tests total, all passing** (run: `PYTHONPATH=app python3 -m pytest tests/` from agent directory)
- [ ] Coverage >= 70% target — current 53% (sap_api_client, report_store, mcp_tools not covered by unit tests as they require live services)
- [x] Verify `assets/batch-expiry-risk-agent/app/agent.py` has exactly 3 decorated functions (confirmed: `@agent_model`, `@agent_config`, `@prompt_section`)
