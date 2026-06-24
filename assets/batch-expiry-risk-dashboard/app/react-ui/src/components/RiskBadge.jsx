/**
 * RiskBadge — colour-coded risk score pill.
 * ≥70 = red, 40–69 = amber, <40 = green
 */
export default function RiskBadge({ score }) {
  if (score == null) return <span>—</span>
  const s = Number(score)
  const cls = s >= 70 ? 'risk-badge-red' : s >= 40 ? 'risk-badge-amber' : 'risk-badge-green'
  return <span className={cls}>{s.toFixed(1)}</span>
}
