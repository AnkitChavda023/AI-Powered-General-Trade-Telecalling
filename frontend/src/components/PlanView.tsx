import { useEffect, useMemo, useState } from 'react'
import { api, inr, type PlanRow } from '../api'
import { Card, StatusBadge } from './common'

const FILTERS = ['CALL', 'CALLBACK', 'NOT_DUE', 'EXCLUDED', 'ALL'] as const

export default function PlanView({ onCall }: { onCall: (id: string) => void }) {
  const [rows, setRows] = useState<PlanRow[]>([])
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>('CALL')
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => {
    api.plan().then(setRows).catch((e: Error) => setErr(e.message))
  }, [])

  const counts = useMemo(() => {
    const c: Record<string, number> = { ALL: rows.length }
    rows.forEach((r) => (c[r.status] = (c[r.status] ?? 0) + 1))
    return c
  }, [rows])
  const shown = rows.filter((r) => filter === 'ALL' || r.status === filter)

  return (
    <>
      {err && <div className="banner bad">{err}</div>}
      <div className="toolbar">
        {FILTERS.map((f) => (
          <button key={f} className={`tab ${filter === f ? 'active' : ''}`} onClick={() => setFilter(f)}>
            {f.replace('_', ' ')} ({counts[f] ?? 0})
          </button>
        ))}
      </div>
      <Card title={`Call plan · ${shown.length} retailers`}>
        <div className="table-wrap">
          <table className="t">
            <thead>
              <tr>
                <th>Retailer</th>
                <th>Language</th>
                <th>Window</th>
                <th>Status</th>
                <th className="num">Priority</th>
                <th className="num">Last order</th>
                <th className="num">Typical</th>
                <th>Why</th>
                <th>Top items</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.retailer_id}>
                  <td>
                    <b>
                      {r.retailer_id} · {r.retailer_name}
                    </b>
                    <div className="muted">
                      {r.city} · {r.outlet_type} · {r.distributor_id}
                    </div>
                  </td>
                  <td>{r.language}</td>
                  <td className="mono">{r.calling_window}</td>
                  <td>
                    <StatusBadge status={r.status} />
                  </td>
                  <td className="num">{r.priority.toFixed(2)}</td>
                  <td className="num">
                    {r.days_since_last_order}d / {r.purchase_frequency_days}d
                  </td>
                  <td className="num">{inr(r.typical_order_value_inr)}</td>
                  <td style={{ maxWidth: 280 }}>{r.exclusion_reason ?? r.reasons.join('; ')}</td>
                  <td style={{ maxWidth: 240 }} className="muted">
                    {r.top_skus.join(', ')}
                  </td>
                  <td>
                    <button className="btn sm" disabled={r.dnc} onClick={() => onCall(r.retailer_id)}>
                      Simulate call
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </>
  )
}
