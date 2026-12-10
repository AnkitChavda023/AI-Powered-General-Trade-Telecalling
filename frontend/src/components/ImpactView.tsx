import { Fragment, useEffect, useState } from 'react'
import { api, inr, type Outcomes } from '../api'
import OutcomesView from './OutcomesView'
import { Card } from './common'

function brandOf(product: string) {
  return product.startsWith('Set Wet') ? 'Set Wet' : product.split(' ')[0]
}

function average(values: number[]) {
  return values.length ? values.reduce((a, b) => a + b, 0) / values.length : 0
}

interface Lever {
  name: string
  how: string
  value: string
  detail: string
}

function levers(data: Outcomes): Lever[] {
  const k = data.kpis
  const brandsPerOrder = average(data.orders.map((o) => new Set(o.lines.map((l) => brandOf(l.product))).size))
  const seconds = average(data.calls.map((c) => c.duration_s))
  return [
    { name: 'Retailer engagement', how: 'Right time, right language, remembers history', value: `${k.calls} calls`, detail: `${k.callbacks} callbacks scheduled` },
    { name: 'Calling productivity', how: 'Many calls in parallel, humans handle exceptions', value: `${Math.round(seconds)} s per call`, detail: `${k.escalations} escalations to humans` },
    { name: 'Order conversion', how: 'Calls when due, anchors on last order', value: `${k.conversion_pct}%`, detail: `${k.orders} orders from ${k.calls} calls` },
    { name: 'Average order value', how: 'Right quantities plus one cross-sell', value: inr(k.aov_inr), detail: `${inr(k.order_value_inr)} total order value` },
    { name: 'Assortment penetration', how: 'Suggests brands the store does not stock yet', value: `${brandsPerOrder.toFixed(1)} brands per order`, detail: `${k.lines_per_order} lines per order · ${k.cross_sell_lines} cross-sell lines` },
    { name: 'Cost per order', how: 'Low call cost spread over more orders', value: inr(k.llm_cost_per_order_inr), detail: 'AI cost only, telephony and speech excluded' },
  ]
}

export default function ImpactView() {
  const [data, setData] = useState<Outcomes | null>(null)
  const [open, setOpen] = useState<string | null>(null)

  useEffect(() => {
    api.outcomes(false).then(setData).catch(() => setData(null))
  }, [])

  return (
    <>
      <div className="page-head">
        <h1>Results and impact</h1>
      </div>
      <Card title="Impact scorecard">
        <div className="table-wrap">
          <table className="t">
            <tbody>
              {(data ? levers(data) : []).map((l) => (
                <Fragment key={l.name}>
                  <tr className="clickable" onClick={() => setOpen(open === l.name ? null : l.name)}>
                    <td style={{ fontWeight: 700 }}>{l.name}</td>
                    <td className="muted">{l.how}</td>
                    <td style={{ fontWeight: 800, fontSize: 17 }}>{l.value}</td>
                    <td className="chev">{open === l.name ? '⌃' : '⌄'}</td>
                  </tr>
                  {open === l.name && (
                    <tr>
                      <td colSpan={4} className="muted">
                        {l.detail}
                      </td>
                    </tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
          {!data && <div className="empty">Loading…</div>}
        </div>
      </Card>
      <div className="page-head" style={{ marginTop: 32 }}>
        <h1>Calls and records</h1>
      </div>
      <OutcomesView />
    </>
  )
}
