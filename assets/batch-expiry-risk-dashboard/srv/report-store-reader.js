'use strict';
/**
 * report-store-reader.js
 *
 * Reads JSON run-reports written by the batch-expiry-risk-agent from the
 * shared report store and upserts them into the CAP SQLite / HANA database.
 *
 * Store types supported:
 *   REPORT_STORE_TYPE=filesystem  (default, dev) — reads from REPORT_STORE_PATH
 *   REPORT_STORE_TYPE=objectstore  (CF prod)     — reads from BTP Object Store (S3-compatible)
 *
 * Called by the DashboardService on bootstrap and every SYNC_INTERVAL_MS.
 */

const cds = require('@sap/cds');
const path = require('path');
const fs = require('fs').promises;

const STORE_TYPE = process.env.REPORT_STORE_TYPE || 'filesystem';
const STORE_PATH = process.env.REPORT_STORE_PATH || path.join(__dirname, '..', '..', 'batch-expiry-risk-agent', 'reports');
const SYNC_INTERVAL_MS = parseInt(process.env.REPORT_SYNC_INTERVAL_MS || '300000', 10); // 5 min

// ─── Objectstore (S3) helpers ────────────────────────────────────────────────

function _getS3Client() {
  // BTP Object Store binds via VCAP_SERVICES.objectstore[0].credentials
  const vcap = JSON.parse(process.env.VCAP_SERVICES || '{}');
  const creds = (vcap.objectstore || [])[0]?.credentials;
  if (!creds) throw new Error('No objectstore binding found in VCAP_SERVICES');
  // Lazy-require aws-sdk — not bundled in dev; available in CF via requirements
  const AWS = require('@aws-sdk/client-s3');
  const client = new AWS.S3Client({
    region: creds.region || 'us-east-1',
    endpoint: creds.host ? `https://${creds.host}` : undefined,
    credentials: {
      accessKeyId: creds.access_key_id,
      secretAccessKey: creds.secret_access_key,
    },
    forcePathStyle: true,
  });
  return { client, bucket: creds.bucket };
}

async function _listS3Keys(client, bucket) {
  const { S3Client, ListObjectsV2Command } = require('@aws-sdk/client-s3');
  const cmd = new ListObjectsV2Command({ Bucket: bucket, Prefix: 'reports/' });
  const resp = await client.send(cmd);
  return (resp.Contents || []).map((o) => o.Key).filter((k) => k.endsWith('.json'));
}

async function _getS3Object(client, bucket, key) {
  const { GetObjectCommand } = require('@aws-sdk/client-s3');
  const resp = await client.send(new GetObjectCommand({ Bucket: bucket, Key: key }));
  const chunks = [];
  for await (const chunk of resp.Body) chunks.push(chunk);
  return JSON.parse(Buffer.concat(chunks).toString('utf-8'));
}

// ─── Filesystem helpers ───────────────────────────────────────────────────────

async function _listFsFiles(dir) {
  try {
    const entries = await fs.readdir(dir);
    return entries.filter((f) => f.endsWith('.json')).map((f) => path.join(dir, f));
  } catch {
    return [];
  }
}

async function _readFsFile(filePath) {
  const raw = await fs.readFile(filePath, 'utf-8');
  return JSON.parse(raw);
}

// ─── Shared upsert logic ─────────────────────────────────────────────────────

/**
 * Map agent JSON report → CAP db.RunReport row (flat, no compositions).
 */
function _mapReport(raw) {
  return {
    ID: cds.utils.uuid(),
    run_id: raw.run_id,
    timestamp: raw.timestamp,
    plants_covered: Array.isArray(raw.plants_covered)
      ? raw.plants_covered.join(',')
      : (raw.plants_covered || ''),
    scan_horizon: raw.scan_horizon_days || raw.scan_horizon || null,
    total_batches_scanned: raw.total_batches_scanned ?? null,
    total_at_risk: raw.total_at_risk ?? (raw.batch_risk_items || []).length,
    total_financial_exposure: raw.total_financial_exposure ?? null,
    currency: raw.currency || 'EUR',
    status: raw.status || 'completed',
    failure_reason: raw.failure_reason || null,
  };
}

/**
 * Map agent JSON batch_risk_items entry → CAP db.BatchRiskItem row.
 */
function _mapItem(item, runCdsId) {
  return {
    ID: cds.utils.uuid(),
    run_ID: runCdsId,
    batch_id: item.batch_id,
    material: item.material,
    description: item.description || null,
    plant: item.plant,
    storage_location: item.storage_location || null,
    bin: item.bin || null,
    risk_qty: item.risk_qty ?? null,
    uom: item.uom || null,
    unit_value: item.unit_value ?? null,
    total_exposure: item.total_exposure ?? null,
    sled: item.sled || null,
    days_to_expiry: item.days_to_expiry ?? null,
    risk_score: item.risk_score ?? null,
    score_breakdown: typeof item.score_breakdown === 'object'
      ? JSON.stringify(item.score_breakdown)
      : (item.score_breakdown || null),
    confidence_level: item.confidence_level || null,
    recommended_actions: typeof item.recommended_actions === 'object'
      ? JSON.stringify(item.recommended_actions)
      : (item.recommended_actions || null),
    draft_artefacts: typeof item.draft_artefacts === 'object'
      ? JSON.stringify(item.draft_artefacts)
      : (item.draft_artefacts || null),
    ibp_forecast_confidence: item.ibp_forecast_confidence || null,
    assigned_to: item.assigned_to || null,
    assignment_note: item.assignment_note || null,
    actioned: item.actioned || false,
    actioned_at: item.actioned_at || null,
  };
}

/**
 * Map agent JSON exceptions entry → CAP db.DataQualityException row.
 */
function _mapException(exc, runCdsId) {
  return {
    ID: cds.utils.uuid(),
    run_ID: runCdsId,
    batch_id: exc.batch_id || null,
    material: exc.material || null,
    plant: exc.plant || null,
    issue_type: exc.issue_type || exc.type || null,
    issue_detail: exc.issue_detail || exc.detail || null,
  };
}

/**
 * Upsert a single raw report JSON object into the CAP database.
 * Skips if run_id already exists.
 */
async function upsertReport(raw, db) {
  const RunReport = cds.entities['batch.expiry.risk.RunReport'];
  const BatchRiskItem = cds.entities['batch.expiry.risk.BatchRiskItem'];
  const DataQualityException = cds.entities['batch.expiry.risk.DataQualityException'];

  // Check if already imported
  const existing = await db.run(SELECT.one.from(RunReport).where({ run_id: raw.run_id }));
  if (existing) return false; // already synced

  const reportRow = _mapReport(raw);
  await db.run(INSERT.into(RunReport).entries(reportRow));

  // Insert items
  const items = (raw.batch_risk_items || []).map((i) => _mapItem(i, reportRow.ID));
  if (items.length > 0) await db.run(INSERT.into(BatchRiskItem).entries(items));

  // Insert exceptions
  const exceptions = (raw.exceptions || []).map((e) => _mapException(e, reportRow.ID));
  if (exceptions.length > 0) await db.run(INSERT.into(DataQualityException).entries(exceptions));

  cds.log('report-store-reader').info(`Synced run_id=${raw.run_id} (${items.length} items, ${exceptions.length} exceptions)`);
  return true;
}

/**
 * Main sync function — reads all reports from the store and upserts new ones.
 */
async function syncReports() {
  const db = cds.db || await cds.connect.to('db');
  let synced = 0;

  if (STORE_TYPE === 'objectstore') {
    const { client, bucket } = _getS3Client();
    const keys = await _listS3Keys(client, bucket);
    for (const key of keys) {
      try {
        const raw = await _getS3Object(client, bucket, key);
        if (await upsertReport(raw, db)) synced++;
      } catch (err) {
        cds.log('report-store-reader').warn(`Failed to sync ${key}: ${err.message}`);
      }
    }
  } else {
    // filesystem (dev)
    const files = await _listFsFiles(STORE_PATH);
    for (const file of files) {
      try {
        const raw = await _readFsFile(file);
        if (await upsertReport(raw, db)) synced++;
      } catch (err) {
        cds.log('report-store-reader').warn(`Failed to sync ${file}: ${err.message}`);
      }
    }
  }

  if (synced > 0) cds.log('report-store-reader').info(`Sync complete: ${synced} new report(s) imported`);
  return synced;
}

/**
 * Start periodic sync polling.
 */
function startPolling() {
  syncReports().catch((err) =>
    cds.log('report-store-reader').error(`Initial sync failed: ${err.message}`)
  );
  setInterval(() => {
    syncReports().catch((err) =>
      cds.log('report-store-reader').error(`Periodic sync failed: ${err.message}`)
    );
  }, SYNC_INTERVAL_MS);
}

module.exports = { syncReports, startPolling, upsertReport, _mapReport, _mapItem, _mapException };
