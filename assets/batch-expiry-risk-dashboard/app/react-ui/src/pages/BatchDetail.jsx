import { useEffect, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import {
  Card, CardHeader, Title, Text, Button, Tag, Label,
  FlexBox, Input, TextArea, Dialog, Bar, MessageStrip,
  BusyIndicator,
} from '@ui5/webcomponents-react'
import RiskBadge from '../components/RiskBadge.jsx'
import ScoreBreakdownChart from '../components/ScoreBreakdownChart.jsx'
import { getItem, markActioned, assignItem } from '../api.js'

const ACTION_LABELS = {
  redistribution: 'Redistribution',
  channel_reallocation: 'Channel Reallocation',
  markdown: 'Markdown',
  return_to_vendor: 'Return to Vendor',
  disposal: 'Disposal',
}

const CONFIDENCE_COLORS = { High: '8', Medium: '6', Low: '2' }

export default function BatchDetail() {
  const { itemId } = useParams()
  const navigate = useNavigate()
  const [item, setItem] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [success, setSuccess] = useState(null)

  // Assignment state
  const [assignedTo, setAssignedTo] = useState('')
  const [assignNote, setAssignNote] = useState('')
  const [assigning, setAssigning] = useState(false)

  // Actioned dialog
  const [actionedDialogOpen, setActionedDialogOpen] = useState(false)
  const [actioning, setActioning] = useState(false)

  const load = () => {
    setLoading(true)
    getItem(itemId)
      .then((d) => {
        setItem(d)
        setAssignedTo(d.assigned_to || '')
        setAssignNote(d.assignment_note || '')
        setLoading(false)
      })
      .catch((e) => { setError(e.message); setLoading(false) })
  }

  useEffect(() => { load() }, [itemId])

  const handleAssign = async () => {
    if (!assignedTo.trim()) return
    setAssigning(true)
    try {
      await assignItem(itemId, assignedTo.trim(), assignNote)
      setSuccess(`Assigned to ${assignedTo.trim()}`)
      load()
    } catch (e) {
      setError(e.message)
    } finally {
      setAssigning(false)
    }
  }

  const handleMarkActioned = async () => {
    setActioning(true)
    setActionedDialogOpen(false)
    try {
      await markActioned(itemId)
      setSuccess('Item marked as actioned')
      load()
    } catch (e) {
      setError(e.message)
    } finally {
      setActioning(false)
    }
  }

  const copyToClipboard = (text) => {
    navigator.clipboard.writeText(text).catch(() => {})
  }

  let actions = []
  let drafts = {}
  if (item) {
    try { actions = JSON.parse(item.recommended_actions || '[]') } catch {}
    try { drafts = JSON.parse(item.draft_artefacts || '{}') } catch {}
  }

  if (loading) return <BusyIndicator active size="Large" style={{ margin: 40 }} />

  if (!item) return (
    <div className="page-container">
      <MessageStrip design="Negative">Item not found.</MessageStrip>
      <Button onClick={() => navigate('/')} style={{ marginTop: 12 }}>Back to Dashboard</Button>
    </div>
  )

  return (
    <div className="page-container">
      <FlexBox style={{ marginBottom: 12, alignItems: 'center', gap: 12 }}>
        <Button design="Transparent" icon="nav-back" onClick={() => navigate('/')}>Back</Button>
        <Title level="H3">Batch Detail — {item.batch_id}</Title>
      </FlexBox>

      {error && <MessageStrip design="Negative" onClose={() => setError(null)} style={{ marginBottom: 8 }}>{error}</MessageStrip>}
      {success && <MessageStrip design="Positive" onClose={() => setSuccess(null)} style={{ marginBottom: 8 }}>{success}</MessageStrip>}

      {item.actioned && (
        <MessageStrip design="Positive" style={{ marginBottom: 8 }}>
          This item has been actioned on {item.actioned_at ? new Date(item.actioned_at).toLocaleString() : '(date unknown)'}.
        </MessageStrip>
      )}

      {/* ── Identity Block ── */}
      <Card style={{ marginBottom: 12 }}>
        <CardHeader titleText="Batch Identity" />
        <FlexBox wrap="Wrap" style={{ padding: '12px 16px', gap: 20 }}>
          {[
            ['Batch #', item.batch_id],
            ['Material', item.material],
            ['Description', item.description],
            ['Plant', item.plant],
            ['Storage Location', item.storage_location],
            ['Bin', item.bin],
          ].map(([label, val]) => (
            <div key={label} style={{ minWidth: 140 }}>
              <Label>{label}</Label>
              <Text>{val || '—'}</Text>
            </div>
          ))}
        </FlexBox>
      </Card>

      {/* ── Risk Metrics ── */}
      <Card style={{ marginBottom: 12 }}>
        <CardHeader
          titleText="Risk Metrics"
          action={
            <Tag colorScheme={CONFIDENCE_COLORS[item.confidence_level] || '1'}>
              {item.confidence_level || 'Unknown'} Confidence
            </Tag>
          }
        />
        <FlexBox wrap="Wrap" style={{ padding: '12px 16px', gap: 20 }}>
          {[
            ['Risk Score', <RiskBadge score={item.risk_score} key="rs" />],
            ['Risk Qty', `${item.risk_qty ?? '—'} ${item.uom || ''}`],
            ['Unit Value', item.unit_value != null ? `${Number(item.unit_value).toLocaleString()}` : '—'],
            ['Total Exposure', item.total_exposure != null ? `${Number(item.total_exposure).toLocaleString()}` : '—'],
            ['SLED', item.sled || '—'],
            ['Days to Expiry', item.days_to_expiry ?? '—'],
            ['IBP Forecast Confidence', item.ibp_forecast_confidence || '—'],
          ].map(([label, val]) => (
            <div key={label} style={{ minWidth: 140 }}>
              <Label>{label}</Label>
              <div><Text>{val}</Text></div>
            </div>
          ))}
        </FlexBox>
        <div style={{ padding: '0 16px 16px' }}>
          <Label>Score Breakdown</Label>
          <ScoreBreakdownChart scoreBdownJson={item.score_breakdown} />
        </div>
      </Card>

      {/* ── Recommended Actions ── */}
      <Card style={{ marginBottom: 12 }}>
        <CardHeader titleText="Recommended Actions" />
        <div style={{ padding: '12px 16px' }}>
          {actions.length === 0 && <Text>No recommended actions.</Text>}
          {actions.map((act, idx) => {
            const label = ACTION_LABELS[act.action] || act.action
            const draft = drafts[act.action]
            return (
              <div key={idx} style={{ marginBottom: 20 }}>
                <FlexBox style={{ alignItems: 'center', gap: 10, marginBottom: 6 }}>
                  <Tag colorScheme={idx === 0 ? '1' : '6'}>{idx + 1}. {label}</Tag>
                  <Text style={{ fontSize: '0.9rem' }}>{act.summary || act.rationale || ''}</Text>
                </FlexBox>
                {draft && (
                  <div>
                    <div className="draft-label">DRAFT — requires human approval before action</div>
                    <div className="draft-box">{draft}</div>
                    <Button
                      design="Transparent"
                      icon="copy"
                      style={{ marginTop: 4 }}
                      onClick={() => copyToClipboard(draft)}
                    >
                      Copy Draft
                    </Button>
                  </div>
                )}
              </div>
            )
          })}
        </div>
      </Card>

      {/* ── Assignment ── */}
      <Card style={{ marginBottom: 12 }}>
        <CardHeader titleText="Assignment" />
        <div style={{ padding: '12px 16px' }}>
          <FlexBox style={{ gap: 12, alignItems: 'flex-end', flexWrap: 'wrap' }}>
            <div>
              <Label required>Assign To</Label>
              <Input
                value={assignedTo}
                onInput={(e) => setAssignedTo(e.target.value)}
                placeholder="Planner name / email"
                style={{ minWidth: 200 }}
              />
            </div>
            <div style={{ flex: 1 }}>
              <Label>Note</Label>
              <TextArea
                value={assignNote}
                onInput={(e) => setAssignNote(e.target.value)}
                placeholder="Optional assignment note"
                rows={2}
                style={{ width: '100%' }}
              />
            </div>
            <Button
              design="Emphasized"
              onClick={handleAssign}
              disabled={assigning || !assignedTo.trim()}
            >
              {assigning ? 'Saving…' : 'Save Assignment'}
            </Button>
          </FlexBox>

          <div style={{ marginTop: 16 }}>
            <Button
              design={item.actioned ? 'Default' : 'Negative'}
              disabled={item.actioned || actioning}
              onClick={() => setActionedDialogOpen(true)}
            >
              {item.actioned ? '✓ Actioned' : 'Mark as Actioned'}
            </Button>
            {!item.actioned && (
              <Text style={{ marginLeft: 12, color: '#888', fontSize: '0.82rem' }}>
                Confirmation required. This action is irreversible.
              </Text>
            )}
          </div>
        </div>
      </Card>

      {/* ── Actioned Confirmation Dialog ── */}
      <Dialog
        open={actionedDialogOpen}
        headerText="Confirm Action"
        onAfterClose={() => setActionedDialogOpen(false)}
        footer={
          <Bar
            endContent={
              <FlexBox style={{ gap: 8 }}>
                <Button design="Emphasized" onClick={handleMarkActioned}>Confirm</Button>
                <Button design="Transparent" onClick={() => setActionedDialogOpen(false)}>Cancel</Button>
              </FlexBox>
            }
          />
        }
      >
        <div style={{ padding: '16px 24px' }}>
          <Text>
            Are you sure you want to mark batch <strong>{item.batch_id}</strong> as actioned?
            This will record the current timestamp and cannot be undone.
          </Text>
        </div>
      </Dialog>
    </div>
  )
}
