import { useEffect, useMemo, useState } from 'react'
import { api, inr, type RetailerDetail, type RetailerRow } from '../api'
import { Card } from './common'

function statusTag(r: RetailerRow) {
  if (r.dnc) return <span className="badge bad">Do not call</span>
  if (r.status === 'CALLBACK') return <span className="badge accent">Call back</span>
  if (r.eligible) return <span className="badge ok">Due</span>
  return null
}

function initials(name: string) {
  const words = name.split(' ').filter(Boolean)
  return (words[0]?.[0] ?? '') + (words[1]?.[0] ?? '')
}

function plainReason(reason: string) {
  const cycle = reason.match(/^last order (\d+)d ago vs (\d+)d cycle/)
  if (cycle) return `Last order was ${cycle[1]} days ago. This shop usually orders every ${cycle[2]} days.`
  if (reason.startsWith('callback requested')) return 'The shop asked us to call back.'
  if (reason.startsWith('cross-sell: ')) return `Chance to sell more: ${reason.slice(12)}`
  return reason
}

function stockTag(status: string, units: number) {
  if (units <= 0) return <span className="badge bad">Out of stock</span>
  if (status === 'Low stock') return <span className="badge warn">Only {units} left</span>
  return <span className="badge ok">In stock</span>
}

type Filter = 'due' | 'callback' | 'all'

export function StoreList({ selected, onCall }: { selected: string | null; onCall: (id: string) => void }) {
  const [retailers, setRetailers] = useState<RetailerRow[] | null>(null)
  const [q, setQ] = useState('')
  const [filter, setFilter] = useState<Filter>('due')
  const [language, setLanguage] = useState('')

  useEffect(() => {
    api.retailers().then(setRetailers).catch(() => setRetailers([]))
  }, [])

  const rows = useMemo(() => retailers ?? [], [retailers])
  const matches: Record<Filter, (r: RetailerRow) => boolean> = {
    due: (r) => r.eligible,
    callback: (r) => r.status === 'CALLBACK',
    all: () => true,
  }
  const filters: { id: Filter; label: string }[] = [
    { id: 'due', label: 'Due today' },
    { id: 'callback', label: 'Call back' },
    { id: 'all', label: 'All stores' },
  ]
  const languages = [...new Set(rows.map((r) => r.language))].sort()
  const search = q.trim().toLowerCase()
  const list = rows
    .filter(matches[filter])
    .filter((r) => !language || r.language === language)
    .filter((r) => `${r.retailer_id} ${r.name} ${r.city}`.toLowerCase().includes(search))
    .sort((a, b) => Number(b.eligible) - Number(a.eligible) || b.priority - a.priority)

  return (
    <>
      <div className="page-head">
        <h1>Stores</h1>
        <p className="muted">Highest priority first. Pick a store to see its details and call it.</p>
      </div>
      <div className="store-tools">
        <div className="seg">
          {filters.map((f) => (
            <button key={f.id} className={`seg-btn ${filter === f.id ? 'on' : ''}`} onClick={() => setFilter(f.id)}>
              {f.label} · {rows.filter(matches[f.id]).length}
            </button>
          ))}
        </div>
        <input className="search" placeholder="🔍  Search store or city" value={q} onChange={(e) => setQ(e.target.value)} />
        <select value={language} onChange={(e) => setLanguage(e.target.value)}>
          <option value="">All languages</option>
          {languages.map((l) => (
            <option key={l} value={l}>
              {l}
            </option>
          ))}
        </select>
      </div>
      <div className="store-grid">
        {list.map((r) => (
          <button key={r.retailer_id} className={`store-card ${selected === r.retailer_id ? 'sel' : ''}`} onClick={() => onCall(r.retailer_id)}>
            <span className="shop-av">{initials(r.name)}</span>
            <span className="shop-text">
              <span className="store-name">{r.name}</span>
              <span className="muted store-sub">
                {r.city} · {r.language}
              </span>
              <span className="muted store-sub">🕒 {r.calling_window}</span>
            </span>
            {statusTag(r)}
          </button>
        ))}
      </div>
      {list.length === 0 && <div className="empty">{retailers ? 'No store found' : 'Loading…'}</div>}
    </>
  )
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="fact">
      <div className="fact-v">{value}</div>
      <div className="fact-k">{label}</div>
    </div>
  )
}

export function RetailerBriefBody({ retailerId }: { retailerId: string | null }) {
  const [detail, setDetail] = useState<RetailerDetail | null>(null)
  const [showHistory, setShowHistory] = useState(false)
  useEffect(() => {
    setDetail(null)
    setShowHistory(false)
    if (retailerId) api.retailer(retailerId).then(setDetail).catch(() => setDetail(null))
  }, [retailerId])
  if (!retailerId) return <div className="empty">Pick a shop from the list</div>
  if (!detail) return <div className="empty">Loading…</div>
  const p = detail.profile
  const cross = detail.cross_sell.candidate
  const planned = detail.plan.reasons.filter((r) => !cross || !r.startsWith('cross-sell: '))
  const reasons = detail.plan.exclusion_reason ? [detail.plan.exclusion_reason] : planned
  return (
    <div className="brief">
      <div className="facts">
        <Fact label="Best time to call" value={String(p.Preferred_Calling_Window)} />
        <Fact label="Orders every" value={`${String(p.Purchase_Frequency_Days)} days`} />
        <Fact label="Usual order" value={inr(Number(p.Typical_Order_Value_INR))} />
      </div>

      <div className="brief-cols">
        <div className="brief-col">
          <section>
            <div className="section-label">What they may order</div>
            <div className="order-list">
              {detail.recommendations.map((r) => (
                <div key={r.sku_id} className="order-row">
                  <div className="order-what">
                    <div className="item-name">
                      {r.product} {r.pack_size}
                    </div>
                    <div className="muted item-sub">
                      Last time {r.last_order_qty}, {r.days_since_last_order} days ago
                    </div>
                  </div>
                  {stockTag(r.stock_status, r.available_units)}
                  <div className="order-qty">
                    <b>{r.suggested_qty}</b>
                    <span>units</span>
                  </div>
                </div>
              ))}
            </div>
            {detail.out_of_stock_due.length > 0 && (
              <div className="note warn">Out of stock: {detail.out_of_stock_due.map((r) => `${r.product} ${r.pack_size}`).join(', ')}</div>
            )}
          </section>
        </div>
        <div className="brief-col">
          <div className="why">
            <span className="why-ic">{detail.plan.exclusion_reason ? 'ℹ️' : '💡'}</span>
            <div>
              <div className="why-title">{detail.plan.exclusion_reason ? 'Not on today’s call list' : 'Why call today'}</div>
              <ul className="why-list">
                {reasons.map((r) => (
                  <li key={r}>{plainReason(r)}</li>
                ))}
              </ul>
            </div>
          </div>
          {cross && (
            <section>
              <div className="section-label">Also suggest</div>
              <div className="item idea">
                <div style={{ minWidth: 0 }}>
                  <div className="item-name">
                    {cross.product} {cross.pack_size}
                  </div>
                  <div className="muted item-sub">{cross.pitch}</div>
                </div>
                <div className="item-right">
                  <span className="suggest">Try {cross.suggested_trial_qty} units</span>
                  <span className="badge accent">{inr(cross.billing_price_inr)} each</span>
                </div>
              </div>
            </section>
          )}
        </div>
      </div>

      <div className="muted shop-foot">
        Likes {String(p.Preferred_Brands)} · Distributor {String(p.Distributor_ID)}
      </div>

      <div>
        <button className="btn sm" onClick={() => setShowHistory((v) => !v)}>
          {showHistory ? 'Hide' : 'Show'} past orders
        </button>
        {showHistory && (
          <div className="table-wrap" style={{ marginTop: 10 }}>
            <table className="t">
              <thead>
                <tr>
                  <th>Product</th>
                  <th className="num">Last</th>
                  <th className="num">Prev</th>
                  <th className="num">Avg/month</th>
                  <th className="num">Days ago</th>
                  <th className="num">Stock</th>
                </tr>
              </thead>
              <tbody>
                {detail.history.map((h) => (
                  <tr key={String(h.SKU_ID)}>
                    <td>
                      {String(h.Product_Name)} {String(h.Pack_Size)}
                    </td>
                    <td className="num">{String(h.Last_Order_Quantity_Units)}</td>
                    <td className="num">{String(h.Previous_Order_Quantity_Units)}</td>
                    <td className="num">{String(h.Average_Monthly_Quantity_Units)}</td>
                    <td className="num">{String(h.Days_Since_Last_Order)}</td>
                    <td className="num">{String(h.Available_Stock_Units)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}

export function RetailerBrief({ retailerId }: { retailerId: string | null }) {
  return (
    <Card title="What the agent knows">
      <div className="card-b">
        <RetailerBriefBody retailerId={retailerId} />
      </div>
    </Card>
  )
}
