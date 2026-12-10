import { useCallback, useEffect, useState } from 'react'
import { api, inr, type Outcomes } from '../api'
import { Card, JsonView, OutcomeBadge } from './common'

const SECTIONS = ['orders', 'calls', 'callbacks', 'complaints', 'escalations', 'dnc_updates', 'insights'] as const
type Section = (typeof SECTIONS)[number]

export default function OutcomesView() {
  const [data, setData] = useState<Outcomes | null>(null)
  const [withScenarios, setWithScenarios] = useState(false)
  const [section, setSection] = useState<Section>('orders')
  const [detail, setDetail] = useState<Record<string, unknown> | null>(null)
  const [err, setErr] = useState<string | null>(null)

  const load = useCallback(() => {
    api.outcomes(withScenarios).then(setData).catch((e: Error) => setErr(e.message))
  }, [withScenarios])
  useEffect(load, [load])

  const resetDemo = async () => {
    if (!window.confirm('Reload master data from Excel and delete all call outcomes?')) return
    await api.reset()
    setDetail(null)
    load()
  }

  if (!data) return <div className="empty">{err ?? 'Loading…'}</div>
  const k = data.kpis
  const tiles: [string, string][] = [
    ['Calls', String(k.calls)],
    ['Orders', String(k.orders)],
    ['Conversion', `${k.conversion_pct}%`],
    ['Order value', inr(k.order_value_inr)],
    ['Avg order value', inr(k.aov_inr)],
    ['Lines / order', String(k.lines_per_order)],
    ['Cross-sell lines', String(k.cross_sell_lines)],
    ['Callbacks', String(k.callbacks)],
    ['Escalations', String(k.escalations)],
    ['LLM cost / order', inr(k.llm_cost_per_order_inr)],
  ]

  return (
    <>
      <div className="toolbar">
        <button className="btn" onClick={load}>
          Refresh
        </button>
        <label className="muted">
          <input type="checkbox" checked={withScenarios} onChange={(e) => setWithScenarios(e.target.checked)} /> include
          scenario-test calls
        </label>
        <span style={{ flex: 1 }} />
        <button className="btn danger sm" onClick={resetDemo}>
          Reset demo data
        </button>
      </div>
      <div className="kpis">
        {tiles.map(([l, v]) => (
          <div key={l} className="card kpi">
            <div className="v">{v}</div>
            <div className="l">{l}</div>
          </div>
        ))}
      </div>
      <div className="grid2">
        <Card title="Records">
          <div className="subtabs">
            {SECTIONS.map((s) => (
              <button key={s} className={`tab ${section === s ? 'active' : ''}`} onClick={() => setSection(s)}>
                {s.replace('_', ' ')} ({(data[s] as unknown[]).length})
              </button>
            ))}
          </div>
          <div className="table-wrap" style={{ maxHeight: 560 }}>
            {section === 'orders' && (
              <table className="t">
                <thead>
                  <tr>
                    <th>Order</th>
                    <th>Retailer</th>
                    <th className="num">Lines</th>
                    <th className="num">Total</th>
                    <th>OMS</th>
                  </tr>
                </thead>
                <tbody>
                  {data.orders.map((o) => (
                    <tr key={o.order_id} style={{ cursor: 'pointer' }} onClick={() => setDetail(o)}>
                      <td className="mono">{o.order_id}</td>
                      <td>
                        {o.retailer_id} · {o.retailer_name}
                      </td>
                      <td className="num">{o.lines.length}</td>
                      <td className="num">{inr(o.total_value)}</td>
                      <td>
                        <span className="badge ok">{o.oms_ack?.status ?? 'sent'}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {section === 'calls' && (
              <table className="t">
                <thead>
                  <tr>
                    <th>Call</th>
                    <th>Outcome</th>
                    <th className="num">Turns</th>
                    <th className="num">Secs</th>
                    <th>Summary</th>
                  </tr>
                </thead>
                <tbody>
                  {data.calls.map((c) => (
                    <tr
                      key={c.call_id}
                      style={{ cursor: 'pointer' }}
                      onClick={() => api.callDetail(c.call_id).then(setDetail)}
                    >
                      <td className="mono">
                        {c.call_id}
                        {c.scenario_id && <div className="badge">{c.scenario_id}</div>}
                      </td>
                      <td>
                        <OutcomeBadge code={c.outcome_code} />
                      </td>
                      <td className="num">{c.turns}</td>
                      <td className="num">{c.duration_s}</td>
                      <td>{c.summary}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {section !== 'orders' && section !== 'calls' && (
              <table className="t">
                <tbody>
                  {(data[section] as Record<string, unknown>[]).map((r, i) => (
                    <tr key={i} style={{ cursor: 'pointer' }} onClick={() => setDetail(r)}>
                      <td className="mono">{String(r.retailer_id)}</td>
                      <td>{String(r.reason ?? r.requested_time ?? r.category ?? '')}</td>
                      <td>{String(r.description ?? r.summary ?? r.text ?? '')}</td>
                      <td>{r.status ? <span className="badge">{String(r.status)}</span> : null}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {(data[section] as unknown[]).length === 0 && <div className="empty">Nothing yet.</div>}
          </div>
        </Card>
        <Card title="Detail (structured record)">
          {detail ? <JsonView value={detail} /> : <div className="empty">Select a row</div>}
        </Card>
      </div>
    </>
  )
}
