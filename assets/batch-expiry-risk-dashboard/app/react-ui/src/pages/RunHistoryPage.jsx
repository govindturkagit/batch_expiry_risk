import { useEffect, useState, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Title, Tag, BusyIndicator, MessageStrip, Text,
} from '@ui5/webcomponents-react'
import { AnalyticalTable } from '@ui5/webcomponents-react'
import { listRuns } from '../api.js'

export default function RunHistoryPage() {
  const navigate = useNavigate()
  const [runs, setRuns] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    listRuns()
      .then((rs) => { setRuns(rs); setLoading(false) })
      .catch((e) => { setError(e.message); setLoading(false) })
  }, [])

  const columns = useMemo(() => [
    { Header: 'Run ID', accessor: 'run_id', width: 200, Cell: ({ value }) => value ? value.slice(0, 16) + '…' : '—' },
    {
      Header: 'Timestamp',
      accessor: 'timestamp',
      width: 180,
      Cell: ({ value }) => value ? new Date(value).toLocaleString() : '—',
    },
    { Header: 'Plants', accessor: 'plants_covered', width: 160 },
    { Header: 'Batches Scanned', accessor: 'total_batches_scanned', width: 130 },
    { Header: 'At Risk', accessor: 'total_at_risk', width: 90 },
    {
      Header: 'Total Exposure',
      accessor: 'total_financial_exposure',
      width: 140,
      Cell: ({ row }) =>
        row.original.total_financial_exposure != null
          ? `${Number(row.original.total_financial_exposure).toLocaleString()} ${row.original.currency || ''}`
          : '—',
    },
    {
      Header: 'Status',
      accessor: 'status',
      width: 110,
      Cell: ({ value }) => (
        <Tag colorScheme={value === 'completed' ? '8' : '2'}>{value || '—'}</Tag>
      ),
    },
  ], [])

  const handleRowClick = (e) => {
    const row = e?.detail?.row?.original
    if (row) navigate('/', { state: { runId: row.ID } })
  }

  return (
    <div className="page-container">
      <Title level="H3" style={{ marginBottom: 12 }}>Run History</Title>

      {error && <MessageStrip design="Negative" style={{ marginBottom: 12 }}>{error}</MessageStrip>}

      {loading ? (
        <BusyIndicator active size="Large" style={{ marginTop: 40 }} />
      ) : (
        <AnalyticalTable
          header={`Past Runs (${runs.length})`}
          data={runs}
          columns={columns}
          visibleRows={25}
          minRows={5}
          onRowClick={handleRowClick}
          style={{ cursor: 'pointer' }}
          noDataText="No run history available."
        />
      )}
    </div>
  )
}
