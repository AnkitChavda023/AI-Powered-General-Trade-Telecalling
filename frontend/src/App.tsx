import { useEffect, useState } from 'react'
import { api, type Health } from './api'
import ArchitectureView from './components/ArchitectureView'
import CallSimulator from './components/CallSimulator'
import ImpactView from './components/ImpactView'
import LogicView from './components/LogicView'
import { StoreList } from './components/RetailerPanel'
import ScenarioCards from './components/ScenarioCards'
import type { SurpriseScenario } from './scenarios'

type Tab = 'stores' | 'live' | 'scenarios' | 'logic' | 'impact' | 'architecture'

const TABS: { id: Tab; label: string }[] = [
  { id: 'stores', label: 'Stores' },
  { id: 'live', label: 'Live Call' },
  { id: 'scenarios', label: 'Surprise Scenarios' },
  { id: 'logic', label: 'Business Logic' },
  { id: 'impact', label: 'Results & Impact' },
  { id: 'architecture', label: 'Architecture & Roadmap' },
]

function tabFromHash(): Tab {
  const id = window.location.hash.replace('#', '')
  return TABS.some((t) => t.id === id) ? (id as Tab) : 'stores'
}

export default function App() {
  const [tab, setTab] = useState<Tab>(tabFromHash)
  const [health, setHealth] = useState<Health | null>(null)
  const [healthErr, setHealthErr] = useState<string | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [scenario, setScenario] = useState<SurpriseScenario | null>(null)

  useEffect(() => {
    api.health().then(setHealth).catch((e: Error) => setHealthErr(e.message))
  }, [])

  useEffect(() => {
    const onHash = () => setTab(tabFromHash())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  const go = (next: Tab) => {
    window.location.hash = next
    setTab(next)
  }

  const runScenario = (s: SurpriseScenario) => {
    setScenario(s)
    setSelected(s.retailerId)
    go('live')
  }

  const callRetailer = (id: string) => {
    setScenario(null)
    setSelected(id)
    go('live')
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">☎</div>
          <div>
            <div className="brand-name">Marico AI Telecaller</div>
            <div className="brand-sub">General Trade sales agent</div>
          </div>
        </div>
        <nav className="nav">
          {TABS.map((t) => (
            <button key={t.id} className={`nav-item ${tab === t.id ? 'active' : ''}`} onClick={() => go(t.id)}>
              {t.label}
            </button>
          ))}
        </nav>
        <div className="spacer" />
        <div className="status-chips">
          {health && (
            <>
              <span className="badge">Business date {health.business_date}</span>
              <span className="badge">
                Gemini Live · Kore
              </span>
              <span className={`badge ${health.live_available ? 'ok' : 'bad'}`}>
                {health.live_available ? 'AI ready' : 'No API key'}
              </span>
            </>
          )}
          {healthErr && <span className="badge bad">Backend offline</span>}
        </div>
      </header>
      <main className="page">
        {healthErr && (
          <div className="banner bad">
            Backend offline. Run <span className="mono">python -m uvicorn app.api.main:app --port 8000</span> in the backend folder.
          </div>
        )}
        {health && !health.live_available && (
          <div className="banner warn">
            GEMINI_API_KEY missing in <span className="mono">backend/.env</span>
          </div>
        )}
        {tab === 'stores' && <StoreList selected={selected} onCall={callRetailer} />}
        {tab === 'live' && (
          <CallSimulator
            selected={selected}
            onSelect={setSelected}
            scenario={scenario}
            onClearScenario={() => setScenario(null)}
            onBrowse={() => go('stores')}
          />
        )}
        {tab === 'scenarios' && <ScenarioCards onRun={runScenario} />}
        {tab === 'logic' && <LogicView onCall={callRetailer} />}
        {tab === 'impact' && <ImpactView />}
        {tab === 'architecture' && <ArchitectureView />}
      </main>
    </div>
  )
}
