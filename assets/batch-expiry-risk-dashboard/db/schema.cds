namespace batch.expiry.risk;

using { cuid, managed } from '@sap/cds/common';

/**
 * A single agent scan run report.
 */
entity RunReport : cuid, managed {
  run_id                  : UUID @mandatory;
  timestamp               : Timestamp;
  plants_covered          : String;
  scan_horizon            : Integer;
  total_batches_scanned   : Integer;
  total_at_risk           : Integer;
  total_financial_exposure: Decimal(15, 2);
  currency                : String(3);
  status                  : String enum { completed; failed };
  failure_reason          : String;
  items                   : Composition of many BatchRiskItem on items.run = $self;
  exceptions              : Composition of many DataQualityException on exceptions.run = $self;
}

/**
 * A single at-risk batch item within a run report.
 */
entity BatchRiskItem : cuid {
  run              : Association to RunReport;
  batch_id         : String;
  material         : String;
  description      : String;
  plant            : String;
  storage_location : String;
  bin              : String;
  risk_qty         : Decimal(15, 3);
  uom              : String(10);
  unit_value       : Decimal(15, 2);
  total_exposure   : Decimal(15, 2);
  sled             : Date;
  days_to_expiry   : Integer;
  risk_score       : Decimal(5, 2);
  // JSON string: {expiry, exposure, value, bin_velocity} score components
  score_breakdown  : LargeString;
  confidence_level : String enum { High; Medium; Low };
  // JSON array of action objects ordered by priority
  recommended_actions  : LargeString;
  // JSON map keyed by action type holding draft artefact text
  draft_artefacts      : LargeString;
  ibp_forecast_confidence: String;
  // Planner workflow fields — mutable
  assigned_to      : String;
  assignment_note  : String;
  actioned         : Boolean default false;
  actioned_at      : Timestamp;
}

/**
 * Data quality exceptions raised during a run.
 */
entity DataQualityException : cuid {
  run          : Association to RunReport;
  batch_id     : String;
  material     : String;
  plant        : String;
  issue_type   : String;
  issue_detail : String;
}
