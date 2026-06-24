# EWM On-Premise OData Services — Manual Spec

Derived from `app/sap_api_client.py` + SAP API Hub catalogue discovery.

## System
- System type: SAP EWM On-Premise
- BTP destination name: `EWM_ONPREM` (env: `EWM_DESTINATION_NAME`)
- Proxy type: OnPremise (via SAP Cloud Connector)
- Protocol: OData v2 (`/sap/opu/odata/sap/...`)
- CSRF required: Yes
- Authentication: BasicAuthentication (destination carries credentials)

## Service 1 — Batch Master Record
- ORD ID: `sap.s4:apiResource:API_BATCH_SRV:v1`
- Service root: `/sap/opu/odata/sap/API_BATCH_SRV`
- Entity sets used:
  - `Batch` (keys: `Material`, `Plant`, `Batch`)
    - Filter fields: `ShelfLifeExpirationDate`, `Plant`
    - Select fields: `Batch`, `Material`, `Plant`, `ShelfLifeExpirationDate`, `BatchClass`, `BaseUnit`, `BatchQuantity`
    - OData filter example: `ShelfLifeExpirationDate le datetime'2024-12-31T00:00:00'`
    - Mandatory params: `$format=json`, `$top`, `sap-client`

## Service 2 — Shelf Life Data
- ORD ID: `sap.s4:apiResource:CT_RIMS_SLVERSION_0001:v1`
- Service root: `/sap/opu/odata/sap/CT_RIMS_SLVERSION_0001`
- Entity sets used:
  - `ShelfLifeData` (keys: `Batch`, `Material`, `Plant`)
    - Filter fields: `Batch`
    - Select fields: `Batch`, `Material`, `Plant`, `ShelfLifeExpirationDate`, `ManufactureDate`, `RemainingShelfLife`
    - Mandatory params: `$format=json`, `$top=10`, `sap-client`

## Service 3 — Warehouse Storage Bin
- ORD ID: `sap.s4:apiResource:WAREHOUSESTORAGEBIN_0001:v1`
- Service root: `/sap/opu/odata/sap/WAREHOUSESTORAGEBIN_0001`
- Entity sets used:
  - `WarehouseStorageBin` (keys: `WarehouseNumber`, `StorageType`, `StorageBin`)
    - Filter fields: `WarehouseNumber`
    - Select fields: `WarehouseNumber`, `StorageType`, `StorageBin`, `BinVelocityClass`, `TemperatureCondition`
    - Mandatory params: `$format=json`, `$top=1000`, `sap-client`

## Service 4 — Sales Order
- ORD ID: `sap.s4:apiResource:API_SALES_ORDER_SRV:v1`
- Service root: `/sap/opu/odata/sap/API_SALES_ORDER_SRV`
- Entity sets used:
  - `A_SalesOrder` (keys: `SalesOrder`)
    - Filter fields: `Material`, `OverallDeliveryStatus`
    - Select fields: `SalesOrder`, `Material`, `Plant`, `RequestedQuantity`, `RequestedQuantityUnit`, `OverallDeliveryStatus`
    - Expand: `to_Item`
    - Mandatory params: `$format=json`, `$top=100`, `sap-client`

## Service 5 — Reservation Document
- ORD ID: `sap.s4:apiResource:API_RESERVATION_DOCUMENT_SRV:v1`
- Service root: `/sap/opu/odata/sap/API_RESERVATION_DOCUMENT_SRV`
- Entity sets used:
  - `A_ReservationDocument` (keys: `Reservation`, `ReservationItem`)
    - Filter fields: `Product`, `IssuedQuantity`, `OpenQuantity`
    - Select fields: `Reservation`, `ReservationItem`, `Product`, `Plant`, `OpenQuantity`, `IssuedQuantity`, `BaseUnit`
    - Mandatory params: `$format=json`, `$top=100`, `sap-client`

## Service 6 — Purchasing Info Record
- ORD ID: `sap.s4:apiResource:API_INFORECORD_PROCESS_SRV:v1`
- Service root: `/sap/opu/odata/sap/API_INFORECORD_PROCESS_SRV`
- Entity sets used:
  - `A_PurchasingInfoRecord` (keys: `PurchasingInfoRecord`)
    - Filter fields: `Material`
    - Select fields: `PurchasingInfoRecord`, `Material`, `Supplier`, `PurchasingOrganization`, `Plant`, `PurchasingInfoRecordCategory`
    - Mandatory params: `$format=json`, `$top=100`, `sap-client`
