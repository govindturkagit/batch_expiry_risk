/**
 * ScoreBreakdownChart — horizontal bar chart showing risk score component contributions.
 * Uses plain div bars (no external chart lib required).
 */
export default function ScoreBreakdownChart({ scoreBdownJson }) {
  let data = {}
  try {
    data = typeof scoreBdownJson === 'string' ? JSON.parse(scoreBdownJson) : (scoreBdownJson || {})
  } catch {
    return <p style={{ color: '#888' }}>Score breakdown not available.</p>
  }

  const labels = {
    expiry: 'Days to Expiry',
    exposure: 'Financial Exposure',
    value: 'Unit Value',
    bin_velocity: 'Bin Velocity',
  }

  const entries = Object.entries(data).filter(([k]) => labels[k] || true)
  if (entries.length === 0) return <p style={{ color: '#888' }}>No breakdown data.</p>

  const maxVal = Math.max(...entries.map(([, v]) => Number(v) || 0), 1)

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', marginTop: '8px' }}>
      {entries.map(([key, val]) => {
        const pct = Math.min(100, ((Number(val) || 0) / maxVal) * 100)
        return (
          <div key={key} style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <div style={{ width: '140px', textAlign: 'right', fontSize: '0.82rem', color: '#444', flexShrink: 0 }}>
              {labels[key] || key}
            </div>
            <div style={{ flex: 1, background: '#e8e8e8', borderRadius: '4px', height: '18px', position: 'relative' }}>
              <div
                style={{
                  width: `${pct}%`,
                  background: pct >= 70 ? '#b00' : pct >= 40 ? '#e9730c' : '#107e3e',
                  height: '100%',
                  borderRadius: '4px',
                  transition: 'width 0.3s ease',
                }}
              />
            </div>
            <div style={{ width: '36px', fontSize: '0.82rem', fontWeight: 'bold', flexShrink: 0 }}>
              {Number(val).toFixed(1)}
            </div>
          </div>
        )
      })}
    </div>
  )
}
