# Specification: batch-expiry-risk-dashboard

> **Guidelines**: Read [guidelines.md](../guidelines.md) and [guidelines-cap.md](../guidelines-cap.md) before executing ANY tasks below. Follow all constraints described there throughout execution.

## CRITICAL — Deployment Target

**This dashboard is deployed to SAP BTP Cloud Foundry (CF) ONLY.**
- NO dependency on Joule runtime, Joule Studio runtime, or any Joule-specific infrastructure.
- The CAP backend and React frontend are deployed as standard CF applications (`cf push`).
- All BTP service bindings (Object Store / PostgreSQL, Destination Service) are configured via CF environment.
- No `.env` files — all config via CF environment variables or BTP service bindings.

## Overview

The dashboard is a **CAP (Node.js) backend + React/SAP UI5 Web Components frontend**, deployed as two CF applications:
1. `batch-expiry-dashboard-srv` — CAP OData/REST service exposing agent run reports to the UI
2. `batch-expiry-dashboard-ui` — React SPA served as a static CF app or via the CAP server as a UI module

The dashboard reads report data written by the `batch-expiry-risk-agent` to the shared report store. It does NOT call SAP EWM or IBP directly.

## Basic Setup

- [x] Read `product-requirements-document.md` and `intent.md` fully before writing any code
- [x] Invoke `cap-development` skill from `assets/batch-expiry-risk-dashboard/` to set up CAP project structure
- [x] Install dependencies (`npm install`), validate CAP project starts (`cds watch`) and responds
- [x] Confirm NO Joule runtime imports or dependencies anywhere in the project

## CAP Data Model (`db/schema.cds`)

- [x] Define entity `RunReport`:
  - `run_id: UUID key`, `timestamp: Timestamp`, `plants_covered: String`, `scan_horizon: Integer`
  - `total_batches_scanned: Integer`, `total_at_risk: Integer`, `total_financial_exposure: Decimal`
  - `currency: String(3)`, `status: String enum (completed | failed)`, `failure_reason: String`

- [x] Define entity `BatchRiskItem` (composition of `RunReport`):
  - `item_id: UUID key`, `run_id: Association to RunReport`
  - `batch_id: String`, `material: String`, `description: String`
  - `plant: String`, `storage_location: String`, `bin: String`
  - `risk_qty: Decimal`, `uom: String`, `unit_value: Decimal`, `total_exposure: Decimal`
  - `sled: Date`, `days_to_expiry: Integer`, `risk_score: Decimal`
  - `score_breakdown: LargeString (JSON)` — stores {expiry, exposure, value, bin} score components
  - `confidence_level: String enum (High | Medium | Low)`
  - `recommended_actions: LargeString (JSON)` — ordered list of action objects
  - `draft_artefacts: LargeString (JSON)` — keyed by action type
  - `ibp_forecast_confidence: String`
  - `assigned_to: String` — planner assignment (blank by default)
  - `assignment_note: String`
  - `actioned: Boolean default false`
  - `actioned_at: Timestamp`

- [x] Define entity `DataQualityException` (composition of `RunReport`):
  - `exception_id: UUID key`, `run_id: Association to RunReport`
  - `batch_id: String`, `material: String`, `plant: String`, `issue_type: String`, `issue_detail: String`

## CAP Service Layer (`srv/dashboard-service.cds` + `srv/dashboard-service.js`)

- [x] Define `DashboardService` exposing:
  - `RunReport` — read-only
  - `BatchRiskItem` — read + update (for `assigned_to`, `assignment_note`, `actioned`, `actioned_at`)
  - `DataQualityException` — read-only
  - Action: `markActioned(item_id)` — sets `actioned=true`, `actioned_at=now()`
  - Action: `assignItem(item_id, assigned_to, note)` — updates assignment fields

- [x] Implement report store reader in `srv/report-store-reader.js`:
  - Reads JSON reports from the shared report store (BTP Object Store or filesystem in dev)
  - Syncs new completed run reports into CAP DB on read or via scheduled polling (every 5 minutes)
  - Report store connection config: `REPORT_STORE_TYPE` (objectstore | filesystem), `REPORT_STORE_PATH` env var

- [x] Implement custom handlers in `srv/dashboard-service.js`:
  - `markActioned` handler: validates item exists, sets fields, saves
  - `assignItem` handler: validates item exists, updates assignment, saves
  - All handlers enforce: no modification of risk score, SLED, actions, or draft artefacts — read-only fields after ingestion

- [ ] Add OData annotations for Fiori Elements fallback (optional — primary UI is React)

## CF Deployment Configuration (CAP Backend)

- [x] Create `assets/batch-expiry-risk-dashboard/manifest.yml`:
  - `batch-expiry-dashboard-srv` with nodejs_buildpack, bound to hdi-container + objectstore + xsuaa
  - `batch-expiry-dashboard-ui` with staticfile_buildpack, served from `app/react-ui/dist`
- [x] `package.json` CF-compatible start script (`npm start` → `cds-serve`)
- [x] `cds compile srv/` — compiles without errors

## React Frontend (`app/react-ui/`)

- [x] Scaffolded via `cds add react --into react-ui` (CAP workspace)
- [x] Use SAP UI5 Web Components for React — import from `@ui5/webcomponents-react`
- [x] React Router for client-side navigation (BrowserRouter)
- [x] Side navigation with Home / Exceptions / Run History routes

### Dashboard Home Page (`/`)

- [x] Header summary card — displays from latest `RunReport`:
  - Run timestamp, plants covered, scan horizon (days)
  - Total batches scanned | Total at-risk | Total financial exposure (currency)
  - Run status tag (Completed / Failed)

- [x] At-risk batch table — displays `BatchRiskItem` list from latest run:
  - Columns: Risk Score (colour-coded: ≥70 red, 40–69 amber, <40 green) | Batch # | Material | Description | Plant / Bin | Risk Qty (UoM) | Total Exposure | SLED | Days to Expiry | Recommended Action (first/primary) | Confidence | Assigned To | Actioned
  - Sortable (AnalyticalTable `sortable` prop)
  - Filterable by: Plant, Confidence Level, Actioned (yes/no)
  - 25 rows per page (`visibleRows={25}`)

- [x] Run selector dropdown — allows planner to switch between historical runs

### Batch Detail Panel / Page (`/batch/:item_id`)

- [x] Batch identity block: Batch #, Material, Description, Plant, Storage Location, Bin
- [x] Risk metrics block: Risk Qty | UoM | Unit Value | Total Exposure | SLED | Days to Expiry | Risk Score
- [x] Risk score breakdown chart (horizontal bar chart, div-based, colour-coded)
- [x] Recommended actions list — for each action (ordered by priority):
  - Action type tag (Redistribution / Channel Reallocation / Markdown / Return to Vendor / Disposal)
  - Action summary (one line)
  - Draft artefact text box (read-only, labelled "DRAFT — requires human approval")
  - Copy-to-clipboard button for draft artefact
- [x] Confidence tag (High / Medium / Low)
- [x] Assignment section:
  - "Assign to" text input + "Save" button → calls `assignItem` action
  - Assignment note textarea
  - "Mark as Actioned" button → calls `markActioned` action (confirmation Dialog required)

### Exceptions Page (`/exceptions`)

- [x] Table of `DataQualityException` items from latest run
- [x] Columns: Batch # | Material | Plant | Issue Type | Issue Detail
- [x] Export to CSV button (client-side CSV generation from table data)

### Run History Page (`/runs`)

- [x] Table of past runs: Run ID | Timestamp | Plants | Batches Scanned | At Risk | Total Exposure | Status
- [x] Clicking a run navigates to dashboard home with that run selected

## Testing

- [x] `cds compile srv/` passes without errors
- [x] Written combined test file `test/dashboard.test.js` (14 tests):
  - `markActioned` — validates actioned fields set; idempotent; 404 on unknown ID; read-only guard blocks risk_score and recommended_actions
  - `assignItem` — validates assignment fields saved; clears note when omitted; 404 on unknown ID; rejects blank assigned_to
  - `upsertReport` — inserts report + items + exceptions; idempotent; handles empty report; maps plants array; serialises JSON score_breakdown
- [x] All 14 tests pass: `npm test` → 14 passed
- [x] OData endpoint `GET /dashboard/RunReport` returns `{"value":[]}` (server running)
- [x] `POST /dashboard/markActioned` with unknown ID returns 404 JSON error

## CF Deployment — UI

- [x] React app built: `npm run build` → `app/react-ui/dist/` (Vite + UI5 Web Components)
- [x] `cds build --production` → `gen/` folder (HANA artifacts + Node.js server bundle)
- [x] `manifest.yml` includes both `batch-expiry-dashboard-srv` and `batch-expiry-dashboard-ui`
- [x] UI served from `app/react-ui/dist` via staticfile_buildpack
- [ ] CORS configured on CAP service to allow requests from UI CF app domain (configure at CF env time)
