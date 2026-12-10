import { useState } from 'react'
import { SURPRISE_SCENARIOS, type SurpriseScenario } from '../scenarios'
import ScenariosView from './ScenariosView'

function drawThree(): string[] {
  const ids = SURPRISE_SCENARIOS.map((s) => s.id)
  for (let i = ids.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[ids[i], ids[j]] = [ids[j], ids[i]]
  }
  return ids.slice(0, 3)
}

export default function ScenarioCards({ onRun }: { onRun: (s: SurpriseScenario) => void }) {
  const [drawn, setDrawn] = useState<string[]>([])

  return (
    <>
      <div className="page-head page-row">
        <h1>Surprise scenarios</h1>
        <button className="btn primary" onClick={() => setDrawn(drawThree())}>
          🎲 Draw 3 at random
        </button>
      </div>
      <div className="grid3">
        {SURPRISE_SCENARIOS.map((s, index) => {
          const isDrawn = drawn.includes(s.id)
          return (
            <section key={s.id} className={`card scn-card hoverable ${isDrawn ? 'picked' : ''}`}>
              <div className="scn-top">
                <div className="scn-num">{index + 1}</div>
                <div style={{ flex: 1 }}>
                  <div className="scn-title">{s.title}</div>
                  <div className="scn-tests">{s.tests}</div>
                </div>
                {isDrawn && <span className="badge accent">drawn</span>}
              </div>
              <div className="scn-body">
                <div className="muted">{s.setup}</div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  {s.lines.map((line) => (
                    <div key={line} className="scn-line">
                      {line}
                    </div>
                  ))}
                </div>
                <details className="more-details">
                  <summary>Agent should</summary>
                  <ul>
                    {s.expect.map((e) => (
                      <li key={e}>{e}</li>
                    ))}
                  </ul>
                </details>
                <div style={{ flex: 1 }} />
                <button className="btn primary" onClick={() => onRun(s)}>
                  ▶ Run live
                </button>
              </div>
            </section>
          )
        })}
      </div>
      <div className="page-head" style={{ marginTop: 36 }}>
        <h1>Automated tests</h1>
      </div>
      <ScenariosView />
    </>
  )
}
