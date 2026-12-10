import { useEffect, useRef, useState } from 'react'
import type { SurpriseScenario } from '../scenarios'

export interface TranscriptItem {
  id: number
  role: 'agent' | 'retailer' | 'filler' | 'system'
  text: string
  turn?: string
  language?: string
  confidence?: number | null
  typing?: boolean
  ms?: number
  source?: string
}

const OPENING = ['Haan ji, boliye', 'Abhi busy hoon, shaam 5 baje call karna', 'Galat number hai']
const ORDERING = ['Parachute 500 ml ke 10 piece bhej do', 'Stock kam hai, kya hai?', 'Pichhli baar jitna bhej do']
const CONFIRMING = ['Haan, confirm kar do', 'Nahi, 15 kar do', 'Cancel kar do']

const STAGE_SUGGESTIONS: Record<string, string[]> = {
  GREETING: OPENING,
  IDENTITY: OPENING,
  CONTEXT: ORDERING,
  RECALL: ORDERING,
  CAPTURE: ['Bas itna hi', '2 box bhej do', 'Thoda discount de do', 'Nahi, 15 kar do'],
  CROSS_SELL: ['Haan, bhej do', 'Nahi, bas itna hi'],
  READBACK: CONFIRMING,
  CONFIRM: CONFIRMING,
}

const MORE_LINES = [
  'Parachute ki chhoti bottle bhi chahiye',
  'Pichhli baar se thoda zyada bhej dena',
  'Can we continue in English please?',
  'Pichhli baar 12 ki jagah sirf 6 aaye the',
  'Mujhe kisi insaan se baat karni hai',
  'Mujhe dobara call mat karna',
]

function Bubble({ item }: { item: TranscriptItem }) {
  if (item.role === 'system' || item.role === 'filler') {
    return (
      <div className={`msg ${item.role}`}>
        <div className="bubble">{item.text}</div>
      </div>
    )
  }
  const isAgent = item.role === 'agent'
  return (
    <div className={`msg ${item.role}`}>
      <div className="msg-av">{isAgent ? 'AI' : 'R'}</div>
      <div className="msg-body">
        <div className="msg-who">{isAgent ? 'Asha · AI agent' : 'Retailer'}</div>
        <div className="bubble">{item.text}</div>
        {!item.typing && (
          <div className="msg-meta">
            {item.language && <span>{item.language}</span>}
            {item.confidence != null && (
              <span className={item.confidence < 0.55 ? 'badge warn' : ''}>· confidence {item.confidence.toFixed(2)}</span>
            )}
            {item.ms != null && <span>· {item.ms} ms</span>}
          </div>
        )}
      </div>
    </div>
  )
}

export function Transcript({ items, thinking, interim }: { items: TranscriptItem[]; thinking: boolean; interim: string }) {
  const end = useRef<HTMLDivElement | null>(null)
  useEffect(() => {
    end.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [items, thinking, interim])
  return (
    <>
      <div className="transcript">
        {items.length === 0 && !thinking && <div className="empty">Connecting…</div>}
        {items.map((it) => (
          <Bubble key={it.id} item={it} />
        ))}
        {thinking && (
          <div className="msg agent">
            <div className="msg-av">AI</div>
            <div className="msg-body">
              <div className="bubble">
                <span className="typing-dots">
                  <span />
                  <span />
                  <span />
                </span>
              </div>
            </div>
          </div>
        )}
        <div ref={end} />
      </div>
      <div className="interim">{interim}</div>
    </>
  )
}

export function Suggestions({ stage, live, onSend }: { stage: string | undefined; live: boolean; onSend: (text: string) => void }) {
  const [more, setMore] = useState(false)
  const main = STAGE_SUGGESTIONS[stage ?? 'GREETING'] ?? []
  if (!live) return null
  return (
    <div className="chips">
      {main.map((text) => (
        <button key={text} className="chip" onClick={() => onSend(text)}>
          {text}
        </button>
      ))}
      <button className="chip more" onClick={() => setMore((v) => !v)}>
        {more ? 'Less' : 'More…'}
      </button>
      {more &&
        MORE_LINES.map((text) => (
          <button key={text} className="chip" onClick={() => onSend(text)}>
            {text}
          </button>
        ))}
    </div>
  )
}

export function Composer({
  live,
  listening,
  micSupported,
  input,
  setInput,
  onSend,
  onToggleMic,
}: {
  live: boolean
  listening: boolean
  micSupported: boolean
  input: string
  setInput: (v: string) => void
  onSend: () => void
  onToggleMic: () => void
}) {
  return (
    <div className="composer">
      <button
        className={`mic-btn ${listening ? 'on' : ''}`}
        onClick={onToggleMic}
        disabled={!live || !micSupported}
        title={micSupported ? 'Speak as the retailer' : 'Microphone is not available'}
      >
        🎙
      </button>
      <input
        type="text"
        placeholder={live ? 'Type what the retailer says…' : 'Waiting for the call…'}
        value={input}
        disabled={!live}
        onChange={(e) => setInput(e.target.value)}
        onKeyDown={(e) => e.key === 'Enter' && onSend()}
      />
      <button className="btn primary" onClick={onSend} disabled={!live || !input.trim()}>
        Send
      </button>
    </div>
  )
}

export function ScenarioCoach({
  scenario,
  live,
  onSend,
  onClose,
}: {
  scenario: SurpriseScenario
  live: boolean
  onSend: (text: string) => void
  onClose: () => void
}) {
  const [sent, setSent] = useState<string[]>([])
  const next = scenario.lines.find((line) => !sent.includes(line))
  const finished = sent.length === scenario.lines.length
  return (
    <div className="coach">
      <div className="coach-top">
        <span className="coach-ic">🎯</span>
        <div style={{ minWidth: 0 }}>
          <div className="coach-title">
            {scenario.id} · {scenario.title}
          </div>
          <div className="coach-sub">{scenario.tests}</div>
        </div>
        <span style={{ flex: 1 }} />
        <span className="badge accent">
          {sent.length}/{scenario.lines.length} said
        </span>
        <button className="btn sm ghost" onClick={onClose} title="Close scenario">
          ✕
        </button>
      </div>
      <div className="coach-steps">
        {scenario.lines.map((line, i) => {
          const done = sent.includes(line)
          const cls = done ? 'done' : line === next && live ? 'next' : ''
          return (
            <button
              key={line}
              className={`coach-step ${cls}`}
              disabled={!live || done}
              onClick={() => {
                setSent((prev) => [...prev, line])
                onSend(line)
              }}
            >
              <span className="n">{done ? '✓' : i + 1}</span>
              <span>{line}</span>
            </button>
          )
        })}
      </div>
      {!live && <div className="coach-hint">Press Call to start. Then tap the lines in order.</div>}
      {finished && <div className="coach-hint ok">All lines said. Check the order and outputs on the right.</div>}
      <details className="more-details">
        <summary>The agent should</summary>
        <ul>
          {scenario.expect.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      </details>
    </div>
  )
}
