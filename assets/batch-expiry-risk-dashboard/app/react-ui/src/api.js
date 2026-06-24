/**
 * api.js — OData v4 client helpers for DashboardService
 * Base path: /dashboard  (matching @path in dashboard-service.cds)
 */

const BASE = '/dashboard';

async function odata(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    ...options,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(`OData error ${res.status}: ${text}`);
  }
  const ct = res.headers.get('content-type') || '';
  if (ct.includes('application/json')) return res.json();
  return null;
}

// ── RunReport ─────────────────────────────────────────────────────────────────

export async function listRuns() {
  const d = await odata(
    '/RunReport?$orderby=timestamp%20desc&$select=ID,run_id,timestamp,plants_covered,scan_horizon,total_batches_scanned,total_at_risk,total_financial_exposure,currency,status,failure_reason'
  );
  return d.value || [];
}

export async function getRun(runId) {
  const d = await odata(`/RunReport(${runId})`);
  return d;
}

// ── BatchRiskItem ─────────────────────────────────────────────────────────────

export async function listItems(runCdsId, options = {}) {
  const params = new URLSearchParams({
    $filter: `run_ID eq ${runCdsId}`,
    $orderby: 'risk_score desc',
    $top: options.top || 1000,
    $skip: options.skip || 0,
  });
  const d = await odata(`/BatchRiskItem?${params}`);
  return d.value || [];
}

export async function getItem(itemId) {
  const d = await odata(`/BatchRiskItem(${itemId})`);
  return d;
}

export async function markActioned(itemId) {
  return odata('/markActioned', {
    method: 'POST',
    body: JSON.stringify({ item_id: itemId }),
  });
}

export async function assignItem(itemId, assignedTo, note) {
  return odata('/assignItem', {
    method: 'POST',
    body: JSON.stringify({ item_id: itemId, assigned_to: assignedTo, note: note || null }),
  });
}

// ── DataQualityException ──────────────────────────────────────────────────────

export async function listExceptions(runCdsId) {
  const params = new URLSearchParams({ $filter: `run_ID eq ${runCdsId}` });
  const d = await odata(`/DataQualityException?${params}`);
  return d.value || [];
}
