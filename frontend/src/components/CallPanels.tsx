import { inr, type CallState, type ToolCallEvent } from '../api'
import { Card, JsonView, OutcomeBadge } from './common'

const TRACK = ['Greet', 'Verify', 'Recall', 'Capture', 'Cross-sell', 'Read-back', 'Confirm', 'Done']

const STAGE_TO_STEP: Record<string, number> = {
  GREETING: 0,
  IDENTITY: 1,
  CONTEXT: 2,
  RECALL: 2,
  CAPTURE: 3,
  CROSS_SELL: 4,
  READBACK: 5,
  CONFIRM: 6,
  ORDER_PLACED: 7,
  CLOSED: 7,
}

export function StageTrack({ state, active }: { state: CallState | null; active: boolean }) {
  const current = state && active ? (STAGE_TO_STEP[state.stage] ?? 0) : -1
  return (
    <div className="track">
      {TRACK.map((label, i) => {
        const cls = i < current ? 'done' : i === current ? 'now' : ''
        return (
          <div key={label} className={`track-step ${cls}`}>
            <div className="track-dot">{i < current ? '✓' : i + 1}</div>
            <span>{label}</span>
          </div>
        )
      })}
    </div>
  )
}

function orderStatus(state: CallState | null): { label: string; tone: string } {
  if (!state || state.cart.line_count === 0) return { label: 'NO ITEMS YET', tone: '' }
  if (state.order) return { label: state.order.confirmation.status, tone: 'ok' }
  if (state.readback.done) return { label: 'AWAITING CONFIRMATION', tone: 'accent' }
  return { label: 'DRAFT', tone: 'warn' }
}

export function OrderPanel({ state }: { state: CallState | null }) {
  const status = orderStatus(state)
  const cart = state?.cart
  const order = state?.order
  const record = order ?? {
    retailer_id: state?.retailer_id,
    distributor_id: state?.distributor_id,
    lines: cart?.lines.map((l) => ({ sku_id: l.sku_id, qty_units: l.qty_units, line_value: l.line_value })),
    total_value: cart?.total_value_inr,
    confirmation: { status: status.label },
  }
  return (
    <Card title="Order record" right={<span className={`badge ${status.tone}`}>{status.label}</span>}>
      <div className="record">
        <div>
          <div className="k">Retailer ID</div>
          <div className="v">{state?.retailer_id ?? '—'}</div>
        </div>
        <div>
          <div className="k">Distributor ID</div>
          <div className="v">{state?.distributor_id ?? '—'}</div>
        </div>
        <div>
          <div className="k">Order value</div>
          <div className="v">{cart && cart.line_count > 0 ? inr(cart.total_value_inr) : '—'}</div>
        </div>
        <div>
          <div className="k">{order ? 'Order ID' : 'Confirmation status'}</div>
          <div className="v">{order ? order.order_id : status.label}</div>
        </div>
      </div>
      {!cart || cart.line_count === 0 ? (
        <div className="empty">No items yet</div>
      ) : (
        <>
          <div className="table-wrap">
            <table className="t">
              <thead>
                <tr>
                  <th>SKU</th>
                  <th className="num">Qty</th>
                  <th className="num">Price</th>
                  <th className="num">Value</th>
                </tr>
              </thead>
              <tbody>
                {cart.lines.map((l) => (
                  <tr key={l.sku_id}>
                    <td>
                      <div style={{ fontWeight: 600 }}>
                        {l.product} {l.pack_size}
                      </div>
                      <div className="muted mono">
                        {l.sku_id} · {l.origin.replace('_', ' ').toLowerCase()}
                      </div>
                    </td>
                    <td className="num">{l.qty_units}</td>
                    <td className="num">{inr(l.unit_price)}</td>
                    <td className="num">{inr(l.line_value)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="total-row">
            <span>Total at billing price</span>
            <span>{inr(cart.total_value_inr)}</span>
          </div>
        </>
      )}
      <details className="tool">
        <summary>
          <span className="badge">JSON</span>
          <span className="muted">Order record for the distributor</span>
        </summary>
        <JsonView value={record} />
      </details>
    </Card>
  )
}

function recordTone(kind: string) {
  if (kind === 'order') return 'ok'
  if (kind === 'dnc') return 'bad'
  return 'warn'
}

function recordLabel(kind: string, data: Record<string, unknown>) {
  if (kind === 'order') return `${String(data.order_id)} · ${inr(Number(data.total_value))}`
  return String(data.reason ?? data.requested_time ?? data.category ?? data.text ?? '')
}

export function RecordsPanel({ state, ended }: { state: CallState | null; ended: { outcome: string; summary: string } | null }) {
  const records = state?.records ?? []
  return (
    <Card title="Call outcome & records" right={ended ? <OutcomeBadge code={ended.outcome} /> : null}>
      {ended && <div className="card-b">{ended.summary}</div>}
      {records.length === 0 ? (
        <div className="empty">Nothing recorded yet</div>
      ) : (
        records.map((r, i) => (
          <details key={i} className="tool" open={r.kind !== 'order'}>
            <summary>
              <span className={`badge ${recordTone(r.kind)}`}>{r.kind}</span>
              <span className="muted">{recordLabel(r.kind, r.data)}</span>
            </summary>
            <JsonView value={r.data} />
          </details>
        ))
      )}
    </Card>
  )
}

export function ToolLog({ tools }: { tools: ToolCallEvent[] }) {
  return (
    <Card title={`Tool calls (${tools.length})`}>
      <div className="toollog">
        {tools.length === 0 && <div className="empty">No tool calls yet</div>}
        {[...tools].reverse().map((t, i) => (
          <details key={tools.length - i} className="tool">
            <summary>
              <span className={`badge ${t.ok ? 'ok' : 'warn'}`}>{t.ok ? 'ok' : String(t.result.error ?? t.result.status ?? 'check')}</span>
              <span className="name">{t.name}</span>
              <span className="muted mono" style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {JSON.stringify(t.input)}
              </span>
              <span style={{ flex: 1 }} />
              <span className="muted">{t.turn}</span>
            </summary>
            <JsonView value={{ input: t.input, result: t.result }} />
          </details>
        ))}
      </div>
    </Card>
  )
}

function identityBadge(state: CallState) {
  if (state.identity_failed) return <span className="badge bad">wrong person, locked</span>
  if (state.identity_verified) return <span className="badge ok">verified</span>
  return <span className="badge warn">not verified, history locked</span>
}

function guardrailTone(level: string) {
  if (level === 'error') return 'bad'
  if (level === 'warn') return 'warn'
  return ''
}

export function GuardrailPanel({ state }: { state: CallState | null }) {
  if (!state) return null
  const u = state.usage
  return (
    <Card title="Guardrails & cost">
      <div className="card-b" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        <dl className="kv">
          <dt>Identity</dt>
          <dd>{identityBadge(state)}</dd>
          <dt>Language</dt>
          <dd>
            {state.language.current} (preferred {state.language.preferred}, switches {state.language.switches})
          </dd>
          <dt>Cross-sell</dt>
          <dd>{state.flags.cross_sell_offered ? `offered ${state.flags.cross_sell_sku}` : 'not offered'}</dd>
          <dt>AI usage</dt>
          <dd>
            {u.llm_requests} requests · {u.input_tokens + u.cache_read_input_tokens} in · {u.output_tokens} out · ≈ {inr(u.cost_inr)}
          </dd>
        </dl>
        {state.guardrail_events.map((g, i) => (
          <div key={i} className={`badge ${guardrailTone(g.level)}`} style={{ whiteSpace: 'normal' }}>
            {g.message}
          </div>
        ))}
      </div>
    </Card>
  )
}
