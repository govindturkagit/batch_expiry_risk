import { useEffect, useState, useMemo, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Card, CardHeader, Title, Text, Select, Option, Tag,
  FlexBox, Button, BusyIndicator, MessageStrip,
  Label,
} from '@ui5/webcomponents-react'
import { AnalyticalTable } from '@ui5/webcomponents-react'
import RiskBadge from '../components/RiskBadge.jsx'
import { listRuns, listItems } from '../api.js'

const PAGE_SIZE = 25

export default function DashboardHome() {
  const navigate = useNavigate()
  const [runs, setRuns] = useState([])
  const [selectedRunIdx, setSelectedRunIdx] = useState(0)
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  // Filters
  const [filterPlant, setFilterPlant] = useState('')
  const [filterAction, setFilterAction] = useState('')
  const [filterConfidence, setFilterConfidence] = useState('')
  const [filterAssignedTo, setFilterAssignedTo] = useState('')
  const [filterActioned, setFilterActioned] = useState('')

  // Load runs on mount
  useEffect(() => {
    listRuns()
      .then(setRuns)
      .catch((e) => setError(e.message))
  }, [])

  // Load items when selected run changes
  const selectedRun = runs[selectedRunIdx]
  useEffect(() => {
    if (!selectedRun) return
    setLoading(true)
    setError(null)
    listItems(selectedRun.ID)
      .then((data) => { setItems(data); setLoading(false) })
      .catch((e) => { setError(e.message); setLoading(false) })
  }, [selectedRun])

  // Filter logic
  const filteredItems = useMemo(() => {
    return items.filter((item) => {
      if (filterPlant && item.plant !== filterPlant) return false
      if (filterConfidence && item.confidence_level !== filterConfidence) return false
      if (filterAssignedTo && !(item.assigned_to || '').toLowerCase().includes(filterAssignedTo.toLowerCase())) return false
      if (filterActioned === 'yes' && !item.actioned) return false
      if (filterActioned === 'no' && item.actioned) return false
      if (filterAction) {
        try {
          const acts = JSON.parse(item.recommended_actions || '[]')
          const primary = acts[0]?.action || ''
          if (!primary.toLowerCase().includes(filterAction.toLowerCase())) return false
        } catch { return true }
      }
      return true
    })
  }, [items, filterPlant, filterAction, filterConfidence, filterAssignedTo, filterActioned])

  // Unique plant list for filter
  const plantOptions = useMemo(() => [...new Set(items.map((i) => i.plant).filter(Boolean))], [items])

  const columns = useMemo(() => [
    {
      Header: 'Risk Score',
      accessor: 'risk_score',
      width: 95,
      Cell: ({ value }) => <RiskBadge score={value} />,
    },
    { Header: 'Batch #', accessor: 'batch_id', width: 110 },
    { Header: 'Material', accessor: 'material', width: 110 },
    { Header: 'Description', accessor: 'description', width: 180 },
    {
      Header: 'Plant / Bin',
      accessor: 'plant',
      width: 120,
      Cell: ({ row }) => `${row.original.plant || ''}${row.original.bin ? ' / ' + row.original.bin : ''}`,
    },
    {
      Header: 'Risk Qty',
      accessor: 'risk_qty',
      width: 95,
      Cell: ({ row }) => `${row.original.risk_qty ?? ''} ${row.original.uom || ''}`,
    },
    {
      Header: 'Exposure',
      accessor: 'total_exposure',
      width: 110,
      Cell: ({ row }) =>
        row.original.total_exposure != null
          ? `${Number(row.original.total_exposure).toLocaleString()} ${row.original.currency || ''}`
          : '—',
    },
    { Header: 'SLED', accessor: 'sled', width: 100 },
    { Header: 'Days to Exp.', accessor: 'days_to_expiry', width: 100 },
    {
      Header: 'Primary Action',
      accessor: 'recommended_actions',
      width: 160,
      Cell: ({ value }) => {
        try {
          const acts = JSON.parse(value || '[]')
          return acts[0]?.action || '—'
        } catch { return '—' }
      },
    },
    { Header: 'Confidence', accessor: 'confidence_level', width: 100 },
    { Header: 'Assigned To', accessor: 'assigned_to', width: 110 },
    {
      Header: 'Actioned',
      accessor: 'actioned',
      width: 80,
      Cell: ({ value }) => value ? '✓' : '',
    },
  ], [])

  const handleRowClick = useCallback((e) => {
    const row = e?.detail?.row?.original
    if (row?.ID) navigate(`/batch/${row.ID}`)
  }, [navigate])

  const fmtCurrency = (val, cur) =>
    val != null ? `${Number(val).toLocaleString()} ${cur || ''}` : '—'

  return (
    <div className="page-container">
      {error && <MessageStrip design="Negative" style={{ marginBottom: 12 }}>{error}</MessageStrip>}

      {/* ── Summary Card ── */}
      {selectedRun && (
        <Card>
          <CardHeader
            titleText={`Run: ${selectedRun.run_id?.slice(0, 8)}…`}
            subtitleText={selectedRun.timestamp ? new Date(selectedRun.timestamp).toLocaleString() : ''}
            action={
              <Tag colorScheme={selectedRun.status === 'completed' ? '8' : '2'}>
                {selectedRun.status || 'unknown'}
              </Tag>
            }
          />
          <FlexBox wrap="Wrap" style={{ padding: '12px 16px', gap: '24px' }}>
            <div>
              <Label>Plants Covered</Label>
              <Text>{selectedRun.plants_covered || '—'}</Text>
            </div>
            <div>
              <Label>Scan Horizon</Label>
              <Text>{selectedRun.scan_horizon != null ? `${selectedRun.scan_horizon} days` : '—'}</Text>
            </div>
            <div>
              <Label>Batches Scanned</Label>
              <Text>{selectedRun.total_batches_scanned ?? '—'}</Text>
            </div>
            <div>
              <Label>At-Risk Batches</Label>
              <Text style={{ fontWeight: 'bold', color: 'var(--sapNegativeColor)' }}>
                {selectedRun.total_at_risk ?? '—'}
              </Text>
            </div>
            <div>
              <Label>Total Exposure</Label>
              <Text style={{ fontWeight: 'bold' }}>
                {fmtCurrency(selectedRun.total_financial_exposure, selectedRun.currency)}
              </Text>
            </div>
          </FlexBox>
          {selectedRun.failure_reason && (
            <MessageStrip design="Negative" style={{ margin: '0 16px 12px' }}>
              {selectedRun.failure_reason}
            </MessageStrip>
          )}
        </Card>
      )}

      {/* ── Run Selector + Filters ── */}
      <FlexBox wrap="Wrap" style={{ marginTop: 12, gap: 12, alignItems: 'flex-end' }}>
        <div>
          <Label>Run</Label>
          <Select
            style={{ minWidth: 280 }}
            onChange={(e) => setSelectedRunIdx(Number(e.detail.selectedOption.dataset.idx))}
          >
            {runs.map((r, idx) => (
              <Option key={r.ID} data-idx={idx}>
                {r.timestamp ? new Date(r.timestamp).toLocaleString() : r.run_id}
                {' — '}{r.status}
              </Option>
            ))}
          </Select>
        </div>
        <div>
          <Label>Plant</Label>
          <Select style={{ minWidth: 120 }} onChange={(e) => setFilterPlant(e.detail.selectedOption.value)}>
            <Option value="">All</Option>
            {plantOptions.map((p) => <Option key={p} value={p}>{p}</Option>)}
          </Select>
        </div>
        <div>
          <Label>Confidence</Label>
          <Select style={{ minWidth: 110 }} onChange={(e) => setFilterConfidence(e.detail.selectedOption.value)}>
            <Option value="">All</Option>
            <Option value="High">High</Option>
            <Option value="Medium">Medium</Option>
            <Option value="Low">Low</Option>
          </Select>
        </div>
        <div>
          <Label>Actioned</Label>
          <Select style={{ minWidth: 100 }} onChange={(e) => setFilterActioned(e.detail.selectedOption.value)}>
            <Option value="">All</Option>
            <Option value="no">No</Option>
            <Option value="yes">Yes</Option>
          </Select>
        </div>
      </FlexBox>

      {/* ── Risk Table ── */}
      <div className="section-gap">
        {loading ? (
          <BusyIndicator active size="Large" style={{ marginTop: 40 }} />
        ) : (
          <AnalyticalTable
            header={`At-Risk Batches (${filteredItems.length})`}
            data={filteredItems}
            columns={columns}
            visibleRows={PAGE_SIZE}
            minRows={5}
            sortable
            onRowClick={handleRowClick}
            style={{ cursor: 'pointer' }}
            noDataText={runs.length === 0 ? 'No run reports found. Run the agent first.' : 'No items match current filters.'}
          />
        )}
      </div>
    </div>
  )
}
