# IBP Cloud REST Services — Manual Spec

Derived from `app/sap_api_client.py`. IBP will now be accessed via BTP Destination Service.

## System
- System type: SAP IBP (Integrated Business Planning) — Cloud
- BTP destination name: `SAP_IBP` (env: `IBP_DESTINATION_NAME`, default `SAP_IBP`)
- Proxy type: Internet
- Protocol: REST/JSON (OAuth2 client credentials)
- CSRF required: No
- Authentication: OAuth2ClientCredentials (destination carries clientId/clientSecret/tokenServiceURL)

## Endpoint 1 — Demand Forecasts
- Path: `/demand-forecasts`
- Method: GET
- Query params: `top=100`, `horizon=<days>`
- Response envelope: REST/JSON — root `value[]` or `results[]`
- Response fields per item:
  - `product` / `material` / `sku` — SKU identifier
  - `location` / `plant` — location identifier
  - `quantity` / `forecastQuantity` — forecast quantity (float)
- Response metadata:
  - `lastUpdated` / `metadata.lastUpdated` — ISO 8601 timestamp for freshness check

## Endpoint 2 — Demand Plans
- Path: `/demand-plans`
- Method: GET
- Query params: `top=100`
- Response envelope: REST/JSON — raw body dict
- Used for: plan-level metadata only (no per-SKU parsing in current code)

## Notes
- IBP credentials previously came from env vars `IBP_BASE_URL`, `IBP_TOKEN_URL`,
  `IBP_CLIENT_ID`, `IBP_CLIENT_SECRET`. These are now replaced by the BTP
  destination `SAP_IBP` which carries all of these in its configuration.
- The destination resolver reads `URL`, `tokenServiceURL`, `clientId`, `clientSecret`
  from the destination configuration — identical fields to what IBP OAuth2 destinations
  expose in BTP cockpit.
