# Product Requirements Document (PRD)

**Title:** Batch Expiry Risk Management Agent  
**Date:** 2026-06-24  
**Owner:** Supply Chain / Warehouse Operations  
**Solution Category:** AI Agent, BTP Extension

---

## Product Purpose & Value Proposition

**Elevator Pitch:**  
Inventory write-offs from expired batches are a preventable cost. This agent scans SAP EWM batch records daily, combines them with IBP demand forecasts, and delivers a ranked, actionable risk report to planners through a web dashboard — before the expiry window closes.

**Business Need:**  
Planners and warehouse managers currently have no automated, proactive mechanism to detect batches approaching their shelf life expiry date (SLED) before write-off becomes inevitable. Manual reviews are infrequent, rely on incomplete data, and miss the window for corrective action such as bin redistribution, channel reallocation, markdown promotions, or vendor returns. The result is avoidable inventory write-offs and missed recovery value.

**Expected Value:**
- Reduction in inventory write-off costs by proactively identifying and actioning at-risk batches
- Faster response time for planners — ranked risk list replaces manual triage
- Improved recovery rate through timely markdown, RTV, and redistribution recommendations
- Consistent application of configurable business rules across all plants in scope

**Product Objectives (Prioritised):**
1. Identify all at-risk batches (SLED within configurable horizon) with accurate net risk quantities, combining live EWM stock data and IBP demand forecasts
2. Deliver a prioritised, scored risk report to planners via a web dashboard after every scheduled or on-demand run
3. Surface concrete, draft-ready recommended actions (redistribution, channel reallocation, markdown, RTV, disposal) for each at-risk batch
4. Ensure the agent is a recommendation engine only — no SAP documents created or posted without human approval

---

## User Profiles & Personas

### Primary Persona: Marcus — Warehouse Manager

Marcus is a 44-year-old warehouse manager responsible for two distribution centres. He oversees inbound and outbound operations, batch-managed inventory, and is ultimately accountable for stock accuracy and write-off costs. He reviews inventory ageing reports weekly but finds them backward-looking and too late to act on. He is comfortable with SAP EWM but does not work in IBP. He needs a single, clear view of which batches are at risk this week and what to do about them — without having to cross-reference multiple systems.

**Pain points:** Discovers expiring batches too late; no consolidated view across bins and storage locations; cannot easily see whether demand will absorb the stock before expiry.

### Secondary Persona: Priya — Supply Chain / Inventory Planner

Priya is a 36-year-old supply chain planner who owns the consensus demand forecast in IBP and monitors inventory levels across plants. She is data-literate and comfortable with both IBP and S/4HANA. She wants to act on forecast-vs-stock imbalances early — especially for promotional or seasonal SKUs — but currently has no automated alert when a batch is at risk. She also coordinates channel reallocation and inter-plant transfers.

**Pain points:** No proactive signal linking IBP forecast shortfalls to specific expiring batches; manual effort to identify redistribution or transfer opportunities; markdown and RTV decisions are reactive.

### Other User Types

- **Pricing / Promotions Team** — receives markdown event draft proposals from the agent for review and activation
- **Procurement / Vendor Management** — receives draft RTV requests for vendor negotiation and submission
- **Quality Management Specialist** — receives disposal / QM hold recommendations for at-risk batches with no feasible recovery action

---

## User Goals & Tasks

### For Marcus (Warehouse Manager):

**Goals:**
- Know every morning which batches are at risk of expiry and what action is recommended
- Assign follow-up items to the right team members directly from the dashboard
- Avoid surprise write-offs at month-end

**Key Tasks:**
- Log in to the dashboard after the daily agent run
- Review the ranked risk list; filter by plant, storage location, or action type
- Open a batch detail view to see the recommended action and draft artefact
- Assign the item to a colleague or mark it as actioned

### For Priya (Supply Chain Planner):

**Goals:**
- Identify batches where IBP forecast will not absorb stock before expiry
- Trigger channel reallocation or inter-plant transfer proposals early enough to execute
- Monitor overall financial exposure from at-risk inventory

**Key Tasks:**
- Review batches flagged for channel reallocation or redistribution
- Validate IBP demand reference cited in the agent's recommendation
- Approve or escalate the transfer proposal to the logistics team

---

## Product Principles

1. **Human-in-the-loop by design:** The agent proposes; humans approve. No SAP document is created, posted, or confirmed by the agent under any circumstance.
2. **Actionable over exhaustive:** Surface only batches above the minimum score threshold. Suppress noise. Every item in the report must have a clear next action.
3. **Data freshness is non-negotiable:** If EWM or IBP data cannot be fetched fresh, the agent halts and reports the failure clearly — it does not produce a partial or stale report silently.
4. **Configurable by design:** All thresholds, weights, action types, and scope parameters are externalised so the agent can be reused across plants, industries, and business policies without code changes.
5. **Compatible with existing SAP workflows:** Draft artefacts (RTV requests, markdown event descriptions, transfer proposals) use SAP-standard fields and reference existing master data so that human operators can act on them immediately in their normal SAP screens.

---

## Business Context

**Current State:**  
Batch expiry monitoring is performed manually or via periodic reports in SAP EWM and S/4HANA. There is no automated link between EWM batch SLED data and IBP demand forecasts. Planners discover at-risk batches reactively, often within days of expiry when redistribution or vendor return is no longer feasible. Write-offs are recorded at month-end with limited opportunity for post-hoc recovery.

**Strategic Alignment:**  
Reduces working capital loss, supports sustainability goals (waste reduction), and improves supply chain responsiveness by shifting from reactive to proactive inventory risk management.

**Success Criteria:**
- Agent runs successfully on schedule with zero silent failures
- All batches within the risk horizon are scanned and scored on each run
- Planners can access the dashboard and act on recommendations within the same business day as the agent run
- Draft artefacts (RTV, markdown, transfer) are complete and actionable without further data lookup by the planner
- Data quality exceptions are flagged and routed for master data correction

---

## Goals and Non-Goals

### Goals (In Scope)

- Daily (and on-demand) scanning of all batches with SLED within the configurable risk horizon, across all configured plants
- Net risk quantity calculation per batch using live EWM stock and IBP consensus demand forecast
- Risk scoring (weighted formula) and prioritised ranking, suppressing batches below minimum score threshold
- Recommendation of up to 5 action types per batch in priority order (redistribution → channel reallocation → markdown → RTV → disposal)
- Generation of draft artefacts: RTV request, markdown event description, transfer order proposal
- Web dashboard for planners and warehouse managers to review, filter, and assign at-risk batches
- Data quality exception reporting for batches with missing SLED, missing demand data, or classification issues
- Configurable parameters covering all thresholds, weights, horizons, action types, and scope

### Non-Goals (Out of Scope)

- Creating, posting, or confirming any SAP document (transfer order, delivery, purchase order, QM notification)
- Replacing or modifying IBP demand planning processes
- Providing a mobile application (dashboard is browser-based only)
- Covering hazmat batches under standard redistribution or RTV flows (these are flagged separately)
- Real-time (sub-minute) scanning — daily scheduled runs with on-demand trigger are sufficient
- Integration with non-SAP WMS or ERP systems

---

## Requirements

### Must-Have Requirements

**REQ-01: Batch Risk Scan**

- **Problem to Solve:** Planners have no automated way to identify all batches approaching SLED across all plants and bins.
- **User Story:** As a warehouse manager, I need the agent to scan all batch records within the configured risk horizon every day so that I never miss an at-risk batch.
- **Acceptance Criteria:**
  - Given a scheduled or on-demand trigger, the agent fetches all batches from EWM with SLED within RISK_HORIZON_DAYS
  - Batches fully covered by confirmed pick orders (within RESIDUAL_QTY_THRESHOLD) are excluded
  - Batches with missing SLED are not silently skipped — they are logged in the exception list
- **Maps to Objective:** 1
- **Priority Rank:** 1

**REQ-02: Net Risk Quantity Calculation**

- **Problem to Solve:** Planners cannot easily determine how much of a batch's quantity is genuinely at risk after accounting for existing demand and open orders.
- **User Story:** As a supply chain planner, I need the agent to calculate the net risk quantity per batch using live IBP forecast data so that I focus only on genuine exposure.
- **Acceptance Criteria:**
  - Given batch quantity, confirmed order quantities, and IBP consensus demand for the SKU/location, the agent computes: net_risk_qty = batch_qty − confirmed_orders; projected_consumption = (IBP demand / DEMAND_HORIZON_DAYS) × days_to_expiry; risk_qty = max(0, net_risk_qty − projected_consumption)
  - If IBP data is older than IBP_DATA_FRESHNESS_HOURS, the agent halts, flags the staleness prominently, and downgrades all confidence ratings to Low
- **Maps to Objective:** 1
- **Priority Rank:** 2

**REQ-03: Risk Scoring and Prioritisation**

- **Problem to Solve:** Planners need to know which batches to act on first; a flat list is not actionable.
- **User Story:** As a warehouse manager, I need batches ranked by a meaningful risk score so that I focus my limited time on the highest-exposure items.
- **Acceptance Criteria:**
  - Each batch receives a risk score (1–100) computed from configurable weights: days to expiry (W_EXPIRY), risk qty as % of total SKU stock (W_EXPOSURE), financial exposure (W_VALUE), and bin velocity class (W_BIN)
  - Output is sorted descending by score; batches below MIN_SCORE_THRESHOLD are suppressed
- **Maps to Objective:** 2
- **Priority Rank:** 3

**REQ-04: Action Matching and Draft Artefact Generation**

- **Problem to Solve:** Planners know a batch is at risk but must manually determine and document what to do — a time-consuming and inconsistent process.
- **User Story:** As a planner, I need the agent to recommend the best available action for each at-risk batch and produce a draft artefact I can act on immediately so that I can respond without additional research.
- **Acceptance Criteria:**
  - For each at-risk batch, the agent evaluates all enabled action types in priority order: redistribution, channel reallocation, markdown, RTV, disposal
  - Eligibility rules are enforced strictly (temperature compatibility, shelf life post-transfer, RTV minimum days remaining, etc.)
  - Draft artefacts are generated for applicable actions: structured RTV request text, markdown event description, transfer proposal — all clearly marked as DRAFT, requires human approval
  - HAZMAT_EXCLUDE flag suppresses redistribution and RTV for hazmat batches and routes them to a dedicated flag
- **Maps to Objective:** 3
- **Priority Rank:** 4

**REQ-05: Web Dashboard for Planners**

- **Problem to Solve:** Planners currently have no consolidated, interactive view of at-risk batches and recommended actions — they work from static reports or manual queries.
- **User Story:** As a warehouse manager or planner, I need a web dashboard where I can see all at-risk batches from the latest agent run, filter them, drill into details, and assign items so that I can manage the workload efficiently.
- **Acceptance Criteria:**
  - Dashboard displays the summary header (run timestamp, plants covered, total batches scanned, total at-risk, total financial exposure)
  - Per-batch list is sortable and filterable by plant, action type, risk score, days to expiry
  - Detail view shows all batch fields, risk score breakdown, recommended actions in priority order, and full draft artefact text
  - Planner can assign an item to a team member (name/role free text) and mark it as actioned
  - Dashboard is accessible via browser, deployed on SAP BTP, built with React and SAP UI5 Web Components
- **Maps to Objective:** 2
- **Priority Rank:** 5

**REQ-06: Data Quality Exception Reporting**

- **Problem to Solve:** Missing or incomplete master data silently reduces the quality of risk scanning.
- **User Story:** As a planner, I need to know which batches were skipped due to data quality issues so that I can route them for master data correction.
- **Acceptance Criteria:**
  - Batches skipped due to missing SLED, missing demand data, or unresolvable classification attributes are listed in an Exceptions section of the report and dashboard
  - Each exception includes batch number, material, plant, and the specific data quality issue
- **Maps to Objective:** 1, 2
- **Priority Rank:** 6

**REQ-07: On-Premise EWM and IBP Connectivity**

- **Problem to Solve:** The agent must connect to SAP S/4HANA on-premise (EWM) and SAP IBP, which require secure authenticated integration from BTP.
- **User Story:** As a system administrator, I need the agent to authenticate securely to on-premise EWM via SAP Cloud Connector and to IBP via REST API credentials so that data is always fetched fresh and securely.
- **Acceptance Criteria:**
  - Agent connects to EWM OData APIs (batch master, SLED, warehouse bin, open orders) via SAP Cloud Connector
  - Agent connects to IBP REST APIs (consensus demand plan, demand forecast) via configurable credentials
  - If either connection fails, the agent halts and produces a clear failure report — it does not produce a partial or silent result
- **Maps to Objective:** 1
- **Priority Rank:** 7

### High-Want Requirements

**REQ-08: Run History and Trend View**

- **Problem to Solve:** Planners cannot see whether a batch's risk score has improved or worsened across runs.
- **User Story:** As a planner, I need to see the history of agent runs and how risk scores have changed over time so that I can detect deteriorating situations early.
- **Priority Rank:** 1

**REQ-09: Email Notification on Run Completion**

- **Problem to Solve:** Planners may not log into the dashboard proactively after each run.
- **User Story:** As a warehouse manager, I need an email summary when a run completes and at-risk batches are found so that I am alerted without needing to check the dashboard manually.
- **Priority Rank:** 2

### Nice-to-Have Requirements

**REQ-10: Export to CSV / Excel**

- **Problem to Solve:** Some planners prefer to work the risk list in a spreadsheet before assigning items.
- **User Story:** As a planner, I need to export the at-risk batch list and action summary to CSV/Excel so that I can work offline or share with colleagues not on the dashboard.
- **Priority Rank:** 1

---

## Non-Functional Requirements

### Performance
- **Agent run duration:** Complete a full scan and report generation within 15 minutes for up to 10,000 batches in scope
- **Dashboard latency:** Dashboard pages load within 3 seconds; batch detail view within 2 seconds

### Reliability
- **Availability:** Dashboard available 99% of business hours; agent scheduler recovers automatically from transient failures with retry logic
- **Fallback:** If EWM or IBP data cannot be fetched after retries, the agent logs a structured failure and alerts the configured admin — no partial report is produced

### Explainability
- **Traceability:** Risk score breakdown (contribution of each weight component) is visible per batch in the dashboard detail view
- **Decision Logging:** All agent runs are logged with: run ID, timestamp, batches scanned, batches flagged, data source freshness, and any exceptions
- **Uncertainty Communication:** Confidence level (High / Medium / Low) is displayed per batch; Low confidence is triggered when IBP data is stale or demand data is missing

---

## Solution Architecture

**Architecture Overview:**  
The solution comprises two components deployed on SAP BTP: (1) a Python AI agent that performs the batch risk scan and produces structured JSON reports, and (2) a React web dashboard (SAP UI5 Web Components) that reads and displays the agent's output. The agent connects to SAP S/4HANA on-premise EWM via SAP Cloud Connector (OData APIs) and to SAP IBP via REST APIs. Report data is persisted in a BTP-hosted data store between runs so the dashboard can always show the latest results.

**Key Components:**
- **Batch Risk Agent (Python, BTP):** Orchestrates data ingestion, risk calculation, scoring, action matching, and report generation
- **Report Store (BTP):** Persists structured run results (JSON) for dashboard consumption and run history
- **Web Dashboard (React + UI5 Web Components, BTP):** Displays ranked risk list, batch detail, draft artefacts, assignment, and exception list
- **SAP Cloud Connector:** Secures on-premise EWM OData API access from BTP
- **IBP REST API Integration:** Authenticated connection to SAP IBP for consensus demand forecast data

**Integration Points:**
- SAP S/4HANA on-premise EWM — OData APIs: Batch Master Record (`API_BATCH_SRV`), Shelf Life Data (`CT_RIMS_SLVERSION_0001`), Warehouse Storage Bin (`WAREHOUSESTORAGEBIN_0001`), open orders/reservations — read-only, triggered on each agent run
- SAP IBP — REST APIs: Demand Plans, Demand Forecast — read-only, triggered on each agent run; credentials configured at deployment
- Vendor Master (S/4HANA) — OData: purchasing info records for RTV eligibility — read-only

**Deployment Target:** SAP BTP Cloud Foundry (CF) runtime exclusively. No dependency on Joule runtime, Joule Studio runtime, or any SAP AI Launchpad agent hosting. The Python agent and the React dashboard are both deployed as CF applications.

**Deployment Environments:**
- Dev: isolated BTP CF space, test EWM/IBP tenant or mock data
- QA: connected to QA EWM and IBP systems, representative batch data; deployed to CF QA space
- Prod: connected to production EWM and IBP; data isolation enforced; no write access to SAP systems; deployed to CF Prod space

### Agent Extensibility & Instrumentation

**Agent Extensibility:**
- The agent is designed with extension points for each action type (redistribution, channel reallocation, markdown, RTV, disposal) — new action types can be added without modifying the core scanning or scoring logic
- Risk score weights, thresholds, and all configurable parameters are externalised in a configuration file, enabling policy changes without code deployment
- The action matching pipeline is modular — individual action evaluators can be enabled, disabled, or replaced independently

**Business Step Instrumentation:**
- All five key business milestones (see Milestones section) are instrumented with structured log statements
- Log pattern: `[MILESTONE_ID].[achieved|missed]: [description]`
- Logs are emitted to BTP application logging for operational monitoring and debugging

### Automation & Agent Behaviour

**Automation Level:** Rule-based with AI-assisted draft artefact generation

**Actions the system performs without human approval:**
- Fetching batch, SLED, bin, order, and forecast data from EWM and IBP
- Calculating net risk quantities, scores, and projected consumption
- Matching batches to eligible action types
- Generating draft RTV request text, markdown event descriptions, and transfer proposals
- Writing the structured run report to the report store
- Updating the dashboard with the latest run results

**Actions that require human review or approval:**
- Creating or confirming any SAP transfer order, delivery, or goods movement
- Submitting any RTV request to a vendor
- Activating any markdown or price promotion event
- Posting any QM notification or disposal order
- Assigning at-risk batch items to team members for follow-up (dashboard action)

**Model or engine used:** Rule-based scoring engine (Python); LLM via SAP Generative AI Hub for draft artefact text generation (RTV request body, markdown event description)

**Knowledge & data sources accessed:**
- SAP EWM (on-premise): batch master records, SLED, bin configuration, open confirmed orders — read-only
- SAP IBP: consensus demand forecast per SKU/location — read-only
- SAP S/4HANA vendor master: purchasing info records, RTV agreements — read-only

**Tools or connectors invoked:**
- EWM OData API connector — read-only
- IBP REST API connector — read-only
- Vendor Master OData API connector — read-only
- SAP Generative AI Hub (LLM) — for draft artefact text generation; no write access to any SAP system

**Guardrails & fail-safes:**
- Agent must never create, post, or confirm any SAP document — enforced architecturally (no write API calls in agent code)
- Temperature zone compatibility check is mandatory before any redistribution recommendation
- RTV must not be recommended if days_to_expiry < RTV_MIN_DAYS_REMAINING — route to disposal instead
- If IBP data is stale (> IBP_DATA_FRESHNESS_HOURS), agent halts and issues a clear failure report; all confidence ratings downgraded to Low
- HAZMAT batches are excluded from redistribution and RTV when HAZMAT_EXCLUDE = true; flagged for dedicated handling
- No personally identifiable information of warehouse staff is included in any output

### Configuration & Data

**Configuration Scope:**  
All agent parameters are externalised in a deployment-time configuration file. Key parameters include: SCAN_FREQUENCY, RISK_HORIZON_DAYS, DEMAND_HORIZON_DAYS, risk score weights (W_EXPIRY, W_EXPOSURE, W_VALUE, W_BIN), MIN_SCORE_THRESHOLD, action type eligibility thresholds, markdown tiers, RTV minimums, IBP_DATA_FRESHNESS_HOURS, PLANTS, CURRENCY, and ACTION_TYPES_ENABLED.

**Organisational & Master Data:**
- Batch master records with SLED maintained in SAP EWM/S/4HANA (prerequisite; agent cannot function without this)
- Bin velocity class (A/B/C) and temperature zone configured in EWM bin master
- Active RTV agreements maintained in vendor master / purchasing info records
- IBP consensus demand plan current and refreshed within IBP_DATA_FRESHNESS_HOURS before each agent run

---

## Milestones

### M1: Data Ingestion Complete

- **Description:** The agent has successfully fetched all required input data for the current run
- **Achieved when:** EWM batch records (SLED, qty, bin, classification), IBP consensus demand forecast, open confirmed orders, bin configuration, and vendor master data have all been retrieved with freshness within configured thresholds
- **Log on achievement:** `M1.achieved: data ingestion complete — {batch_count} batches fetched from EWM, IBP forecast age {ibp_age_hours}h, run_id={run_id}`
- **Log on miss:** `M1.missed: data ingestion failed — source={failed_source}, reason={error_message}, run_id={run_id}; agent halted`

### M2: Risk Scan Complete

- **Description:** All batches within the risk horizon have been evaluated and net risk quantities calculated
- **Achieved when:** Every batch with SLED within RISK_HORIZON_DAYS has been processed: open order coverage assessed, net risk quantity and projected consumption computed, batches below MIN_RISK_QTY filtered
- **Log on achievement:** `M2.achieved: risk scan complete — {scanned_count} batches scanned, {at_risk_count} at risk, {skipped_count} skipped (data exceptions), run_id={run_id}`
- **Log on miss:** `M2.missed: risk scan did not complete — last processed batch={batch_id}, reason={error_message}, run_id={run_id}`

### M3: Prioritised Risk List Produced

- **Description:** At-risk batches have been scored, ranked, and filtered to the actionable set
- **Achieved when:** All at-risk batches have a computed risk score; list is sorted descending; batches below MIN_SCORE_THRESHOLD are suppressed; total financial exposure calculated
- **Log on achievement:** `M3.achieved: prioritisation complete — {surfaced_count} batches surfaced (score >= {min_score}), total exposure {currency} {total_exposure}, run_id={run_id}`
- **Log on miss:** `M3.missed: prioritisation failed — reason={error_message}, run_id={run_id}`

### M4: Actions Matched and Draft Artefacts Generated

- **Description:** Each surfaced batch has been evaluated against all enabled action types and draft artefacts produced where applicable
- **Achieved when:** Action eligibility evaluated for all surfaced batches; at least one recommended action assigned per batch; draft artefacts (RTV, markdown, transfer) generated for all eligible batches
- **Log on achievement:** `M4.achieved: action matching complete — {action_count} actions recommended, {draft_count} draft artefacts generated (RTV={rtv_count}, markdown={md_count}, transfer={xfr_count}), run_id={run_id}`
- **Log on miss:** `M4.missed: action matching did not complete — last batch={batch_id}, reason={error_message}, run_id={run_id}`

### M5: Report Delivered to Dashboard

- **Description:** The structured run report has been persisted and is available on the web dashboard
- **Achieved when:** Run report (per-batch blocks, summary action table, exception list) has been written to the report store and is visible on the dashboard
- **Log on achievement:** `M5.achieved: report delivered — run_id={run_id}, timestamp={timestamp}, dashboard_url={url}`
- **Log on miss:** `M5.missed: report delivery failed — reason={error_message}, run_id={run_id}; planners have not been notified`

---

## Risks, Assumptions, and Dependencies

### Risks

- **IBP data freshness:** If IBP is not refreshed before the agent's scheduled run, all confidence ratings degrade to Low and the report value is reduced — monitor IBP job schedules
- **On-premise EWM connectivity:** SAP Cloud Connector configuration is a deployment prerequisite; any network or certificate issue blocks the agent entirely
- **Vendor master data completeness:** RTV recommendations depend on active return agreements being correctly maintained; poor master data quality reduces Action 4 usefulness
- **LLM-generated draft quality:** Draft artefact text quality depends on the LLM and prompt design; planners must always review before use

### Assumptions

- SAP EWM batch master records include SLED / BBD for all batch-managed materials in scope
- IBP consensus demand plan is maintained and refreshed at least once per day per the IBP_DATA_FRESHNESS_HOURS threshold
- SAP Cloud Connector is already deployed or can be deployed as part of this project
- Bin velocity class (A/B/C) is maintained in EWM bin master for all storage bins in scope
- Active RTV agreements, where they exist, are maintained in S/4HANA vendor master / purchasing info records

### Dependencies

- SAP Cloud Connector: required for secure on-premise EWM OData API access from BTP
- SAP IBP REST API credentials and endpoint: must be configured at deployment time
- SAP Generative AI Hub: required for LLM-based draft artefact generation
- EWM batch master data quality: SLED maintained for all materials in scope

---

## Open Questions

- Which specific S/4HANA on-premise release and EWM version is in use? (Affects available OData API versions)
- Are open order / reservation APIs already exposed via OData, or does this require BAPI/RFC integration?
- Is there an existing IBP REST API endpoint and authentication method (OAuth, API key) available for the project team?
- Are there specific plants or storage types to exclude from the initial rollout scope?
- Who is the system administrator responsible for SAP Cloud Connector configuration?

---

## Appendix

### Glossary

- **SLED:** Shelf Life Expiry Date — the date after which a batch cannot be sold or used
- **BBD:** Best-Before Date — used interchangeably with SLED in some industries
- **FEFO:** First Expired, First Out — warehouse picking strategy that prioritises earliest-expiring batches
- **RTV:** Return to Vendor — process of returning unsold or at-risk stock to the supplier
- **Bin velocity class:** EWM classification of a storage bin as A (high-movement), B (medium), or C (low-movement)
- **Net risk quantity:** Batch quantity remaining after subtracting confirmed open orders and projected consumption before expiry
- **IBP:** SAP Integrated Business Planning — SAP's supply chain planning solution providing consensus demand forecasts
- **EWM:** SAP Extended Warehouse Management — warehouse management system managing batch records, bins, and transfer orders

### References

- SAP EWM Batch Management: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/ewm
- SAP IBP REST API: https://help.sap.com/docs/SAP_IBP
- SAP Cloud Connector: https://help.sap.com/docs/connectivity/sap-btp-connectivity-cf/cloud-connector
- Batch Master Record OData API: sap.s4:apiResource:API_BATCH_SRV:v1
- Shelf Life Data OData API: sap.s4:apiResource:CT_RIMS_SLVERSION_0001:v1
- Warehouse Storage Bin OData API: sap.s4:apiResource:WAREHOUSESTORAGEBIN_0001:v1
