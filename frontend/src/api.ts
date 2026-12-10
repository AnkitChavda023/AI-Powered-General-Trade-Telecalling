export interface Health {
  ok: boolean
  llm_provider: string
  llm_configured: boolean
  live_available: boolean
  key_name: string
  agent_model: string
  agent_effort: string
  business_date: string
  speech: string
  data_file: string
}

export interface RetailerRow {
  retailer_id: string
  name: string
  city: string
  language: string
  distributor_id: string
  outlet_type: string
  dnc: boolean
  due: boolean
  eligible: boolean
  status: string
  priority: number
  calling_window: string
}

export interface Recommendation {
  sku_id: string
  product: string
  pack_size: string
  last_order_qty: number
  previous_order_qty: number
  days_since_last_order: number
  due_ratio: number
  score: number
  suggested_qty: number
  available_units: number
  stock_status: string
  billing_price_inr: number
  reason: string
}

export interface CrossSellCandidate {
  sku_id: string
  product: string
  pack_size: string
  kind: string
  suggested_trial_qty: number
  available_units: number
  billing_price_inr: number
  pitch: string
}

export interface PlanRow {
  retailer_id: string
  retailer_name: string
  city: string
  language: string
  distributor_id: string
  outlet_type: string
  segment: string
  calling_window: string
  days_since_last_order: number
  purchase_frequency_days: number
  due: boolean
  priority: number
  eligible: boolean
  status: string
  exclusion_reason: string | null
  reasons: string[]
  dnc: boolean
  top_skus: string[]
  typical_order_value_inr: number
}

export interface RetailerDetail {
  profile: Record<string, string | number | boolean>
  recommendations: Recommendation[]
  out_of_stock_due: Recommendation[]
  cross_sell: { candidate: CrossSellCandidate | null; tag?: string; reason?: string; skipped?: string[] }
  history: Record<string, string | number>[]
  plan: PlanRow
}

export interface CartLine {
  sku_id: string
  product: string
  pack_size: string
  selling_unit: string
  qty_units: number
  unit_price: number
  line_value: number
  origin: string
  source_utterance: string
}

export interface OrderRecord {
  order_id: string
  retailer_id: string
  retailer_name: string
  distributor_id: string
  call_id: string
  created_at: string
  total_value: number
  lines: CartLine[]
  confirmation: { status: string; utterance: string; readback_cart_hash: string }
  oms_ack?: { oms_ref: string; status: string }
  flags: string[]
  [k: string]: unknown
}

export interface CallState {
  call_id: string
  retailer_id: string
  retailer_name: string
  distributor_id: string
  stage: string
  stages: string[]
  identity_verified: boolean
  identity_failed: boolean
  language: { preferred: string; current: string; switches: number }
  cart: { lines: CartLine[]; line_count: number; total_value_inr: number; cart_version: number; cart_hash: string }
  readback: { done: boolean; hash_read: string | null }
  flags: { cross_sell_offered: boolean; cross_sell_sku: string | null; low_confidence_streak: number }
  order: OrderRecord | null
  records: { kind: string; data: Record<string, unknown> }[]
  ended: boolean
  outcome_code: string | null
  usage: { input_tokens: number; output_tokens: number; cache_read_input_tokens: number; llm_requests: number; cost_inr: number }
  elapsed_s: number
  guardrail_events: { level: string; message: string; at: number }[]
}

export interface ToolCallEvent {
  turn: string
  name: string
  input: Record<string, unknown>
  result: Record<string, unknown>
  ok: boolean
  ms: number
  t: number
}

export type ServerEvent =
  | { type: 'call_state'; state: CallState }
  | { type: 'agent_delta'; turn_id: string; text: string }
  | { type: 'agent_message'; turn_id: string; text: string; language: string; locale: string; llm_ms?: number }
  | { type: 'filler'; text: string; language: string; locale: string }
  | { type: 'user_message'; text: string; language: string; confidence: number | null; source: string; t: number }
  | ({ type: 'tool_call' } & ToolCallEvent)
  | { type: 'turn_complete'; turn_id: string }
  | { type: 'call_ended'; outcome_code: string; summary: string; order: OrderRecord | null }
  | { type: 'error'; message: string }
  | { type: 'notice'; message: string }
  | { type: 'audio'; data: string }
  | { type: 'interrupted' }
  | { type: 'user_partial'; text: string }

export interface Outcomes {
  kpis: Record<string, number>
  orders: OrderRecord[]
  calls: {
    call_id: string
    retailer_id: string
    outcome_code: string
    started_at: string
    duration_s: number
    turns: number
    language_switches: number
    summary: string
    order_id: string | null
    usage: { cost_inr?: number }
    scenario_id: string | null
  }[]
  callbacks: Record<string, unknown>[]
  complaints: Record<string, unknown>[]
  escalations: Record<string, unknown>[]
  dnc_updates: Record<string, unknown>[]
  insights: Record<string, unknown>[]
}

export interface ScenarioCheck {
  check: string
  passed: boolean
  detail: string
}

export interface ScenarioResult {
  id: string
  name: string
  passed: boolean
  error?: string
  checks: ScenarioCheck[]
  outcome?: string
  turns?: number
  seconds?: number
  cost_inr?: number
  transcript?: { role: string; text: string; language?: string; confidence?: number | null }[]
  guardrails?: { level: string; message: string }[]
}

export interface ScenarioRow {
  id: string
  name: string
  retailer_id: string
  expected: string
  checks: string[]
  last_result: ScenarioResult | null
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
  })
  if (!res.ok) {
    let detail = res.statusText
    try {
      const body = await res.json()
      detail = body.detail ?? JSON.stringify(body)
    } catch {
      detail = res.statusText
    }
    throw new Error(detail)
  }
  return res.json() as Promise<T>
}

export const api = {
  health: () => request<Health>('/api/health'),
  retailers: () => request<RetailerRow[]>('/api/retailers'),
  retailer: (id: string) => request<RetailerDetail>(`/api/retailers/${id}`),
  plan: () => request<PlanRow[]>('/api/plan'),
  dataQuality: () => request<{ row_counts: Record<string, number>; issues: string[]; notes: string[] }>('/api/data-quality'),
  startCall: (retailer_id: string) =>
    request<{ call_id: string; language: string; locale: string }>('/api/calls', {
      method: 'POST',
      body: JSON.stringify({ retailer_id }),
    }),
  callDetail: (id: string) => request<Record<string, unknown>>(`/api/calls/${id}`),
  outcomes: (includeScenarios: boolean) => request<Outcomes>(`/api/outcomes?include_scenarios=${includeScenarios}`),
  reset: () => request<unknown>('/api/admin/reset', { method: 'POST' }),
  scenarios: () => request<ScenarioRow[]>('/api/scenarios'),
  runScenarios: (ids: string[]) =>
    request<{ started: boolean; message?: string }>('/api/scenarios/run', { method: 'POST', body: JSON.stringify({ ids }) }),
  scenarioResults: () =>
    request<{ running: boolean; current: string | null; results: Record<string, ScenarioResult> }>('/api/scenarios/results'),
}

export function callSocket(callId: string): WebSocket {
  const proto = window.location.protocol === 'https:' ? 'wss' : 'ws'
  return new WebSocket(`${proto}://${window.location.host}/ws/live/${callId}`)
}

export const inr = (n: number) => `₹${n.toLocaleString('en-IN', { maximumFractionDigits: 2 })}`
