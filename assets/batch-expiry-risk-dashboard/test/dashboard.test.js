'use strict';
/**
 * dashboard.test.js
 *
 * Combined test suite for DashboardService custom handlers and report store reader.
 * Single cds.test() call to avoid inter-file CDS instance conflicts.
 */

const cds = require('@sap/cds');
cds.test(__dirname + '/..');

const reader = require('../srv/report-store-reader');

let srv;
let RunReport, BatchRiskItem, DataQualityException;

beforeAll(async () => {
  srv = await cds.connect.to('DashboardService');
  RunReport = cds.entities['batch.expiry.risk.RunReport'];
  BatchRiskItem = cds.entities['batch.expiry.risk.BatchRiskItem'];
  DataQualityException = cds.entities['batch.expiry.risk.DataQualityException'];
});

// ── Helpers ───────────────────────────────────────────────────────────────────

async function seedRun(opts = {}) {
  const id = cds.utils.uuid();
  await cds.db.run(INSERT.into(RunReport).entries({
    ID: id,
    run_id: cds.utils.uuid(),
    timestamp: new Date().toISOString(),
    status: 'completed',
    total_financial_exposure: 1000,
    currency: 'EUR',
    ...opts,
  }));
  return id;
}

async function seedItem(runId, overrides = {}) {
  const id = cds.utils.uuid();
  await cds.db.run(INSERT.into(BatchRiskItem).entries({
    ID: id,
    run_ID: runId,
    batch_id: `BATCH-${cds.utils.uuid().slice(0,8)}`,
    material: 'MAT-001',
    risk_score: 75,
    actioned: false,
    ...overrides,
  }));
  return id;
}

function makeReport(overrides = {}) {
  return {
    run_id: cds.utils.uuid(),
    timestamp: new Date().toISOString(),
    plants_covered: ['PLANT1', 'PLANT2'],
    scan_horizon_days: 90,
    total_batches_scanned: 200,
    total_at_risk: 2,
    total_financial_exposure: 15000,
    currency: 'EUR',
    status: 'completed',
    batch_risk_items: [
      {
        batch_id: 'B001',
        material: 'M001',
        description: 'Widget A',
        plant: 'PLANT1',
        storage_location: 'SL01',
        bin: 'BIN-A01',
        risk_qty: 500,
        uom: 'EA',
        unit_value: 20,
        total_exposure: 10000,
        sled: '2025-08-01',
        days_to_expiry: 30,
        risk_score: 82,
        score_breakdown: { expiry: 40, exposure: 25, value: 10, bin_velocity: 7 },
        confidence_level: 'High',
        recommended_actions: [{ action: 'redistribution', summary: 'Move to plant 2' }],
        draft_artefacts: { redistribution: 'Draft transfer order...' },
        ibp_forecast_confidence: '80%',
      },
      {
        batch_id: 'B002',
        material: 'M002',
        plant: 'PLANT2',
        risk_qty: 250,
        uom: 'KG',
        unit_value: 20,
        total_exposure: 5000,
        sled: '2025-09-15',
        days_to_expiry: 75,
        risk_score: 55,
        confidence_level: 'Medium',
      },
    ],
    exceptions: [
      {
        batch_id: 'B999',
        material: 'M999',
        plant: 'PLANT1',
        issue_type: 'missing_sled',
        issue_detail: 'SLED not maintained in EWM',
      },
    ],
    ...overrides,
  };
}

// ─────────────────────────────────────────────────────────────────────────────
// markActioned
// ─────────────────────────────────────────────────────────────────────────────

describe('markActioned', () => {
  it('sets actioned=true and actioned_at on a valid item', async () => {
    const runId = await seedRun();
    const itemId = await seedItem(runId);

    const result = await srv.send('markActioned', { item_id: itemId });
    expect(result.success).toBe(true);

    const row = await cds.db.run(SELECT.one.from(BatchRiskItem).where({ ID: itemId }));
    expect(row.actioned).toBe(true);
    expect(row.actioned_at).toBeTruthy();
  });

  it('is idempotent — calling twice does not error', async () => {
    const runId = await seedRun();
    const itemId = await seedItem(runId);

    await srv.send('markActioned', { item_id: itemId });
    const result = await srv.send('markActioned', { item_id: itemId });
    expect(result.success).toBe(true);
  });

  it('returns 404 for unknown item_id', async () => {
    await expect(
      srv.send('markActioned', { item_id: cds.utils.uuid() })
    ).rejects.toMatchObject({ code: 404 });
  });

  it('blocks modification of risk_score (read-only guard)', async () => {
    const runId = await seedRun();
    const itemId = await seedItem(runId, { risk_score: 85 });
    const { BatchRiskItem: SrvItem } = srv.entities;

    await expect(
      srv.run(UPDATE(SrvItem, itemId).with({ risk_score: 10 }))
    ).rejects.toMatchObject({ code: 400 });
  });

  it('blocks modification of recommended_actions (read-only guard)', async () => {
    const runId = await seedRun();
    const itemId = await seedItem(runId);
    const { BatchRiskItem: SrvItem } = srv.entities;

    await expect(
      srv.run(UPDATE(SrvItem, itemId).with({ recommended_actions: '[]' }))
    ).rejects.toMatchObject({ code: 400 });
  });
});

// ─────────────────────────────────────────────────────────────────────────────
// assignItem
// ─────────────────────────────────────────────────────────────────────────────

describe('assignItem', () => {
  it('saves assigned_to and assignment_note correctly', async () => {
    const runId = await seedRun();
    const itemId = await seedItem(runId);

    const result = await srv.send('assignItem', {
      item_id: itemId,
      assigned_to: 'Alice',
      note: 'Urgent — redistribute ASAP',
    });
    expect(result.success).toBe(true);

    const row = await cds.db.run(SELECT.one.from(BatchRiskItem).where({ ID: itemId }));
    expect(row.assigned_to).toBe('Alice');
    expect(row.assignment_note).toBe('Urgent — redistribute ASAP');
  });

  it('clears assignment_note when note is omitted', async () => {
    const runId = await seedRun();
    const itemId = await seedItem(runId);

    await srv.send('assignItem', { item_id: itemId, assigned_to: 'Bob', note: 'some note' });
    await srv.send('assignItem', { item_id: itemId, assigned_to: 'Carol' });

    const row = await cds.db.run(SELECT.one.from(BatchRiskItem).where({ ID: itemId }));
    expect(row.assigned_to).toBe('Carol');
    expect(row.assignment_note).toBeNull();
  });

  it('returns 404 for unknown item_id', async () => {
    await expect(
      srv.send('assignItem', { item_id: cds.utils.uuid(), assigned_to: 'Dave' })
    ).rejects.toMatchObject({ code: 404 });
  });

  it('rejects when assigned_to is blank or missing', async () => {
    const runId = await seedRun();
    const itemId = await seedItem(runId);

    // CDS may return ASSERT_MANDATORY (from @mandatory annotation) or 400 (from handler)
    await expect(
      srv.send('assignItem', { item_id: itemId, assigned_to: '   ' })
    ).rejects.toBeTruthy();
  });
});

// ─────────────────────────────────────────────────────────────────────────────
// upsertReport (report-store-reader)
// ─────────────────────────────────────────────────────────────────────────────

describe('upsertReport', () => {
  it('inserts a new report with items and exceptions', async () => {
    const raw = makeReport();
    const inserted = await reader.upsertReport(raw, cds.db);
    expect(inserted).toBe(true);

    const report = await cds.db.run(SELECT.one.from(RunReport).where({ run_id: raw.run_id }));
    expect(report).toBeTruthy();
    expect(report.status).toBe('completed');
    expect(report.currency).toBe('EUR');

    const items = await cds.db.run(SELECT.from(BatchRiskItem).where({ run_ID: report.ID }));
    expect(items.length).toBe(2);
    const b001 = items.find((i) => i.batch_id === 'B001');
    expect(b001.risk_score).toBeCloseTo(82);
    expect(b001.confidence_level).toBe('High');
    expect(JSON.parse(b001.score_breakdown).expiry).toBe(40);

    const exceptions = await cds.db.run(
      SELECT.from(DataQualityException).where({ run_ID: report.ID })
    );
    expect(exceptions.length).toBe(1);
    expect(exceptions[0].issue_type).toBe('missing_sled');
  });

  it('skips duplicate run_id (idempotent)', async () => {
    const raw = makeReport();
    await reader.upsertReport(raw, cds.db);
    const secondInsert = await reader.upsertReport(raw, cds.db);
    expect(secondInsert).toBe(false);

    const reports = await cds.db.run(SELECT.from(RunReport).where({ run_id: raw.run_id }));
    expect(reports.length).toBe(1);
  });

  it('handles a report with no items or exceptions', async () => {
    const raw = makeReport({
      run_id: cds.utils.uuid(),
      batch_risk_items: [],
      exceptions: [],
    });
    await reader.upsertReport(raw, cds.db);

    const report = await cds.db.run(SELECT.one.from(RunReport).where({ run_id: raw.run_id }));
    const items = await cds.db.run(SELECT.from(BatchRiskItem).where({ run_ID: report.ID }));
    expect(items.length).toBe(0);
  });

  it('maps plants_covered array to comma-separated string', async () => {
    const raw = makeReport({
      run_id: cds.utils.uuid(),
      plants_covered: ['P1', 'P2', 'P3'],
    });
    await reader.upsertReport(raw, cds.db);

    const report = await cds.db.run(SELECT.one.from(RunReport).where({ run_id: raw.run_id }));
    expect(report.plants_covered).toBe('P1,P2,P3');
  });

  it('serialises score_breakdown object to JSON string in DB', async () => {
    const raw = makeReport({ run_id: cds.utils.uuid() });
    await reader.upsertReport(raw, cds.db);

    const report = await cds.db.run(SELECT.one.from(RunReport).where({ run_id: raw.run_id }));
    const items = await cds.db.run(SELECT.from(BatchRiskItem).where({ run_ID: report.ID }));
    const item = items.find((i) => i.batch_id === 'B001');
    const breakdown = JSON.parse(item.score_breakdown);
    expect(breakdown).toHaveProperty('expiry');
    expect(breakdown).toHaveProperty('bin_velocity');
  });
});
