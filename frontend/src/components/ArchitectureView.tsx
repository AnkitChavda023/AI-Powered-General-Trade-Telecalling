import { useEffect, useState } from 'react'
import { Card } from './common'

const DELIVERABLES: { code: string; name: string; where: string }[] = [
  { code: 'A', name: 'Working prototype', where: 'Live Call, Surprise Scenarios' },
  { code: 'B', name: 'Architecture and scale to 5 lakh outlets a day', where: 'Diagrams below' },
  { code: 'C', name: 'Business logic', where: 'Business Logic' },
  { code: 'D', name: 'Business impact', where: 'Results & Impact' },
  { code: 'E', name: 'Future roadmap', where: 'Phases below' },
]

const SIZING: [string, string][] = [
  ['Outlets per day', '5,00,000'],
  ['Dial attempts', '~7–8 lakh'],
  ['Connected minutes', '~12.5 lakh'],
  ['Average concurrent calls', '~2,300'],
  ['Peak concurrent calls', '~4,600'],
  ['Channels to provision', '~7,000'],
]

const PHASES: { title: string; items: string[] }[] = [
  { title: '0 · Prototype', items: ['100 synthetic retailers', 'Browser calls', '25 test scenarios'] },
  { title: '1 · Pilot, 3 months', items: ['1–2 states, 2–3 languages', '2,000 outlets, real telephony', 'A/B test vs humans'] },
  { title: '2 · Regional, 6–9 months', items: ['50,000 outlets a day', 'Several distributor systems', 'Learned recommendations'] },
  { title: '3 · National, 12–18 months', items: ['5 lakh outlets a day', 'Multi-region, 10+ languages', 'Model routing for cost'] },
]

const DIAGRAMS: { src: string; title: string }[] = [
  { src: '/diagrams/architecture-v2-live.png', title: 'v2 · Live call (current)' },
  { src: '/diagrams/architecture.png', title: 'v1 · System architecture' },
  { src: '/diagrams/call-flow.png', title: 'Conversation flow' },
  { src: '/diagrams/scale-architecture.png', title: '5 lakh outlets a day' },
]

export default function ArchitectureView() {
  const [zoom, setZoom] = useState<{ src: string; title: string } | null>(null)

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setZoom(null)
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <>
      <div className="page-head">
        <h1>Architecture and roadmap</h1>
      </div>
      <div className="grid3">
        {DIAGRAMS.map((d) => (
          <button key={d.src} className="card thumb" onClick={() => setZoom(d)}>
            <img src={d.src} alt={d.title} />
            <span className="thumb-title">{d.title}</span>
            <span className="muted">Click to zoom</span>
          </button>
        ))}
      </div>
      <div className="grid2" style={{ marginTop: 24 }}>
        <Card title="Deliverables">
          <table className="t">
            <tbody>
              {DELIVERABLES.map((d) => (
                <tr key={d.name}>
                  <td>
                    <span className="badge accent">{d.code}</span>
                  </td>
                  <td style={{ fontWeight: 600 }}>{d.name}</td>
                  <td className="muted">{d.where}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
        <Card title="Scale sizing">
          <table className="t">
            <tbody>
              {SIZING.map(([k, v]) => (
                <tr key={k}>
                  <td className="muted">{k}</td>
                  <td style={{ fontWeight: 700 }}>{v}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>
      <div className="page-head" style={{ marginTop: 32 }}>
        <h1>Roadmap</h1>
      </div>
      <div className="grid3">
        {PHASES.map((p) => (
          <section key={p.title} className="card phase hoverable">
            <h3>{p.title}</h3>
            <ul>
              {p.items.map((i) => (
                <li key={i}>{i}</li>
              ))}
            </ul>
          </section>
        ))}
      </div>
      {zoom && (
        <div className="lightbox" onClick={() => setZoom(null)}>
          <img src={zoom.src} alt={zoom.title} />
        </div>
      )}
    </>
  )
}
