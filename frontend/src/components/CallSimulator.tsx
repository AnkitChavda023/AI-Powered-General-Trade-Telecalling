import { useCallback, useEffect, useRef, useState } from 'react'
import { api, callSocket, type CallState, type RetailerRow, type ServerEvent, type ToolCallEvent } from '../api'
import type { SurpriseScenario } from '../scenarios'
import { LiveAudio } from '../live'
import { GuardrailPanel, OrderPanel, RecordsPanel, StageTrack, ToolLog } from './CallPanels'
import { Composer, ScenarioCoach, Suggestions, Transcript, type TranscriptItem } from './Conversation'
import { OutcomeBadge } from './common'
import { RetailerBrief, RetailerBriefBody } from './RetailerPanel'

type Status = 'idle' | 'connecting' | 'live' | 'ended'
type SideTab = 'order' | 'brain' | 'outputs'

const SIDE_TABS: { id: SideTab; label: string }[] = [
  { id: 'order', label: 'Order' },
  { id: 'brain', label: 'Agent brain' },
  { id: 'outputs', label: 'Outputs' },
]

const STATUS_LABEL: Record<Status, string> = {
  idle: 'Ready to dial',
  connecting: 'Dialling…',
  live: 'On call',
  ended: 'Call ended',
}

function initials(name: string) {
  const words = name.split(' ').filter(Boolean)
  return (words[0]?.[0] ?? '') + (words[1]?.[0] ?? '')
}

function clock(seconds: number) {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}

interface Props {
  selected: string | null
  onSelect: (id: string) => void
  scenario: SurpriseScenario | null
  onClearScenario: () => void
  onBrowse: () => void
}

export default function CallSimulator({ selected, onSelect, scenario, onClearScenario, onBrowse }: Props) {
  const [retailers, setRetailers] = useState<RetailerRow[]>([])
  const [status, setStatus] = useState<Status>('idle')
  const [items, setItems] = useState<TranscriptItem[]>([])
  const [state, setState] = useState<CallState | null>(null)
  const [tools, setTools] = useState<ToolCallEvent[]>([])
  const [thinking, setThinking] = useState(false)
  const [ended, setEnded] = useState<{ outcome: string; summary: string } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [input, setInput] = useState('')
  const [interim, setInterim] = useState('')
  const [listening, setListening] = useState(false)
  const [agentSpeaking, setAgentSpeaking] = useState(false)
  const [elapsed, setElapsed] = useState(0)
  const [sideTab, setSideTab] = useState<SideTab>('order')

  const ws = useRef<WebSocket | null>(null)
  const audio = useRef<LiveAudio | null>(null)
  const nextId = useRef(1)
  const startedAt = useRef(0)
  const selectedRef = useRef(selected)
  selectedRef.current = selected
  const onSelectDefault = useCallback(
    (id: string) => {
      if (!selectedRef.current) onSelect(id)
    },
    [onSelect],
  )

  const refreshRetailers = useCallback(() => {
    api
      .retailers()
      .then((rows) => {
        setRetailers(rows)
        const firstDue = rows.find((r) => r.eligible && !r.dnc)
        if (firstDue) onSelectDefault(firstDue.retailer_id)
      })
      .catch(() => undefined)
  }, [onSelectDefault])
  useEffect(refreshRetailers, [refreshRetailers])

  useEffect(() => {
    if (status !== 'live') return
    const timer = setInterval(() => setElapsed(Math.round((Date.now() - startedAt.current) / 1000)), 1000)
    return () => clearInterval(timer)
  }, [status])

  const sendUtterance = useCallback((text: string) => {
    const trimmed = text.trim()
    if (!trimmed || !ws.current || ws.current.readyState !== WebSocket.OPEN) return
    setThinking(true)
    ws.current.send(JSON.stringify({ type: 'user_utterance', text: trimmed, source: 'text' }))
  }, [])

  const push = (item: Omit<TranscriptItem, 'id'>) => setItems((prev) => [...prev, { ...item, id: nextId.current++ }])

  const handleEvent = useCallback(
    (ev: ServerEvent) => {
      switch (ev.type) {
        case 'call_state':
          setState(ev.state)
          break
        case 'audio':
          audio.current?.play(ev.data)
          break
        case 'interrupted':
          audio.current?.interrupt()
          audio.current?.turnDone()
          break
        case 'user_partial':
          setInterim(ev.text)
          break
        case 'agent_delta':
          setThinking(false)
          setItems((prev) => {
            const last = prev[prev.length - 1]
            if (last && last.role === 'agent' && last.typing && last.turn === ev.turn_id) {
              return [...prev.slice(0, -1), { ...last, text: last.text + ev.text }]
            }
            return [...prev, { id: nextId.current++, role: 'agent', text: ev.text, turn: ev.turn_id, typing: true }]
          })
          break
        case 'agent_message':
          audio.current?.turnDone()
          setThinking(false)
          setItems((prev) => {
            const open = prev.map((item) => item.role === 'agent' && Boolean(item.typing)).lastIndexOf(true)
            const done: TranscriptItem = {
              id: nextId.current++,
              role: 'agent',
              text: ev.text,
              turn: ev.turn_id,
              language: ev.language,
              ms: ev.llm_ms,
            }
            if (open >= 0) return prev.map((item, i) => (i === open ? done : item))
            return [...prev, done]
          })
          break
        case 'filler':
          push({ role: 'filler', text: ev.text })
          break
        case 'user_message':
          setInterim('')
          push({ role: 'retailer', text: ev.text, language: ev.language, confidence: ev.confidence, source: ev.source })
          break
        case 'tool_call':
          setThinking(true)
          setTools((prev) => [...prev, ev])
          break
        case 'turn_complete':
          setThinking(false)
          break
        case 'call_ended':
          setThinking(false)
          setEnded({ outcome: ev.outcome_code, summary: ev.summary })
          setStatus('ended')
          if (ev.order) setSideTab('order')
          audio.current?.stopMic()
          setListening(false)
          setInterim('')
          refreshRetailers()
          break
        case 'notice':
          push({ role: 'system', text: ev.message })
          break
        case 'error':
          setThinking(false)
          push({ role: 'system', text: ev.message })
          break
      }
    },
    [refreshRetailers],
  )

  const reset = () => {
    setItems([])
    setState(null)
    setTools([])
    setEnded(null)
    setThinking(false)
    setError(null)
    setInterim('')
    setElapsed(0)
    setSideTab('order')
  }

  const startCall = async () => {
    if (!selected) return
    reset()
    setStatus('connecting')
    audio.current?.close()
    const voiceLink = new LiveAudio()
    voiceLink.onSpeaking = setAgentSpeaking
    voiceLink.onVoice = () => voiceLink.bargeIn()
    audio.current = voiceLink
    try {
      const { call_id } = await api.startCall(selected)
      const socket = callSocket(call_id)
      ws.current = socket
      setThinking(true)
      socket.onopen = () => {
        startedAt.current = Date.now()
        setStatus('live')
        voiceLink
          .startMic((pcm) => socket.readyState === WebSocket.OPEN && socket.send(pcm))
          .then(() => setListening(true))
          .catch(() => setError('Microphone blocked. Allow it in the browser, or type your replies.'))
      }
      socket.onmessage = (m) => handleEvent(JSON.parse(m.data) as ServerEvent)
      socket.onclose = () => {
        setStatus((s) => (s === 'live' || s === 'connecting' ? 'ended' : s))
        voiceLink.stopMic()
        setListening(false)
      }
      socket.onerror = () => setError('Connection to the call server failed.')
    } catch (e) {
      setStatus('idle')
      setError((e as Error).message)
    }
  }

  const hangup = () => {
    audio.current?.close()
    setListening(false)
    ws.current?.send(JSON.stringify({ type: 'hangup' }))
  }

  useEffect(
    () => () => {
      ws.current?.close()
      audio.current?.close()
    },
    [],
  )

  const toggleMic = () => {
    if (audio.current) audio.current.muted = listening
    setListening(!listening)
  }

  const quickSend = (text: string) => {
    audio.current?.bargeIn()
    sendUtterance(text)
  }

  const sendText = () => {
    if (!input.trim()) return
    quickSend(input)
    setInput('')
  }

  const live = status === 'live'
  const retailer = retailers.find((r) => r.retailer_id === selected)
  const switched = state && state.language.current !== state.language.preferred
  const canDial = Boolean(selected) && !retailer?.dnc

  return (
    <>
      {status !== 'live' && status !== 'connecting' && (
        <button className="btn sm back" onClick={onBrowse}>
          ← All stores
        </button>
      )}
      <div className={`live ${status === 'idle' ? 'solo' : ''}`}>
        <div className="stack">
          <section className="card">
            <div className="call-head">
              <div className="avatar">{retailer ? initials(retailer.name) : '?'}</div>
              <div className="call-who">
                <div className="call-name">{retailer ? retailer.name : 'Choose a store to call'}</div>
                <div className="call-meta">
                  {retailer
                    ? `${retailer.retailer_id} · ${retailer.city} · ${retailer.outlet_type} · distributor ${retailer.distributor_id}`
                    : ''}
                </div>
              </div>
              <div className="call-chips">
                <span className={`pill ${status}`}>
                  <span className="dot" />
                  {STATUS_LABEL[status]}
                  {live ? ` · ${clock(elapsed)}` : ''}
                </span>
                {retailer && (
                  <span className={`badge ${switched ? 'warn' : ''}`}>
                    {switched ? `${state?.language.preferred} → ${state?.language.current}` : retailer.language}
                  </span>
                )}
                <span className="badge">🔊 Kore · live</span>
                {agentSpeaking && live && <span className="badge accent">agent speaking</span>}
                {listening && <span className="badge bad">listening</span>}
              </div>
              <span className="spacer" />
              {live && (
                <button className="btn danger" onClick={hangup}>
                  Hang up
                </button>
              )}
            </div>
            {status !== 'idle' && <StageTrack state={state} active />}
            {scenario && <ScenarioCoach key={scenario.id} scenario={scenario} live={live} onSend={quickSend} onClose={onClearScenario} />}
            {error && (
              <div className="banner bad banner-row" style={{ margin: '14px 20px 0' }}>
                <span>{error}</span>
                <button className="btn sm ghost" onClick={() => setError(null)}>
                  ✕
                </button>
              </div>
            )}
            {status === 'idle' ? (
              <div className="dial-brief">
                <div className="dial-cta">
                  <button className="btn primary big" disabled={!canDial} onClick={startCall}>
                    ☎ Call {retailer ? retailer.name : 'store'}
                  </button>
                  {retailer?.dnc && <span className="badge bad">This store asked not to be called</span>}
                </div>
                <RetailerBriefBody retailerId={selected} />
              </div>
            ) : (
              <>
                <Transcript items={items} thinking={thinking && status !== 'ended'} interim={interim} />
                {status === 'ended' ? (
                  <div className="ended-bar">
                    <OutcomeBadge code={ended?.outcome} />
                    <span className="muted" style={{ flex: 1 }}>
                      {ended?.summary}
                    </span>
                    <button className="btn primary" onClick={startCall} disabled={!canDial}>
                      Call again
                    </button>
                    <button className="btn" onClick={onBrowse}>
                      Choose another store
                    </button>
                  </div>
                ) : (
                  <>
                    {!scenario && <Suggestions stage={state?.stage} live={live} onSend={quickSend} />}
                    <Composer
                    live={live}
                    listening={listening}
                    micSupported
                    input={input}
                    setInput={setInput}
                    onSend={sendText}
                    onToggleMic={toggleMic}
                  />
                  </>
                )}
              </>
            )}
          </section>
        </div>

        {status !== 'idle' && (
          <div className="stack">
            <section className="card">
              <div className="tabs">
                {SIDE_TABS.map((t) => (
                  <button key={t.id} className={`tab ${sideTab === t.id ? 'active' : ''}`} onClick={() => setSideTab(t.id)}>
                    {t.label}
                  </button>
                ))}
              </div>
            </section>
            {sideTab === 'order' && <OrderPanel state={state} />}
            {sideTab === 'brain' && (
              <>
                <GuardrailPanel state={state} />
                <ToolLog tools={tools} />
                <RetailerBrief retailerId={selected} />
              </>
            )}
            {sideTab === 'outputs' && <RecordsPanel state={state} ended={ended} />}
          </div>
        )}
      </div>
    </>
  )
}
