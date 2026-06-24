import { useEffect, useState, useMemo } from 'react'
import {
  Title, Button, BusyIndicator, MessageStrip,
} from '@ui5/webcomponents-react'
import { AnalyticalTable } from '@ui5/webcomponents-react'
import { listRuns, listExceptions } from '../api.js'

export default function ExceptionsPage() {
  const [runs, setRuns] = useState([])
  const [exceptions, setExceptions] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    listRuns()
      .then((rs) => {
        setRuns(rs)
        if (rs.length > 0) {
          setLoading(true)
          return listExceptions(rs[0].ID)
        }
        return []
      })
      .then((excs) => { setExceptions(excs); setLoading(false) })
      .catch((e) => { setError(e.message); setLoading(false) })
  }, [])

  const columns = useMemo(() => [
    { Header: 'Batch #', accessor: 'batch_id', width: 120 },
    { Header: 'Material', accessor: 'material', width: 120 },
    { Header: 'Plant', accessor: 'plant', width: 90 },
    { Header: 'Issue Type', accessor: 'issue_type', width: 160 },
    { Header: 'Issue Detail', accessor: 'issue_detail', width: 400 },
  ], [])

  const exportCsv = () => {
    const header = ['Batch #', 'Material', 'Plant', 'Issue Type', 'Issue Detail']
    const rows = exceptions.map((e) => [
      e.batch_id, e.material, e.plant, e.issue_type, e.issue_detail,
    ])
    const csv = [header, ...rows]
      .map((r) => r.map((c) => `"${(c || '').replace(/"/g, '""')}"`).join(','))
      .join('\n')
    const blob = new Blob([csv], { type: 'text/csv' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'batch-expiry-exceptions.csv'
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="page-container">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
        <Title level="H3">Data Quality Exceptions</Title>
        <Button icon="download" onClick={exportCsv} disabled={exceptions.length === 0}>
          Export CSV
        </Button>
      </div>

      {error && <MessageStrip design="Negative" style={{ marginBottom: 12 }}>{error}</MessageStrip>}
      {runs.length === 0 && !loading && (
        <MessageStrip design="Information">No run reports found. Run the agent first.</MessageStrip>
      )}

      {loading ? (
        <BusyIndicator active size="Large" style={{ marginTop: 40 }} />
      ) : (
        <AnalyticalTable
          header={`Exceptions (${exceptions.length})`}
          data={exceptions}
          columns={columns}
          visibleRows={25}
          minRows={5}
          noDataText="No exceptions in the latest run."
        />
      )}
    </div>
  )
}
