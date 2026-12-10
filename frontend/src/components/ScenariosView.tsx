import { useCallback, useEffect, useRef, useState } from 'react'
import { api, inr, type ScenarioResult, type ScenarioRow } from '../api'
import { Card } from './common'

function ResultBadge({ result }: { result: ScenarioResult | undefined }) {
  if (!result) return <span className="badge">not run</span>
  if (result.passed) return <span className="badge ok">PASS</span>
  return <span className="badge bad">FAIL</span>
}

function checkIcon(result: ScenarioResult | undefined, passed: boolean) {
  if (!result) return '○'
  return passed ? '✅' : '❌'
}

export default function ScenariosView() {
  const [rows, setRows] = useState<ScenarioRow[]>([])
  const [results, setResults] = useState<Record<string, ScenarioResult>>({})
  const [running, setRunning] = useState<{ on: boolean; current: string | null }>({ on: false, current: null })
  const [err, setErr] = useState<string | null>(null)
  const poll = useRef<number | null>(null)

  const refresh = useCallback(async () => {
    try {
      const r = await api.scenarioResults()
      setResults(r.results)
      setRunning({ on: r.running, current: r.current })
      if (!r.running && poll.current) {
        window.clearInterval(poll.current)
        poll.current = null
      }
    } catch (e) {
      setErr((e as Error).message)
    }
  }, [])

  useEffect(() => {
    api.scenarios().then(setRows).catch((e: Error) => setErr(e.message))
    refresh()
    return () => {
      if (poll.current) window.clearInterval(poll.current)
    }
  }, [refresh])

  const run = async (ids: string[]) => {
    setErr(null)
    try {
      const r = await api.runScenarios(ids)
      if (!r.started) setErr(r.message ?? 'Not started')
      setRunning({ on: true, current: ids[0] ?? null })
      if (!poll.current) poll.current = window.setInterval(refresh, 2500)
    } catch (e) {
      setErr((e as Error).message)
    }
  }

  const done = rows.filter((r) => results[r.id])
  const passed = done.filter((r) => results[r.id].passed).length

  return (
    <>
      {err && <div className="banner bad">{err}</div>}
      <div className="toolbar">
        <button className="btn primary" disabled={running.on} onClick={() => run([])}>
          Run all 25
        </button>
        {running.on && <span className="badge accent">running {running.current ?? ''}…</span>}
        <span className="badge">
          {passed}/{done.length} passed
        </span>
      </div>
      <Card title="Scenarios (19 dataset + 6 surprise)">
        {rows.map((s) => {
          const r = results[s.id]
          return (
            <details key={s.id} className="scenario">
              <summary>
                <ResultBadge result={r} />
                <b className="mono">{s.id}</b>
                <span>{s.name}</span>
                <span className="muted">· {s.retailer_id}</span>
                <span style={{ flex: 1 }} />
                {r?.seconds != null && (
                  <span className="muted">
                    {r.turns} turns · {r.seconds}s · {inr(r.cost_inr ?? 0)}
                  </span>
                )}
                <button
                  className="btn sm"
                  disabled={running.on}
                  onClick={(e) => {
                    e.preventDefault()
                    run([s.id])
                  }}
                >
                  Run
                </button>
              </summary>
              <div className="body">
                <div className="muted">Expected: {s.expected}</div>
                {r?.error && <div className="banner bad">{r.error}</div>}
                {(r?.checks ?? s.checks.map((c) => ({ check: c, passed: false, detail: 'not run' }))).map((c) => (
                  <div key={c.check} className="check">
                    <span>{checkIcon(r, c.passed)}</span>
                    <span>{c.check}</span>
                    <span className="muted">{c.detail}</span>
                  </div>
                ))}
                {r?.guardrails && r.guardrails.length > 0 && (
                  <div style={{ marginTop: 6 }}>
                    {r.guardrails.map((g, i) => (
                      <span key={i} className={`badge ${g.level === 'warn' ? 'warn' : g.level === 'error' ? 'bad' : ''}`}>
                        {g.message}
                      </span>
                    ))}
                  </div>
                )}
                {r?.transcript && (
                  <div className="mini-transcript">
                    {r.transcript.map((t, i) => (
                      <div key={i}>
                        <b>{t.role === 'agent' ? 'Agent' : 'Retailer'}:</b> {t.text}
                        {t.confidence != null && t.confidence < 0.55 && <span className="badge warn">low conf</span>}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </details>
          )
        })}
      </Card>
    </>
  )
}
