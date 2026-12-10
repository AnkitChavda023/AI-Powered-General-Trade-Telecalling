import { useEffect, useState } from 'react'
import { api, type RetailerRow } from '../api'
import DataView from './DataView'
import PlanView from './PlanView'
import { RetailerBriefBody } from './RetailerPanel'
import { Card } from './common'

interface Rule {
  title: string
  question: string
  points: string[]
  formula?: string
}

const RULES: Rule[] = [
  {
    title: 'When to call',
    question: 'Who is worth calling today?',
    points: [
      'Skip do-not-call retailers, open escalations and retailers with nothing due in stock.',
      'Due when the last order is at least 0.8 × their buying cycle.',
      'Call in their preferred window, up to 3 attempts, callbacks at the promised time.',
    ],
    formula: 'priority = 0.45 overdue + 0.30 order value + 0.15 cross-sell + 0.10 stock cover',
  },
  {
    title: 'What to recommend',
    question: 'Which products are mentioned?',
    points: ['Top 3 due items from their own history, in stock only.', 'Out-of-stock items are never suggested.'],
    formula: 'score = 0.50 dueness + 0.30 monthly value + 0.20 preferred brand',
  },
  {
    title: 'How much',
    question: 'Which quantity is the anchor?',
    points: ['Reminds them of last time and lets them say the number.', 'Never above stock or far above their normal.'],
    formula: 'qty = clamp( round(½ last + ½ avg × cycle ÷ 30), MOQ, min(1.5 × max(last, prev, avg), stock) )',
  },
  {
    title: 'When to cross-sell',
    question: 'When does it suggest more?',
    points: [
      'After one item is ordered, once per call.',
      'Only relevant, in-stock items.',
      'Never after a complaint, refusal or busy signal.',
    ],
  },
  {
    title: 'When to escalate',
    question: 'What goes to a human?',
    points: [
      'Asks for a person, or sounds angry.',
      'Complaint about a previous order.',
      'Not understood twice in a row.',
      'Discount, credit or scheme requests.',
      'Technical failure.',
    ],
  },
]

function RuleCard({ rule, index }: { rule: Rule; index: number }) {
  return (
    <details className="card rule">
      <summary>
        <span className="scn-num">{index + 1}</span>
        <span style={{ flex: 1 }}>
          <span className="rule-title">{rule.title}</span>
          <span className="muted rule-q">{rule.question}</span>
        </span>
        <span className="chev">⌄</span>
      </summary>
      <div className="rule-body">
        <ul>
          {rule.points.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
        {rule.formula && <div className="formula">{rule.formula}</div>}
      </div>
    </details>
  )
}

export default function LogicView({ onCall }: { onCall: (id: string) => void }) {
  const [retailers, setRetailers] = useState<RetailerRow[]>([])
  const [picked, setPicked] = useState('R003')

  useEffect(() => {
    api.retailers().then(setRetailers).catch(() => undefined)
  }, [])

  return (
    <>
      <div className="page-head">
        <h1>How the agent decides</h1>
      </div>
      <div className="grid3">
        {RULES.map((rule, i) => (
          <RuleCard key={rule.title} rule={rule} index={i} />
        ))}
      </div>
      <div className="page-head page-row" style={{ marginTop: 32 }}>
        <h1>Applied to a retailer</h1>
        <select className="select" value={picked} onChange={(e) => setPicked(e.target.value)}>
          {retailers.map((r) => (
            <option key={r.retailer_id} value={r.retailer_id}>
              {r.name} · {r.city}
            </option>
          ))}
        </select>
      </div>
      <Card title="Explanation">
        <div className="card-b">
          <RetailerBriefBody retailerId={picked} />
        </div>
      </Card>
      <div className="page-head" style={{ marginTop: 32 }}>
        <h1>Today’s call plan</h1>
      </div>
      <PlanView onCall={onCall} />
      <div className="page-head" style={{ marginTop: 32 }}>
        <h1>Data</h1>
      </div>
      <DataView />
    </>
  )
}
