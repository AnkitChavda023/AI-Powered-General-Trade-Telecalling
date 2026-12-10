import type { ReactNode } from 'react'

export function JsonView({ value }: { value: unknown }) {
  return <pre className="json">{JSON.stringify(value, null, 2)}</pre>
}

export function Card({ title, right, children }: { title: ReactNode; right?: ReactNode; children: ReactNode }) {
  return (
    <section className="card">
      <div className="card-h">
        {title}
        <span style={{ flex: 1 }} />
        {right}
      </div>
      {children}
    </section>
  )
}

const OUTCOME_TONE: Record<string, string> = {
  ORDER_PLACED: 'ok',
  CALLBACK: 'warn',
  ESCALATED: 'warn',
  NOT_INTERESTED: '',
  NO_ORDER: '',
  DNC: 'bad',
  WRONG_PERSON: 'bad',
  TECH_FAILURE: 'bad',
  HANGUP: '',
}

export function OutcomeBadge({ code }: { code: string | null | undefined }) {
  if (!code) return null
  return <span className={`badge ${OUTCOME_TONE[code] ?? ''}`}>{code.replace(/_/g, ' ')}</span>
}

const STATUS_TONE: Record<string, string> = {
  CALL: 'ok',
  CALLBACK: 'accent',
  EXCLUDED: 'bad',
}

export function StatusBadge({ status }: { status: string }) {
  const tone = STATUS_TONE[status] ?? ''
  return <span className={`badge ${tone}`}>{status.replace(/_/g, ' ')}</span>
}

export function StockBadge({ status, units }: { status: string; units: number }) {
  if (units <= 0) return <span className="badge bad">Out of stock</span>
  const tone = status === 'Low stock' ? 'warn' : 'ok'
  return <span className={`badge ${tone}`}>{units} in stock</span>
}
