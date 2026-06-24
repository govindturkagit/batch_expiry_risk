'use strict';
/**
 * dashboard-service.js
 *
 * Custom handlers for DashboardService.
 * Handles: markActioned, assignItem
 * Enforces: risk score, SLED, actions, draft_artefacts are read-only after ingestion.
 */

const cds = require('@sap/cds');
const { startPolling } = require('./report-store-reader');

// Read-only fields that must never be modified through the service
const READ_ONLY_FIELDS = new Set([
  'risk_score', 'score_breakdown', 'sled', 'days_to_expiry',
  'recommended_actions', 'draft_artefacts', 'confidence_level',
  'batch_id', 'material', 'plant', 'storage_location', 'bin',
  'risk_qty', 'uom', 'unit_value', 'total_exposure',
  'ibp_forecast_confidence',
]);

module.exports = class DashboardService extends cds.ApplicationService {

  async init() {
    const { BatchRiskItem } = this.entities;

    // ── Start report store polling on server boot ──────────────────────────
    cds.on('served', () => {
      startPolling();
    });

    // ── Guard: block writes to read-only fields via PATCH/PUT ──────────────
    this.before('UPDATE', BatchRiskItem, (req) => {
      const data = req.data || {};
      for (const field of READ_ONLY_FIELDS) {
        if (Object.prototype.hasOwnProperty.call(data, field)) {
          req.reject(400, `Field '${field}' is read-only and cannot be modified after ingestion.`);
        }
      }
    });

    // ── Action: markActioned ────────────────────────────────────────────────
    this.on('markActioned', async (req) => {
      const { item_id } = req.data;
      if (!item_id) return req.reject(400, 'item_id is required');

      const n = await UPDATE(BatchRiskItem)
        .where({ ID: item_id, actioned: false })
        .with({ actioned: true, actioned_at: new Date().toISOString() });

      if (n === 0) {
        // Check if item even exists
        const exists = await SELECT.one.from(BatchRiskItem).where({ ID: item_id });
        if (!exists) return req.reject(404, `BatchRiskItem '${item_id}' not found`);
        // exists but already actioned — idempotent, return success
      }

      return { success: true, message: `Item ${item_id} marked as actioned` };
    });

    // ── Action: assignItem ──────────────────────────────────────────────────
    this.on('assignItem', async (req) => {
      const { item_id, assigned_to, note } = req.data;
      if (!item_id) return req.reject(400, 'item_id is required');
      if (!assigned_to || !assigned_to.trim())
        return req.reject(400, 'assigned_to is required');

      const n = await UPDATE(BatchRiskItem)
        .where({ ID: item_id })
        .with({
          assigned_to: assigned_to.trim(),
          assignment_note: note || null,
        });

      if (n === 0) return req.reject(404, `BatchRiskItem '${item_id}' not found`);

      return { success: true, message: `Item ${item_id} assigned to ${assigned_to}` };
    });

    await super.init();
  }
};
