using { batch.expiry.risk as db } from '../db/schema';

/**
 * Dashboard OData service — read reports, triage at-risk batches.
 */
service DashboardService @(path: '/dashboard') {

  // ── Run reports (read-only) ──────────────────────────────────────────────
  @readonly
  entity RunReport as projection on db.RunReport
    excluding { createdAt, createdBy, modifiedAt, modifiedBy };

  // ── Batch risk items (read + limited update for triage fields) ───────────
  @(restrict: [
    { grant: 'READ' },
    { grant: 'UPDATE', columns: ['assigned_to','assignment_note','actioned','actioned_at'] }
  ])
  entity BatchRiskItem as projection on db.BatchRiskItem {
    *,
    run.run_id as runId : UUID
  };

  // ── Data quality exceptions (read-only) ──────────────────────────────────
  @readonly
  entity DataQualityException as projection on db.DataQualityException {
    *,
    run.run_id as runId : UUID
  };

  // ── Actions ───────────────────────────────────────────────────────────────

  /** Mark an item as actioned (sets actioned=true, actioned_at=now()). */
  action markActioned(item_id: UUID) returns { success: Boolean; message: String };

  /** Assign an item to a planner with an optional note. */
  action assignItem(item_id: UUID, assigned_to: String @mandatory, note: String) returns { success: Boolean; message: String };
}
