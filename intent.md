# Batch Expiry Risk Management Agent

Proactive AI agent that prevents inventory write-offs by identifying at-risk batches early and recommending prioritised actions before expiry occurs — operating across SAP EWM (on-premise) and SAP IBP.

## Business challenge

Warehouse and supply chain planners face significant financial risk from inventory write-offs caused by batches reaching their shelf life expiry date (SLED) before being consumed or redistributed. Current processes are largely manual or reactive — teams only discover at-risk batches when it is too late to recover value through redistribution, promotion, or vendor return. The agent must scan batch master records daily, calculate net risk quantities using live IBP demand forecasts, score and prioritise exposure, and surface concrete recommended actions (bin redistribution, channel reallocation, markdown, return-to-vendor, or disposal) for human review and approval. The agent is a recommendation engine only — it must never create or post SAP documents.

## Key Milestones

1. **Data ingestion complete** — Agent has successfully fetched fresh batch master records (SLED, quantity, bin, classification) from SAP EWM and consensus demand forecast from SAP IBP via API.
2. **Risk scan complete** — All batches within the configured risk horizon have been identified, net risk quantities calculated, and batches below minimum score threshold suppressed.
3. **Prioritised risk list produced** — Batches scored and ranked; financial exposure (risk qty × moving average price) computed per batch and in aggregate.
4. **Actions matched and drafted** — For each at-risk batch, eligible actions evaluated in priority order; draft artefacts (RTV request, markdown event, transfer proposal) generated where applicable.
5. **Report delivered** — Structured report with per-batch blocks, summary action table, and data quality exception list stored and made available on the web dashboard for planner / warehouse manager review.

## Business Architecture (RBA)

### End-to-End Process

Plan to Fulfill (generic)

### Process Hierarchy

```
Plan to Fulfill (generic)
└── Plan to Optimize Fulfillment
    └── Plan demand (BPS-338)
        └── Develop baseline demand forecast
└── Manage Fulfillment
    └── Manage supply chain data and operations (BPS-342)
        └── Manage inventory and warehouse operations
└── Deliver Product to Fulfill
    └── Manage warehouse and inventory (BPS-348)
        └── Manage stock transfers
```

### Summary

Batch expiry risk management maps to the Plan to Fulfill end-to-end process, spanning demand planning (SAP IBP consensus forecast), warehouse and inventory operations (SAP EWM batch management, bin transfers), and stock transfer / disposal flows. The agent sits as a cross-cutting intelligence layer across all three sub-processes.

## Fit Gap Analysis

| Requirement (business) | Standard asset(s) found | API ORD ID | MCP Server ORD ID | MCP Server Version | Gap? | Notes / assumptions |
|---|---|---|---|---|---|---|
| Read batch master records (SLED, qty, bin, classification) from SAP EWM | SAP S/4HANA Cloud Private Edition — Internal Warehouse Management (EWM) | `sap.s4:apiResource:API_BATCH_SRV:v1` | — | — | No | On-premise EWM; API available; no MCP server found — agent will call OData API directly |
| Read shelf life / SLED data | SAP S/4HANA — Shelf Life Data | `sap.s4:apiResource:CT_RIMS_SLVERSION_0001:v1` | — | — | No | OData API available; no MCP server |
| Read warehouse bin configuration (velocity class, temperature zone) | SAP S/4HANA — Warehouse Storage Bin | `sap.s4:apiResource:WAREHOUSESTORAGEBIN_0001:v1` | — | — | No | OData API available; no MCP server |
| Read open confirmed orders / reservations consuming batches | SAP S/4HANA — Internal Goods Movement, Outbound Delivery Management | `sap.s4:apiResource:API_BATCH_SRV:v1` (combined with order APIs) | — | — | Maybe | Open order APIs to be confirmed at spec phase |
| Read IBP consensus demand forecast per SKU/location | SAP Integrated Business Planning — Consensus Demand Management, Demand Forecasting | REST API (Demand Plans, Demand Forecast — no ORD ID published) | — | — | Yes | No ORD ID found; agent will use IBP REST API; integration must be configured at deployment |
| Read vendor master / purchasing info records for RTV eligibility | SAP S/4HANA — Source to Pay vendor data | To be confirmed at spec phase | — | — | Maybe | Vendor master APIs (LFA1/purchasing info records) to be identified at spec phase |
| Score and prioritise at-risk batches | Custom logic (weighted formula) | — | — | — | Yes | No standard SAP product covers automated risk scoring + prioritisation — custom agent logic required |
| Match batches to action types (redistribution, markdown, RTV, disposal) | Custom logic | — | — | — | Yes | No standard product covers multi-action recommendation engine — custom agent required |
| Draft RTV request, markdown event, transfer proposal artefacts | Custom logic | — | — | — | Yes | Agent generates draft artefacts; human must approve and post in SAP |
| Quality hold / disposal recommendation | SAP S/4HANA — Quality Inspection, Non-Conformance Management | Standard QM notification APIs | — | — | No | Agent drafts QM notification text; no auto-posting |

### Key findings

- SAP S/4HANA (on-premise) and SAP IBP together cover all required data sources; OData and REST APIs are available for batch master, SLED, bin, and forecast data — no MCP servers exist for these APIs, so the agent will call them directly.
- The core intelligence (risk scoring, action matching, draft artefact generation) is not covered by any standard SAP product — this is a genuine gap requiring a custom AI agent.
- IBP forecast API integration is not currently in place; the agent must authenticate and call IBP REST APIs at runtime, which requires deployment-time configuration of credentials and endpoint.
- Vendor master / RTV eligibility APIs need to be confirmed at the specification phase; the agent's RTV action type depends on this data being accessible.
- The agent is read-only with respect to SAP systems — all write actions (transfer orders, QM notifications, RTV confirmations) remain with human operators.

## Recommendations

### Batch Expiry Risk Management AI Agent on SAP BTP

#### Executive Summary

Custom Python AI agent on BTP reading EWM + IBP via API, producing prioritised risk reports

#### Recommended Solution

Build a pro-code Python AI agent deployed on SAP BTP. The agent runs on a configurable schedule (default: daily at 02:00 warehouse local time) and on-demand. It authenticates to SAP S/4HANA on-premise (EWM) via OData APIs and to SAP IBP via REST APIs to fetch fresh batch, SLED, bin, order, and demand forecast data. It then executes the scanning logic (risk identification → net risk calculation → scoring → action matching → draft artefact generation) and produces a structured operational report.

Results are surfaced through a web dashboard (React + SAP UI5 Web Components, hosted on BTP) where planners and warehouse managers log in to review the ranked list of at-risk batches, drill into each batch's recommended actions and draft artefacts, and assign items for follow-up. No SAP documents are created or posted by the agent.

#### Problem Statement

Warehouse teams and supply chain planners currently lack an automated, proactive mechanism to identify batches at risk of expiry before write-off is inevitable. Manual reviews are infrequent and miss the window for corrective action. The agent closes this gap by running continuously, combining live EWM inventory data with IBP demand intelligence, and presenting ranked, actionable recommendations before the point of no return.

#### Affected User Roles

- Warehouse Manager
- Supply Chain / Inventory Planner
- Pricing / Promotions Team (for markdown recommendations)
- Procurement / Vendor Management (for RTV recommendations)
- Quality Management Specialist (for disposal / QM hold recommendations)

#### Important factors

##### Configurable parameters enable broad reuse
All thresholds, weights, action types, and scope parameters are externalised as deployment-time configuration, making the agent reusable across plants, industries, and business policies without code changes.

##### Human-in-the-loop by design
The agent is explicitly a recommendation engine. All draft artefacts require human approval before any SAP document is created. This design is both a compliance safeguard and a trust-building feature for initial rollout.

##### IBP integration requires upfront setup
Since no existing IBP integration is in place, the deployment must include API credential configuration and connectivity setup for IBP REST endpoints. This is a one-time effort but a prerequisite for the agent to function.

#### Potential risks

##### IBP data freshness dependency
If IBP data is stale (beyond the configurable freshness threshold), the agent must degrade gracefully — halting, flagging, and downgrading confidence — rather than producing a misleading report. This must be enforced strictly.

##### On-premise EWM connectivity
The agent runs on BTP and must reach an on-premise SAP S/4HANA EWM system. This requires SAP Cloud Connector or equivalent secure tunnel configuration, which adds infrastructure dependency.

##### Vendor master data completeness
RTV recommendations depend on active return agreements being correctly maintained in vendor master / purchasing info records. Poor master data quality will reduce the usefulness of Action 4 recommendations.

#### Recommended solution category

AI Agent, BTP Extension

#### Intent fit
92%
