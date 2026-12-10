import { useEffect, useState } from 'react'
import { api } from '../api'
import { Card } from './common'

export default function DataView() {
  const [q, setQ] = useState<{ row_counts: Record<string, number>; issues: string[]; notes: string[] } | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => {
    api.dataQuality().then(setQ).catch((e: Error) => setErr(e.message))
  }, [])
  if (err) return <div className="banner bad">{err}</div>
  if (!q) return <div className="empty">Loading…</div>
  return (
    <div className="grid2">
      <Card title="Sheets loaded">
        <table className="t">
          <tbody>
            {Object.entries(q.row_counts).map(([k, v]) => (
              <tr key={k}>
                <td>{k}</td>
                <td className="num">{v}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <Card title="Data findings & how the agent handles them">
        <div className="card-b">
          <ul style={{ margin: 0, paddingLeft: 18, lineHeight: 1.6 }}>
            {q.issues.map((i) => (
              <li key={i}>{i}</li>
            ))}
            {q.notes.map((n) => (
              <li key={n} className="muted">
                {n}
              </li>
            ))}
          </ul>
        </div>
      </Card>
    </div>
  )
}
