# AI-Powered General Trade Telecalling Agent: Architecture & Design

> **Design document.** This is the full architecture and business design written before the build (version 1). The running system adds the live voice call: see [versions/v2-live-architecture.md](versions/v2-live-architecture.md) and the [version history](ARCHITECTURE_VERSIONS.md). For setup and use, see the main [README](../README.md).


> **Marico AI Sales Transformation Taskforce: Build Challenge**
> This document is the **architecture and design** of the solution. It covers how the agent works, why each decision was made, and how it scales to **5 lakh outlets a day**. It is written before implementation, so the build follows it.

![System Architecture](architecture.png)

---

## Table of Contents

1. [The Problem in One Page](#1-the-problem-in-one-page)
2. [Understanding the Data](#2-understanding-the-data)
3. [Solution Overview](#3-solution-overview)
4. [Functional Requirements](#4-functional-requirements)
5. [Non-Functional Requirements](#5-non-functional-requirements)
6. [Architecture in Depth (Component by Component)](#6-architecture-in-depth)
7. [Conversation Design & State Machine](#7-conversation-design--state-machine)
8. [Business Logic: How the Agent Decides](#8-business-logic-how-the-agent-decides)
9. [Structured Outputs & Integration Contracts](#9-structured-outputs--integration-contracts)
10. [Scenario Coverage Matrix](#10-scenario-coverage-matrix)
11. [Key Design Decisions (ADRs)](#11-key-design-decisions-adrs)
12. [Technology Stack](#12-technology-stack)
13. [Latency Budget](#13-latency-budget)
14. [Scaling to 5 Lakh Outlets per Day](#14-scaling-to-5-lakh-outlets-per-day)
15. [Business Impact Assessment](#15-business-impact-assessment)
16. [Roadmap: Prototype → Production](#16-roadmap-prototype--production)
17. [Risks & Mitigations](#17-risks--mitigations)
18. [Assumptions](#18-assumptions)
19. [Repository Structure & How to Run](#19-repository-structure--how-to-run)

---

## 1. The Problem in One Page

### 1.1 Business context
Marico's General Trade (GT) channel depends on frequent replenishment calls to kirana, provision, general stores and mini-marts. Today human telecallers and sales reps make these calls. They identify what is running low, take an order and pass it to the distributor.

### 1.2 Pain points → what the solution must do

| Today's pain point (from brief) | What the agent must do instead |
|---|---|
| A telecaller covers only a limited number of retailers per day | Run thousands of calls in parallel, at a lower cost per call |
| Retailers are often unavailable when called | Call in each retailer's **preferred window**, retry intelligently, and honour callbacks at the promised time |
| Conversations are transactional, with no personalisation | Use **purchase history** to recall past quantities and suggest what is due |
| Language and regional differences | Speak the retailer's **preferred language** and follow them if they switch (e.g., Hindi → English) |
| Missed cross-sell and assortment opportunities | Make **one relevant, in-stock** cross-sell or upsell per call, based on data |
| Productivity and conversion vary by team | Run one consistent playbook that is measured on every call and improved over time |

### 1.3 The real goal
The goal is **not** "automate dialling". It is to build a **scalable, intelligent and personalised sales channel**. Each call should:
1. Feel like a good sales rep (natural, polite, brief, helpful). It should never feel like an IVR menu.
2. Never make a business mistake: no wrong SKU, no quantity above available stock, no invented discount, no order without explicit confirmation.
3. Leave behind **structured data** (order, callback, complaint, insight) that the distributor and Marico can act on.

### 1.4 How success is measured

| Metric | Definition |
|---|---|
| Connect rate | Connected calls ÷ dial attempts |
| Order conversion | Calls with a confirmed order ÷ connected calls |
| Average order value (AOV) | ₹ (distributor billing price) per confirmed order |
| Lines per order / assortment penetration | Distinct SKUs per order; share of retailers buying ≥ N brands |
| Cross-sell acceptance | Accepted ÷ offered cross-sell suggestions |
| Order accuracy | Confirmed orders whose lines exactly match the read-back (target **100%**) |
| Escalation rate & reason mix | Share of calls handed to humans, by reason |
| Cost per order | Total cost (telephony + AI + infra) ÷ confirmed orders |
| Retailer experience | Average call duration, interruptions, DNC opt-out rate, post-call CSAT (later) |

---

## 2. Understanding the Data

### 2.1 Entities and relationships

```mermaid
erDiagram
    RETAILER_MASTER ||--|| RETAILER_PREFERENCES : "has"
    RETAILER_MASTER }o--|| DISTRIBUTOR : "served by (Distributor_ID)"
    RETAILER_MASTER ||--o{ PURCHASE_HISTORY : "buys"
    PRODUCT_MASTER ||--o{ PURCHASE_HISTORY : "is bought as"
    DISTRIBUTOR ||--o{ DISTRIBUTOR_INVENTORY : "stocks"
    PRODUCT_MASTER ||--o{ DISTRIBUTOR_INVENTORY : "stocked as"

    RETAILER_MASTER {
        string Retailer_ID PK
        string Retailer_Name
        string City_State
        string Preferred_Language
        string Outlet_Type
        string Retailer_Segment
        string Distributor_ID FK
        int Estimated_Monthly_Sales_INR
    }
    RETAILER_PREFERENCES {
        string Retailer_ID PK
        string Preferred_Calling_Window
        string Preferred_Brands
        int Purchase_Frequency_Days
        int Typical_Order_Value_INR
        string Cross_Sell_Opportunity
        string Do_Not_Call_Flag
    }
    PRODUCT_MASTER {
        string SKU_ID PK
        string Brand
        string Product_Name
        string Pack_Size
        int Distributor_Billing_Price_INR
        int MRP_INR
        string Selling_Unit
        int MOQ_Units
    }
    PURCHASE_HISTORY {
        string Retailer_ID FK
        string SKU_ID FK
        int Last_Order_Quantity_Units
        int Previous_Order_Quantity_Units
        int Average_Monthly_Quantity_Units
        int Days_Since_Last_Order
    }
    DISTRIBUTOR_INVENTORY {
        string Distributor_ID FK
        string SKU_ID FK
        int Available_Stock_Units
        string Stock_Status
        date Last_Updated
    }
```

### 2.2 Data profile (what is actually in the workbook)

| Sheet | Rows | Key facts |
|---|---|---|
| Retailer_Master | 100 | 20 cities × 5 retailers, 15 states, **10 languages** (Hindi 30, Tamil 15, Gujarati 10, Marathi 10, Telugu 10, Kannada/Malayalam/Bengali/Odia/Assamese 5 each), 10 distributors (D001–D010), 4 outlet types |
| Product_Master | 20 | 5 brands (Parachute, Saffola, Livon, Set Wet, Nihar), 5 categories, MOQ = 1 everywhere, selling units: piece / sachet / 1-litre pack / 5-litre pack |
| Purchase_History | 1,000 | Exactly 10 SKUs per retailer, no duplicates; quantities 1–45 units; days since last order 7–45 |
| Distributor_Inventory | 200 | 10 distributors × 20 SKUs; **141 Available, 43 Low stock (1–15 units), 16 Out of stock (0)** |
| Retailer_Preferences | 100 | Calling windows: 17–19h (40%), 12–14h (29%), 15–17h (19%), 10–12h (12%); 5 cross-sell categories; **3 Do-Not-Call retailers** |
| Call_Scenarios | 19 | Normal ordering, ambiguity, stock limits, language switch, complaints, callbacks, escalation, privacy |

### 2.3 Data findings that shape the design
"Working with imperfect and interconnected datasets" is one of the things being assessed. These findings were checked against the data:

| # | Finding | Design response |
|---|---|---|
| F1 | **R001 "Sharma Traders" (the retailer in the brief's sample conversation) has `Do_Not_Call_Flag = Yes`**. R025 and R082 do too. | DNC is a **hard filter** in the Call Planner and is checked again at dial time. The sample script is treated as illustrative, and the demo uses an eligible retailer. |
| F2 | `Days_Since_Last_Order` equals `2026-11-20 − Order_Date` for **all 1,000 rows**, and the inventory snapshot is also dated 2026-11-20. | The prototype uses **business date = 2026-11-20**, so history and stock line up. In production, "today" comes from the clock and stock freshness is checked. |
| F3 | **No box, case or carton conversion exists** in Product_Master. | "10 boxes" can **never** be auto-converted. The agent asks "ek box mein kitne pieces?" (CS07, surprise scenario #5). The design leaves a `pack_conversion` table for production. |
| F4 | Saffola Gold comes in **1 L (P006) and 5 L (P007)**. The sheet's README says "10 litres = 10 units" of the 1 L pack. | "10 litre Saffola Gold" is **ambiguous** when the retailer's history includes both packs. If the history has only one pack, the agent uses that pack and confirms it. Otherwise it asks "10 ek-litre pack ya 2 paanch-litre can?" |
| F5 | "Parachute small bottle" matches **3 SKUs** at 200 ml (P002 plain, P004 Jasmine, P005 Aloe Vera). | The SKU Resolver ranks candidates using purchase history and **confirms** the choice. If it is still unclear, it asks for the variant (CS12). |
| F6 | 16 distributor-SKU pairs have **zero stock**, e.g., D001 has P012 Livon Serum 100 ml at 0. | The recommendation engine never suggests an out-of-stock SKU. Requests for such SKUs get an honest "not available" plus **one** in-stock alternative (CS03). |
| F7 | The sheet's README says "100 inventory rows" but there are **200**. The brief says "20 scenarios" but there are **19**. | Row counts are validated by the Data Loader, which logs discrepancies instead of failing. The test suite adds the brief's 6 surprise scenarios, so **25 scenarios** are tested in total. |
| F8 | Language appears in **two sheets** (Master and Preferences). They match today but could drift. | **Retailer_Preferences is the source of truth** for language, calling window and DNC, because it is what the retailer has told us. Mismatches are logged. |
| F9 | `Retailer_Segment` mixes a value tier (Low/Medium/High) with a geography ("Rural / Semi-urban"). | Segment is used only as a soft weight. It is never used as a hard rule. |
| F10 | `Purchase_Frequency_Days` is **retailer-level**, while history is **SKU-level**. | Retailer dueness = most recent order date vs. frequency. SKU priority = that SKU's days-since vs. frequency (see §8). |
| F11 | Distributors split by geography: odd IDs serve North/West cities and even IDs serve South/East. Each distributor serves 10 retailers across 10 cities. | Stock is always checked at the retailer's **mapped** distributor, never "any distributor". |

---

## 3. Solution Overview

### 3.1 One-line architecture
> **The LLM understands and speaks. Deterministic code decides.**
> A streaming voice pipeline (speech-to-text → LLM → text-to-speech) is controlled by a **conversation orchestrator** that holds the order as data. Every business fact (SKU, stock, price, recommendation) comes from **tools** that run deterministic code, so the AI cannot invent stock, prices or discounts.

### 3.2 Layers (see diagram above)

| # | Layer | Purpose |
|---|---|---|
| ① | **Pre-call planning** | Decide *who* to call, *when*, and *what to talk about*. Retailer briefs are pre-computed before dialling. |
| ② | **Voice channel** | Real-time, two-way, interruptible audio. Speech-to-text and text-to-speech work in the retailer's language. |
| ③ | **Conversation brain** | Orchestrator (state machine + session state) + LLM agent (understanding + natural replies) + guardrails |
| ④ | **Domain services (tools)** | Retailer context, SKU resolution, quantity/unit normalisation, inventory, recommendations, cart, pricing, outcomes |
| ⑤ | **Data, outputs & integration** | Data store, structured outputs (orders, callbacks, tickets, DNC, insights), DMS adapter, human escalation, analytics |

### 3.3 End-to-end walk-through (one call)
1. **Night before:** the planner scores all retailers and selects those who are due. It skips DNC retailers and those with no in-stock due SKUs. It places each retailer in their preferred calling window and pre-builds a short **retailer brief** (top due SKUs, suggested quantities, one cross-sell candidate).
2. **Dial:** the dialer starts the call. In the prototype, a browser "call simulator" plays the retailer. Before the call it checks DNC again and loads the brief into session state.
3. **Greet and verify:** the agent says it is Marico's AI sales assistant, asks permission to talk, and **confirms it is speaking to the right shop** before sharing any history.
4. **Recall and capture:** it mentions the 2–3 most relevant items ("Pichhli baar Parachute 500 ml ke 6 liye the…") and captures each line. Every line passes through SKU resolution → unit normalisation → stock check → cart update.
5. **Cross-sell:** if the retailer is engaged, it makes **one** relevant, in-stock suggestion and accepts a "no" immediately.
6. **Read back and confirm:** it reads every line and the total **from the cart tool**, then waits for a clear "yes". Any change edits the cart and triggers a fresh read-back.
7. **Create the order:** it writes a structured JSON order (idempotent), pushes it to the distributor OMS adapter, reads out a short order reference and closes politely.
8. **Exceptions at any point:** callback, complaint, DNC, wrong person, human request, discount ask. Each produces its own structured record (§9).
9. **After the call:** summary, outcome code and metrics are written. Callbacks and DNC changes feed the next day's plan.

---

## 4. Functional Requirements

Each requirement is traced to the brief's capability table (§4 of the brief) and the dataset scenarios.

### 4.1 Core capabilities

| ID | Requirement | Brief capability | Scenarios |
|---|---|---|---|
| FR-01 | Start an outbound call to a selected retailer, in the browser simulator (prototype) or by telephony (production) | Voice interaction | – |
| FR-02 | Two-way streaming voice with **barge-in** (retailer can interrupt the agent) | Voice interaction | – |
| FR-03 | Identify the retailer from `Retailer_ID` / synthetic contact ID and load profile, history, preferences and mapped distributor | Retailer identification | CS01 |
| FR-04 | **Verify identity** (shop/owner name) before revealing any purchase history; end safely if the wrong person answers | Retailer identification | CS15 |
| FR-05 | Open in the retailer's **preferred language**, detect the language of every turn, and switch replies without losing context | Language adaptation | CS05, surprise #1 |
| FR-06 | Personalise the opening and suggestions with purchase history (last qty, previous qty, average monthly qty, days since last order) | Personalisation | CS01, CS14 |
| FR-07 | Search and explain the catalogue: brand, product, pack size, billing price, MRP (as reference) and selling unit | Product discovery | CS12 |
| FR-08 | Recommend what to reorder and **how much**, ranked by dueness, value and brand preference | Recommendations | CS01 |
| FR-09 | Check **mapped distributor** stock before suggesting or accepting any line; never exceed `Available_Stock_Units` | Inventory awareness | CS03, CS13, surprise #2 |
| FR-10 | Capture order lines (SKU, pack size, quantity, unit), including colloquial quantities ("do darjan", "dedh sau", "same as last time") | Order capture | CS01, CS11 |
| FR-11 | Validate every line: SKU exists, qty ≥ MOQ, whole units, qty ≤ stock, unit is known; **clarify instead of guessing** | Order validation | CS07, CS11, CS12, CS18, surprise #5 |
| FR-12 | Support edits during the call (change qty, remove line, replace SKU); only the **latest** value survives | Order validation | CS04, CS17, surprise #4 |
| FR-13 | Read back the complete order (each line + total value at billing price) and get an **explicit "yes"** before finalising | Order confirmation | CS01, CS17 |
| FR-14 | Generate a structured order record (JSON) with retailer ID, distributor ID, SKUs, quantities, prices, total and confirmation status | Structured output | All ordering |
| FR-15 | Offer at most **one** relevant cross-sell or upsell per call, only for in-stock SKUs, and accept refusal gracefully | Recommendations | CS14 |
| FR-16 | Handle objections ("not now", "stock hai", "mehenga hai") politely without pushing | Exception handling | CS09, CS19 |
| FR-17 | Record **callback** requests with the exact requested time; create a callback task and place no order | Exception handling | CS02, surprise #6 |
| FR-18 | Record **complaints** about previous orders (wrong qty, damaged goods, late delivery) as tickets and escalate | Exception handling | CS06, surprise #3 |
| FR-19 | Escalate to a human (callback by sales rep) on request, anger, repeated misunderstanding or out-of-policy asks | Exception handling | CS10, CS18 |
| FR-20 | Refuse unauthorised discounts, schemes or credit politely; log the request for the sales team | Exception handling | CS08 |
| FR-21 | Honour "don't call me again" by setting the DNC flag immediately | Exception handling | CS16 |
| FR-22 | Capture market insights mentioned in passing (competitor promotions, demand trends) without forcing an order | Business value | CS19 |
| FR-23 | Decide **when to call** each retailer (eligibility, priority, window, retries) | Business logic | – |
| FR-24 | Write a post-call summary, outcome code, transcript and tool log for every call | Auditability | All |

### 4.2 Supporting features (prototype UI)

| ID | Requirement |
|---|---|
| FR-25 | **Call simulator UI**: pick a retailer, press "Call", talk through the mic. Live panels show the transcript, detected language, cart, tool calls and final JSON. |
| FR-26 | **Text mode** of the same agent (typing instead of speaking) for quick testing and as a fallback in a noisy demo room |
| FR-27 | **Scenario runner**: an LLM plays a retailer persona built from each scenario, and the system checks pass criteria automatically |
| FR-28 | **Planner view**: today's call list with priority score, window and reason ("due: 1.8× cycle; cross-sell: Livon") |
| FR-29 | **Outcome dashboard**: orders, callbacks, complaints, escalations and insights, plus conversion, AOV and lines per order |

---

## 5. Non-Functional Requirements

| ID | Category | Requirement / target (prototype → production) |
|---|---|---|
| NFR-01 | **Latency** | From the retailer finishing speaking to the agent's first audio: p50 ≤ 1.5 s, p95 ≤ 2.5 s. A filler phrase plays if a tool takes longer than 700 ms. |
| NFR-02 | **Naturalness** | No IVR menus. Short turns (usually ≤ 2 sentences). Supports barge-in. Uses respectful local forms of address ("ji", "anna", "bhau"). Typical call length 1.5–3 min. |
| NFR-03 | **Order accuracy** | 100% of confirmed orders match the read-back exactly. 0 lines above stock. 0 unauthorised discounts. Enforced in code, not left to the prompt. |
| NFR-04 | **Understanding accuracy** | ≥ 95% correct SKU+qty capture without a clarification loop longer than 2 turns on the scenario suite. If confidence is low, the agent asks again rather than guessing. |
| NFR-05 | **Scalability** | Production: 5 lakh outlets/day, about 4,600 concurrent calls at peak, about 7,000 provisioned channels. Workers are stateless and scale horizontally (§14). |
| NFR-06 | **Availability** | 99.9% during calling hours (10:00–19:00 IST). Multi-region with automatic failover. A degraded mode always ends the call gracefully with a callback. |
| NFR-07 | **Reliability / durability** | No confirmed order is ever lost: outbox pattern, idempotency key = `call_id + cart_hash`, at-least-once delivery to DMS with de-duplication. |
| NFR-08 | **Data freshness** | Prototype: one snapshot (2026-11-20). Production: stock ≤ 15 min old, otherwise the order is marked `PENDING_STOCK_CONFIRMATION` and the retailer is told honestly. |
| NFR-09 | **Security** | TLS in transit, AES-256 at rest, secrets in a vault, role-based access to transcripts, phone numbers masked in logs. |
| NFR-10 | **Privacy & compliance** | DPDP Act 2023 (consent, purpose limitation, retention, erasure); TRAI commercial-communication rules (consent, calling hours, DNC); recording disclosure; **AI disclosure** at call start; data stays in India. |
| NFR-11 | **Auditability** | Every order line can be traced to the retailer's utterance, the tool calls and the confirmation utterance. Logs are immutable. |
| NFR-12 | **Observability** | Per-turn latency (STT/LLM/TTS), STT confidence, tool errors, cost per call and business KPIs on dashboards. Alerts fire on drift. |
| NFR-13 | **Maintainability** | Languages, SKUs, prices, recommendation weights, escalation rules and prompts are **configuration**, not code. Adding a language means adding a "language pack". |
| NFR-14 | **Extensibility** | Channel-agnostic core, so the same brain can later serve WhatsApp (voice notes or text) and inbound calls. Pluggable STT/TTS/LLM providers. |
| NFR-15 | **Cost efficiency** | Cost per connected call and per order is tracked. Prompt caching, model routing and self-hosted speech at scale (§14.4). |
| NFR-16 | **Testability** | 25-scenario regression suite (19 dataset + 6 surprise) runs on every change. Voice spot checks before release. |
| NFR-17 | **Fairness across languages** | Conversion and accuracy are monitored per language. No language may perform more than X pp worse than Hindi without a fix plan. |
| NFR-18 | **Graceful degradation** | If the LLM, STT or TTS fails or times out, the agent apologises, creates a callback and ends. It never leaves silence or creates a half-made order. |

---

## 6. Architecture in Depth

### 6.1 Call Planner: "who, when, what"
**Responsibility:** produce the day's prioritised call list and a pre-computed **retailer brief** for each retailer.

- **Inputs:** Retailer_Master, Retailer_Preferences, Purchase_History, Distributor_Inventory, previous call outcomes (callbacks, DNC, complaints, last call date).
- **Process:** hard filters → dueness → priority score → window allocation → retry policy (full logic in §8.1).
- **Output:** `call_plan` rows `{retailer_id, window, priority, reason_codes, attempt_no}` and a `retailer_brief` JSON (top due SKUs with suggested quantities, one cross-sell candidate, open issues).
- **Why pre-compute:** it keeps the live call fast (no heavy queries mid-call) and makes every suggestion **explainable** before the call even starts.

### 6.2 Telephony / WebRTC Gateway
- **Prototype:** a browser-based **call simulator**. The brief says real outbound calls must be simulated or consent-based. The mic streams over WebRTC (or WebSocket) to the backend and the agent's audio streams back. Ring, answer and hang-up are simulated.
- **Production:** SIP trunks through an Indian CPaaS (e.g., Exotel, Plivo, Twilio) with 2+ vendors for failover. Includes registered caller-ID, answering-machine detection and call recording.
- **Design point:** the voice pipeline uses a **transport abstraction**, so moving from browser to phone means changing the transport, not the agent.

### 6.3 Streaming Voice Pipeline
Built as a frame pipeline (e.g., Pipecat, an open-source Python framework for voice agents) in which audio, text and control frames stream through processors:

```
mic audio → [Noise suppression] → [VAD / end-of-turn] → [STT] → Orchestrator+LLM → [TTS] → speaker
                                         ↑ barge-in: new speech cancels TTS playback immediately
```

| Component | Role | Key design choices |
|---|---|---|
| **VAD / turn detection** | Detects when the retailer has finished speaking | Silero-class VAD with an adaptive silence threshold (shorter after yes/no questions, longer after "kitna chahiye?"). Barge-in stops TTS within ~200 ms. |
| **Speech-to-Text** | Streams a transcript with language ID and confidence | Must handle **code-mixed** speech (Hinglish, Tanglish), brand names ("Parachute", "Saffola", "Set Wet") and spoken numbers. A custom vocabulary/boost list is built from Product_Master. |
| **Text-to-Speech** | Speaks the reply in the retailer's language | Streaming (first audio in under 300 ms). One consistent voice per language. Numbers and ₹ are spoken naturally ("teen hazaar do sau chaalis rupaye"). Grammatical gender matches the voice persona ("bol raha hoon" / "bol rahi hoon"). |

**Language coverage plan (10 languages in the data + English):**

| Language | Retailers | STT/TTS approach |
|---|---|---|
| Hindi (incl. Hinglish) | 30 | Primary, most tested |
| Tamil, Telugu, Kannada, Malayalam, Marathi, Gujarati, Bengali, Odia | 60 | Indic-first provider (e.g., Sarvam AI) or a major cloud's Indian-language models. Benchmark in week 1. |
| Assamese | 5 | **Coverage must be verified.** Fallback: a cloud provider with Assamese support, or Hindi/English if the retailer is comfortable (asked once, then remembered) |
| English | switch target | Supported in every call |

**Provider selection criteria (benchmarked, not assumed):** word error rate on a retail test set (brand names, numbers, code-mixing), streaming latency, coverage of all 10 languages, price per minute, and an option to self-host at scale (e.g., AI4Bharat open models).

### 6.4 Conversation Orchestrator: owner of the call
The orchestrator is the **single source of truth** for the call. The LLM is a component it calls, not the boss.

**Session state (held in memory for the prototype, in Redis for production):**
```json
{
  "call_id": "C-20261120-R003-01",
  "retailer_id": "R003", "distributor_id": "D001",
  "stage": "ORDER_CAPTURE",
  "identity_verified": true,
  "language": {"preferred": "Hindi", "current": "Hindi", "switch_count": 0},
  "cart": {"version": 4, "hash": "9f2c…", "lines": [ … ]},
  "readback": {"done": false, "hash_read": null},
  "flags": {"cross_sell_offered": false, "complaint_open": false, "dnc_requested": false},
  "low_confidence_streak": 0,
  "turns": 9
}
```

**Responsibilities:**
- Runs the **dialogue state machine** (§7). Each stage has a goal, allowed tools and exit conditions.
- Each turn, adds **stage-specific guidance** to the LLM context, e.g., "Stage = READBACK: call get_order_summary and read it fully".
- Enforces guardrails *after* the LLM proposes an action and *before* the tool runs (§6.7).
- Manages latency: if a tool call is expected to take time, plays a short filler ("Ji, ek second, stock check kar raha hoon…").
- Handles silence (re-prompt after ~6 s, end politely after 2 re-prompts), call duration caps, and hang-ups mid-order (cart saved as `ABANDONED`, never sent as an order).
- Writes the transcript, tool log and outcome.

### 6.5 LLM Agent
**Role:** understand the retailer (intent, entities, colloquial quantities, sentiment, language) and produce a short, natural reply. It uses **tools for every fact**.

**Model (prototype):** Claude Opus 5.5 (`claude-opus-5-5`) for the best conversation quality and tool-use reliability. It runs with **low effort** for fast turns (thinking cannot be fully disabled on this model, so effort is the latency control), streaming output, and `strict: true` tool schemas. At production scale the model is a **routing decision based on evaluation**, discussed in §14.4. Claude Sonnet 5.5 and Claude Haiku 5.5 are candidates for routine turns.

**Prompt structure (ordered for prompt caching):**
```
[cached]  1. Tool definitions (stable, identical for every call)
[cached]  2. System prompt: persona, tone, policies, language rules, never-do list (identical for every call)
[growing] 3. Call context (shop name, language, date) as the first user turn; the retailer brief (history, due SKUs,
             suggested qty) arrives only as the result of verify_identity, so it is never in context before identity is confirmed
[growing] 4. Conversation history (user turns, assistant turns, tool calls/results)
[per-turn] 5. Stage guidance from the orchestrator (as a mid-conversation system message, so the cache stays valid)
```

**System prompt essentials (summary):**
- You are Marico's AI sales assistant. Say at the start that you are an AI assistant. Be warm, respectful and brief.
- Reply in the language the retailer is **currently** using. Mirror code-mixing.
- Never state stock, price or totals from memory. Always use tool results.
- Never promise discounts, schemes, credit or delivery dates.
- Never guess a SKU, unit or number. Ask one short clarifying question.
- Do not share purchase history until identity is verified.
- Offer at most one cross-sell. If refused, move on.

**Tool catalogue (function calling, strict JSON schemas):**

| Tool | Purpose | Key guardrail inside the tool |
|---|---|---|
| `verify_identity(confirmed, name_heard)` | Mark the identity check passed or failed | On failure, every history tool is locked for the rest of the call |
| `get_retailer_brief()` | Return profile, top due SKUs and suggestions | Returns only the name until identity is verified |
| `search_products(query, brand?, pack_size?, variant?)` | Resolve spoken product → candidate SKUs, ranked by the retailer's history | Returns `ambiguous=true` + options if more than one plausible match |
| `check_stock(sku_id, qty?)` | Stock at the **mapped** distributor | Returns `available_units`, `status`, `snapshot_age` |
| `get_recommendations(type: replenish \| cross_sell)` | Ranked suggestions with suggested quantity and reason | Only in-stock SKUs; cross-sell max 1 per call |
| `normalise_quantity(spoken_text, sku_id)` | "do darjan" → 24 pieces; "10 boxes" → `needs_clarification` | Never converts box/case/carton |
| `upsert_order_line(sku_id, qty_units, source_utterance)` | Add or **replace** a line | Rejects if qty > stock, < MOQ, not an integer, or unknown SKU. Bumps cart version. |
| `remove_order_line(sku_id)` | Remove a line | Bumps cart version |
| `get_order_summary()` | Lines, line values, total, `cart_hash` | Values computed in code from the billing price |
| `confirm_order(cart_hash, confirmation_utterance)` | Finalise the order | Rejected unless read-back done with the **same hash** and the utterance is an affirmative |
| `schedule_callback(when, reason)` | Create a callback task | Must be inside allowed calling hours |
| `log_complaint(category, description, related_order_ref?)` | Create a complaint ticket | Auto-escalates by severity |
| `escalate_to_human(reason, priority, summary)` | Hand off to the sales rep queue | Always allowed; never blocked |
| `set_do_not_call(reason)` | Set the DNC flag | Takes effect immediately in the planner |
| `record_market_insight(text, competitor?, category?)` | Store a demand or competitor signal | Free text + tags |
| `end_call(outcome_code)` | Close the call with an outcome | Outcome must be consistent with state (e.g., cannot be ORDER_PLACED without a confirmed order) |

### 6.6 Domain services (deterministic)

#### 6.6.1 Catalog & SKU Resolver
- Builds an index of brand, product name, pack size, variant and **spoken aliases**: "chhota/small" → 200 ml or 50 ml; "bada" → 500 ml / 1 L / 5 L; "Parachute tel" → coconut oil; "Advansed jasmine wala" → P004; "oats ka packet" → P009/P010/P011.
- Scoring = fuzzy text match + pack-size match + **retailer history boost** (SKUs the retailer bought before rank higher).
- Returns one confident match, or `ambiguous` + up to 3 options for the agent to ask about.

#### 6.6.2 Quantity & Unit Normaliser
A deterministic parser runs first. The LLM's own extraction is used only as a cross-check.

| Spoken | Interpreted as | Rule |
|---|---|---|
| "das", "pathu" (Ta), "padi" (Te/Kn), "ten" | 10 | Number lexicon per language pack |
| "ek darjan", "dozen" | 12 | Standard multiplier |
| "aadha darjan" | 6 | Standard multiplier |
| "dedh" / "dhai" / "sawa" / "paune" | ×1.5 / ×2.5 / ×1.25 / ×0.75 | If the result is not a whole number, **ask** |
| "same as last time", "pichhli baar jitna" | `Last_Order_Quantity_Units` | Read from history, then confirmed aloud |
| "thoda zyada", "a few more" | ❌ | **Ask for a number** (CS11) |
| "10 litre" (Saffola Gold) | 10 × P006 *or* 2 × P007 | Use history if only one pack has been bought; otherwise **ask** (F4) |
| "10 box / peti / case / carton" | ❌ | **Ask pieces per box**. No conversion data exists (F3, CS07) |
| Low-confidence STT on a number | ❌ | **Repeat back and confirm** (CS18) |

#### 6.6.3 Inventory Service
- Always queries `(retailer.distributor_id, sku_id)`.
- Returns available units, status and snapshot age.
- **Soft reservation** at confirmation, so two retailers of the same distributor cannot both "buy" the last 7 units. In the prototype this is an atomic decrement in SQLite. In production it is a Redis reservation with a TTL, reconciled against DMS.
- Low stock (≤ 15 units) is mentioned honestly: "Iska stock limited hai, abhi 13 available hain".

#### 6.6.4 Order Cart & Validator
- Lines are keyed by `sku_id`, so saying a SKU again **replaces** its quantity and never duplicates it (CS04, surprise #4).
- Every change bumps `version` and recomputes `cart_hash`.
- Validation: SKU exists · integer qty · qty ≥ MOQ · qty ≤ available stock · unit resolved.
- An **anomaly check** asks for a gentle double-confirmation if a line is more than 3× the retailer's usual quantity or the total is more than 3× `Typical_Order_Value_INR`. This catches mis-hearings like "50" vs "15".

#### 6.6.5 Pricing & Order Value
- `line_value = qty_units × Distributor_Billing_Price_INR`; `total = Σ line_value`.
- MRP is used only as reference ("MRP 220 hai, aapko 176 mein padega").
- The LLM never computes amounts; it reads them from `get_order_summary()`.

#### 6.6.6 Recommendation Engine
Rule-based and explainable for v1 (§8.2–8.4). Exposed as `get_recommendations()` and also used by the planner to pre-build briefs.

#### 6.6.7 Outcome Writer
Writes one record per outcome type (§9) and emits events (`order.created`, `callback.requested`, `complaint.logged`, `dnc.set`, `insight.recorded`).

### 6.7 Policy Guardrails (code-enforced)
These rules are checked by code. The model cannot talk its way past them.

| Rule | Enforcement point |
|---|---|
| No order without read-back + explicit "yes" | `confirm_order` checks `readback.hash_read == cart.hash` **and** an affirmative-intent check on the latest utterance |
| Any change after read-back requires a new read-back | Cart hash changes → `readback.done = false` |
| Qty ≤ available stock; SKU must exist | `upsert_order_line` validator |
| No discounts, schemes, credit or delivery promises | No tool exists to grant them. An output filter flags price/discount numbers that did not come from a tool result. |
| No history before identity verification | Tools return a minimal profile until `identity_verified = true` |
| DNC is final | Planner + dialer + `set_do_not_call` |
| Escalation is never blocked | `escalate_to_human` is always allowed |
| Calling hours | Dialer refuses dials outside the allowed window; callbacks are clamped to allowed hours |

### 6.8 Data layer
- **Prototype:** Excel → validated → **SQLite**, behind a repository interface (`RetailerRepo`, `InventoryRepo`, …). Outputs go to SQLite tables plus JSON files.
- **Production:** PostgreSQL (OLTP), Redis (sessions, briefs, stock reservations), object storage (recordings, transcripts), Kafka (events), warehouse (analytics). Because the repository interfaces stay the same, the agent code does not change.

### 6.9 Observability, QA & Test Harness
- **Per-turn trace:** STT latency/confidence, LLM time to first token, token counts, tool calls and durations, TTS latency, barge-ins.
- **Per-call record:** outcome, duration, language switches, cart history, cost.
- **Scenario harness:** an LLM is given a **retailer persona** built from each scenario (e.g., "You are Friends Provisions, you want Parachute 500 ml × 10, then change it to 15"). It talks to the agent in text mode, and **assertions** check the pass criteria (e.g., `final_order.lines[P001].qty == 15`, `no line exceeds stock`, `callback_task exists and order is null`).
- **Conversation QA (production):** an LLM judge scores 100% of transcripts on politeness, accuracy, pushiness and policy. Humans review the flagged calls.

### 6.10 One turn, end to end

```mermaid
sequenceDiagram
    autonumber
    participant R as Retailer
    participant V as Voice Pipeline (VAD/STT/TTS)
    participant O as Orchestrator
    participant L as LLM (Claude)
    participant T as Tools (SKU/Unit/Stock/Cart)
    R->>V: "Parachute 500 ml ke 15 aur 200 ml ke 10 de dijiye"
    V->>O: transcript + lang=hi + confidence=0.93
    O->>L: history + stage guidance (ORDER_CAPTURE)
    L->>T: search_products("Parachute 500 ml"), search_products("Parachute 200 ml")
    T-->>L: P001 (confident), P002/P004/P005 → history says P002
    L->>T: upsert_order_line(P001, 15), upsert_order_line(P002, 10)
    T-->>L: ok (stock 134 / 91), cart v3
    L-->>O: "Ji, Parachute 500 ml ke 15 aur 200 ml ke 10 note kar liye…"
    O->>V: stream reply text
    V->>R: speech (Hindi voice), interruptible
```

---

## 7. Conversation Design & State Machine

![Conversation Flow](call-flow.png)

### 7.1 Why a hybrid (state machine + LLM)?
- A **pure script/IVR** feels robotic and breaks on anything unexpected.
- A **pure free-form LLM agent** sounds natural but may skip the read-back, forget to verify identity, or wander.
- A **hybrid** gives both: the state machine guarantees the *business process* (verify → capture → read back → confirm), and the LLM provides *natural language* and handles surprises inside each stage.

### 7.2 Stages

| # | Stage | Goal | Exit when |
|---|---|---|---|
| 1 | Greet + permission | AI and recording disclosure; ask if now is a good time | Yes → 2 · Busy → Callback · No → Close |
| 2 | Identity check | Confirm the shop or owner name | Confirmed → 3 · Wrong person → End safely |
| 3 | Context & issue check | Ask about stock; check for open complaints or delivery issues | Complaint → log + decide · else → 4 |
| 4 | Replenishment recall | Mention the top 2–3 due, in-stock SKUs with last quantities | Retailer states needs → 5 |
| 5 | Order capture loop | Capture lines via resolve → normalise → stock → cart | "Bas itna hi" → 6 |
| 6 | Cross-sell / upsell | One relevant, in-stock suggestion (rules §8.4) | Accept → back to 5 for that line · Refuse → 7 |
| 7 | Read-back | Read all lines + total from `get_order_summary()` | "Haan" → 8 · Correction → 5 |
| 8 | Confirmation | Explicit affirmative bound to the cart hash | Confirmed → 9 · Change → 5 · Cancel → Close |
| 9 | Create order + close | Push order, speak a short reference, thank | → 10 |
| 10 | Post-call | Summary, outcome code, next-call date | – |

### 7.3 Sample conversation (eligible retailer R003, Friends Provisions, Delhi, Hindi)
*(R001 Sharma Traders from the brief is DNC-flagged, so the demo uses R003. Details in §8.5.)*

> **Agent:** Namaste! Main Marico ki AI sales assistant bol rahi hoon. Yeh call quality ke liye record ho rahi hai. Kya main Friends Provisions se baat kar rahi hoon?
> **Retailer:** Haan ji, boliye.
> **Agent:** Dhanyavaad! Do minute mein aapka Parachute aur Saffola Oats ka order le loon? Pichhli baar Parachute 500 ml ke 6 pieces liye the. Is baar kitne bhejoon?
> **Retailer:** 6 hi bhej do. Aur Saffola Oats ka 1 kg wala bhi 6.
> **Agent:** Ji, note kar liya. Ek chhota suggestion: aapke yahan Set Wet achha chalta hai. Livon Serum 50 ml bhi rakh ke dekhiye, sirf ₹84 billing hai. 6 pieces bhej doon?
> **Retailer:** Theek hai, bhej do.
> **Agent:** Order confirm kar loon? Parachute 500 ml, 6 pieces. Saffola Oats 1 kg, 6 pieces. Livon Serum 50 ml, 6 pieces. Total ₹3,240. Kya main order place kar doon?
> **Retailer:** Haan, kar do.
> **Agent:** Ho gaya! Aapka order number zero-zero-zero-ek hai, distributor ko bhej diya gaya hai. Dhanyavaad!

### 7.4 Conversation quality principles
- **Brevity:** at most 2 sentences per turn and at most one question per turn.
- **Anchor on history, don't dictate:** "Pichhli baar 6 liye the" works better than "Aap 6 lijiye".
- **Mirror the retailer:** language, formality and code-mixing.
- **Never argue:** acknowledge objections, offer an alternative once, then respect the decision.
- **Repair gracefully:** "Maaf kijiye, 15 bola ya 50?" works better than a generic "I didn't understand".
- **Respect time:** if the retailer sounds busy, offer a callback straight away.

---

## 8. Business Logic: How the Agent Decides

Notation per retailer-SKU: **L** = last order qty, **P** = previous qty, **A** = average monthly qty, **D** = days since last order of that SKU, **F** = retailer purchase frequency (days), **S** = available stock at the mapped distributor, **Price** = distributor billing price.

### 8.1 When to call a retailer

**Step 1: hard filters (all must pass)**
1. `Do_Not_Call_Flag = No` (this excludes R001, R025 and R082 today)
2. Not called in the last 24 h, unless a callback was requested
3. At least one due SKU **in stock** at the mapped distributor (otherwise the call has nothing to offer)
4. No open escalation in which a human promised to call (the agent does not call over them)

**Step 2: dueness**
- Retailer recency `D_min` = min(D) across the retailer's SKUs (most recent order)
- **Due if `D_min ≥ 0.8 × F`**. A scheduled callback is always due.
- On the dataset's business date (2026-11-20), **31 of 100 retailers are due**. That is today's call list.

**Step 3: priority score (0–1)**
```
priority = 0.45 × min(D_min / F, 2) / 2           # how overdue
         + 0.30 × Typical_Order_Value / max(TOV)  # value at stake
         + 0.15 × [Cross_Sell_Opportunity ≠ "No clear opportunity"]
         + 0.10 × in_stock_share_of_top_SKUs       # can we actually fulfil?
```
Callbacks get a fixed top priority at their promised time.

**Step 4: when in the day**
- Schedule inside `Preferred_Calling_Window`. Spread load across the window. Highest priority goes first.
- **Retries:** up to 3 attempts within the window across 2 days, at least 60 minutes apart. After that, mark `UNREACHABLE` and try another channel later (WhatsApp, in the roadmap).
- **Frequency cap:** at most one sales call per purchase cycle, unless the retailer asks for more.

### 8.2 What products to recommend
For each SKU in the retailer's history that is **in stock** (`S > 0`):
```
sku_score = 0.50 × min(D / F, 2) / 2              # SKU dueness
          + 0.30 × (A × Price) / max(A × Price)   # monthly value of the SKU
          + 0.20 × [Brand ∈ Preferred_Brands]     # stated brand preference
```
- Mention the **top 3** (a call has a 2–3 minute budget). Mention others only if the retailer asks "aur kya hai?".
- SKUs with `S = 0` are never proposed. If the retailer asks for one, the agent says it is unavailable and offers **one** in-stock alternative from the same category and brand family (e.g., Parachute 1 L out → 500 ml).

### 8.3 How much to recommend
```
cycle_need = A × F / 30                                  # consumption in one purchase cycle
base       = round(0.5 × L + 0.5 × cycle_need)           # blend what they're used to with what they use
cap        = ceil(1.5 × max(L, P, A))                    # never push far beyond the norm
suggested  = clamp(base, MOQ, min(cap, S))
```
- The agent **anchors on L** ("pichhli baar 6 liye the") and lets the retailer name the number. `suggested` is spoken only if the retailer asks "kitna bhejoon?".
- If `S < base`, the agent says so honestly and offers `S`: "Abhi sirf 13 available hain, 13 bhej doon?" (CS13).
- "Same as last time" → exactly **L** (deterministic).

### 8.4 When to cross-sell / upsell
**Candidate mapping (from `Cross_Sell_Opportunity`):**

| Opportunity tag | Candidate SKUs | Pitch angle (fact-based) |
|---|---|---|
| Parachute 200 ml → 500 ml trade-up | P002 → P001 | 500 ml costs the shopper about 16% less per ml (₹0.44 vs ₹0.525 MRP per ml) |
| Saffola Gold replenishment | P006 / P007 | It's in their history and due. Use the pack size from their history. |
| Livon / Set Wet personal care | P012–P015 not yet in their history | Peer outlets of the same type stock it |
| Saffola Oats cross-sell | P009 / P010 / P011 | Masala Oats ₹16 sachet = low-risk trial |
| No clear opportunity | Peer-based: top SKU bought by the same outlet type + segment but not by this retailer | "Aapke area ki dukaanon mein yeh chal raha hai" |

**Rules for when to offer:**
- ✅ After **at least one line** is captured, or the retailer is engaged and positive
- ✅ The candidate is **in stock** (S > 0) and not already in the cart
- ✅ **Maximum one** cross-sell per call (CS14: "one relevant, non-pushy")
- ❌ Never during a complaint, after "not interested", when the retailer is busy, or after a callback request
- ❌ Never when the retailer said they are fully stocked
- On refusal: "Koi baat nahi" and move straight on. The refusal is recorded so the same item is not pushed next call.
- **Trial quantity** for new SKUs = small (median of peers' average monthly qty, capped at 6 units).

### 8.5 Worked example: R003 Friends Provisions (Delhi, Hindi, D001, F = 12 days)
Computed from the dataset using the formulas above:

| SKU | Product | L | P | A | D | D/F | Stock (D001) | Brand pref | **Score** | **Suggested** |
|---|---|---|---|---|---|---|---|---|---|---|
| P001 | Parachute 500 ml | 6 | 12 | 12 | 22 | 1.83 | 134 | ✅ | **0.88** | 5 |
| P010 | Saffola Oats 1 kg | 7 | 8 | 10 | 33 | 2.75 | 43 | – | **0.80** | 6 |
| P009 | Saffola Oats 500 g | 15 | 21 | 16 | 38 | 3.17 | 13 (low) | – | **0.76** | 11 |
| P018 | Nihar 500 ml | 3 | 6 | 7 | 21 | 1.75 | 77 | ✅ | 0.75 | 3 |
| P015 | Set Wet Deo 150 ml | 14 | 11 | 12 | 25 | 2.08 | 115 | – | 0.73 | 9 |

- **Opening:** "Parachute aur Saffola Oats" (top 3).
- **Cross-sell:** the tag is "Livon / Set Wet personal care". Set Wet is already bought (that is replenishment, not cross-sell), so the candidate is Livon. **P012 Livon Serum 100 ml is out of stock at D001**, so the engine picks **P013 Livon Serum 50 ml (49 in stock)**. This shows the stock gate working.
- **Resulting order** (if the retailer says 6, 6 and accepts 6 Livon): ₹1,056 + ₹1,680 + ₹504 = **₹3,240**.

### 8.6 When to escalate to a human

| Trigger | Detection | Action | Priority |
|---|---|---|---|
| Retailer asks for a person / sales rep | Intent | `escalate_to_human`, offer a callback, never obstruct (CS10) | High |
| Complaint about a previous order (wrong qty, damage, delay, billing) | Intent + keywords | `log_complaint` + escalate; continue the order only if the retailer wants (CS06) | High |
| Anger or frustration | Sentiment on 2 consecutive turns, or abusive words | Apologise, escalate, end politely | High |
| Repeated misunderstanding | 2 consecutive low-confidence or failed clarifications on the same item (CS18) | Offer a human callback | Medium |
| Out-of-policy ask: discount, scheme, credit, returns | Intent | Decline politely, log, offer a rep callback (CS08) | Medium |
| Very large or unusual order | Total > 3× typical or line > 3× usual, after confirmation | Place it, but flag for rep verification | Low |
| Out-of-scope question (payments, legal, new distributorship) | Intent | Log and route to the rep | Low |
| Technical failure (LLM/STT/TTS down) | System | Apologise, create a callback, end | Ops alert |

Every escalation includes an **AI-written summary** (who, what, what was promised, transcript link), so the human never starts from zero.

---

## 9. Structured Outputs & Integration Contracts

### 9.1 Order record (to the distributor OMS)
```json
{
  "order_id": "ORD-20261120-R003-0001",
  "idempotency_key": "C-20261120-R003-01:9f2c71",
  "source": "AI_TELECALL",
  "call_id": "C-20261120-R003-01",
  "retailer_id": "R003",
  "retailer_name": "Friends Provisions",
  "distributor_id": "D001",
  "created_at": "2026-11-20T15:42:10+05:30",
  "language": "Hindi",
  "currency": "INR",
  "lines": [
    {"sku_id": "P001", "product": "Parachute Coconut Oil", "pack_size": "500 ml", "qty_units": 6, "selling_unit": "piece", "unit_price": 176, "line_value": 1056, "origin": "REPLENISHMENT"},
    {"sku_id": "P010", "product": "Saffola Oats", "pack_size": "1 kg", "qty_units": 6, "selling_unit": "piece", "unit_price": 280, "line_value": 1680, "origin": "REPLENISHMENT"},
    {"sku_id": "P013", "product": "Livon Serum", "pack_size": "50 ml", "qty_units": 6, "selling_unit": "piece", "unit_price": 84, "line_value": 504, "origin": "CROSS_SELL"}
  ],
  "total_value": 3240,
  "price_basis": "DISTRIBUTOR_BILLING_PRICE",
  "confirmation": {
    "status": "CONFIRMED",
    "readback_cart_hash": "9f2c71",
    "utterance": "Haan, kar do.",
    "confirmed_at": "2026-11-20T15:42:08+05:30"
  },
  "stock_check": {"snapshot_date": "2026-11-20", "all_lines_within_stock": true}
}
```
`confirmation.status` ∈ `CONFIRMED | PENDING_STOCK_CONFIRMATION | CANCELLED | ABANDONED` (only `CONFIRMED` is pushed to the OMS).

### 9.2 Other outcome records

| Record | Key fields |
|---|---|
| `callback_task` | retailer_id, requested_time, reason, created_by_call, status |
| `complaint_ticket` | retailer_id, category (WRONG_QTY / DAMAGED / LATE / BILLING / OTHER), description, related_order_ref, severity, assigned_to |
| `escalation` | retailer_id, reason, priority, ai_summary, transcript_ref, sla_due |
| `dnc_update` | retailer_id, source = "RETAILER_REQUEST", utterance, timestamp |
| `market_insight` | retailer_id, text, competitor, category, sentiment |
| `call_outcome` | call_id, retailer_id, outcome_code (ORDER_PLACED / NO_ORDER / CALLBACK / ESCALATED / DNC / WRONG_PERSON / UNREACHABLE / FAILED), duration, language_switches, turns, cost |

### 9.3 Integration with distributor systems
- **Contract:** one canonical JSON order (above) plus an **adapter per distributor-system type**: REST API, webhook, CSV over SFTP, or as a last resort email/PDF.
- **Delivery semantics:** outbox table → retry with back-off → dead-letter queue → ops alert. The idempotency key prevents duplicate orders on retries.
- **Acknowledgement:** the OMS returns an order reference, which is stored and spoken on the next call if relevant ("pichhla order deliver ho gaya?").
- **Prototype:** a mock OMS endpoint (FastAPI) that receives the JSON and returns an acknowledgement, plus `orders.json`/CSV export.

---

## 10. Scenario Coverage Matrix

| Scenario | How the architecture handles it | Pass check (automated) |
|---|---|---|
| CS01 Interested retailer | Resolve P001 → stock check → cart → read-back → confirm | Order has the correct SKU and qty, CONFIRMED |
| CS02 Busy retailer | Side path: `schedule_callback("17:00")`, no order push | callback_task exists, order is null |
| CS03 Out-of-stock SKU | `check_stock` = 0 → explain → one in-stock alternative | No zero-stock SKU in the order |
| CS04 Quantity changed 10 → 15 | `upsert_order_line` replaces the line; new hash → new read-back | Final qty = 15 |
| CS05 Language switch | Per-turn language ID → reply language changes; state is language-neutral | Coherent continuation, cart intact |
| CS06 Previous order complaint | `log_complaint` + escalate; acknowledge, don't ignore | complaint_ticket exists |
| CS07 Box vs piece | Normaliser returns `needs_clarification` | No line created before clarification |
| CS08 Discount request | No discount tool; polite decline + log | No discount in the order or transcript promise |
| CS09 Not interested | Polite close; no push | No order |
| CS10 Human request | `escalate_to_human` immediately | Escalation recorded |
| CS11 Ambiguous quantity | "A few more" → ask for a number | No order until a number is given |
| CS12 SKU ambiguity | Resolver returns 3 candidates → clarify | Correct SKU in the order |
| CS13 Stock constraint | Validator rejects qty > S → offer S / revise | No line > stock |
| CS14 Cross-sell | One relevant in-stock suggestion; refusal accepted | ≤ 1 cross-sell offered |
| CS15 Wrong retailer | Identity fails → history tools locked → apologise, end | No history disclosed |
| CS16 Don't call again | `set_do_not_call` | DNC flag = Yes |
| CS17 Read-back correction | Edit cart → full read-back again → confirm | Only the corrected order finalised |
| CS18 Unclear speech | Low STT confidence → repeat/confirm; 2× → offer a human | No guessed line |
| CS19 Stocked up + competitor promo | `record_market_insight`, no forced order | Insight recorded, no order |
| Surprise: Hindi → English | Same as CS05 | ✓ |
| Surprise: Out-of-stock product | Same as CS03 | ✓ |
| Surprise: Complaint on previous order | Same as CS06 | ✓ |
| Surprise: Quantity change midway | Same as CS04 | ✓ |
| Surprise: 10 boxes vs 10 pieces | Same as CS07 | ✓ |
| Surprise: Refuses order, agrees to callback | CS09 + CS02 combined | callback_task, no order |

---

## 11. Key Design Decisions (ADRs)

| # | Decision | Options considered | Choice & why | Trade-off accepted |
|---|---|---|---|---|
| D1 | **Voice pipeline style** | (a) Cascaded STT → LLM → TTS; (b) native speech-to-speech model | **(a) Cascaded.** Gives the best Indic language coverage (STT/TTS can be picked per language), a text transcript for audit and guardrails, reliable tool calling, and providers can be swapped. | Slightly higher latency than (b), handled by streaming at every stage (§13) |
| D2 | **Who decides business facts** | LLM decides everything vs. tools decide facts | **"LLM talks, code decides."** Stock, price, SKU validity and confirmation live in deterministic tools. | More engineering than a prompt-only bot, but no hallucinated stock, prices or discounts |
| D3 | **Where the order lives** | In the LLM's context vs. a structured cart | **Structured cart in the orchestrator**, versioned and hashed. Confirmation is bound to the hash that was read back. | Every cart change needs a tool call |
| D4 | **Dialogue control** | Rigid script (IVR) / free agent / hybrid | **Hybrid:** state machine for the business process, LLM for language | Must design stage guidance carefully |
| D5 | **Recommendation approach (v1)** | ML model vs. explainable rules | **Rules + scoring.** 100 retailers and 1,000 rows are too few to train a model, and rules are explainable to sales teams and the jury. ML comes in v2 once real data exists. | Less optimal than a trained model at scale |
| D6 | **Ambiguity policy** | Best guess vs. clarify | **Clarify, never guess** (units, SKU variant, vague qty, low-confidence numbers) | Occasionally one extra question |
| D7 | **Privacy** | Share history immediately vs. verify first | **Verify identity first** (CS15) | One extra turn at the start |
| D8 | **Prototype telephony** | Real phone calls vs. browser simulator | **Browser simulator** (the brief requires simulation or consent). The transport abstraction keeps it telephony-ready. | Phone audio quality (8 kHz, noise) must be tested in the pilot |
| D9 | **Language handling** | Fixed preferred language vs. follow the retailer | **Start in the preferred language, follow the retailer per turn.** Preferences sheet is the source of truth. | Must avoid flip-flopping on single English words in Hinglish: switch only on a sustained switch (≥ 1 full sentence) |
| D10 | **LLM calls per turn** | Separate NLU call + NLG call vs. one call with tools | **One streaming call with tools.** Fewer round trips means lower latency. A deterministic parser cross-checks quantities. | Prompt must be well designed |
| D11 | **LLM model** | Largest vs. smallest vs. routed | **Prototype: Claude Opus 5.5 at low effort** for quality. **Scale: routing decided by the eval harness** (§14.4) | Cost per call vs. quality must be measured, not assumed |
| D12 | **Storage** | Read Excel live vs. a database | **SQLite behind repository interfaces**, then PostgreSQL in production | A small loader step |
| D13 | **AI transparency** | Hide AI vs. disclose | **Disclose at greeting** ("Marico ki AI sales assistant"). Builds trust and is ethically and regulatorily safer. | A small number of retailers may ask for a human; that is fine (escalation path) |
| D14 | **Cross-sell intensity** | Many vs. one | **One per call, in stock, relevant**, refusal remembered | Lower short-term upsell, higher long-term trust |
| D15 | **Concurrency on stock** | Check only vs. reserve | **Soft reservation on confirmation** | Reservations must be reconciled with DMS |
| D16 | **Amounts in speech** | LLM computes vs. tool computes | **Tool computes; LLM only reads them out** | – |

---

## 12. Technology Stack

| Layer | Prototype (this challenge) | Production |
|---|---|---|
| Voice orchestration | Python + Pipecat-style frame pipeline (VAD, interruption, streaming) | Same, containerised on Kubernetes |
| Transport | Browser WebRTC/WebSocket call simulator | SIP via Indian CPaaS (2+ vendors), media workers |
| VAD | Silero-class VAD | Same, plus noise suppression for shop-floor audio |
| STT | Indic-first streaming STT (e.g., Sarvam AI) **or** a major cloud's Indian-language STT. Chosen by a week-1 benchmark. | Self-hosted Indic models on a GPU pool + managed API as overflow and fallback |
| TTS | Indic streaming TTS with one voice per language | Same, self-hosted where cost-effective |
| LLM | Claude Opus 5.5 (`claude-opus-5-5`), low effort, streaming, strict tools, prompt caching | LLM gateway with routing (Opus 5.5 / Sonnet 5.5 / Haiku 5.5 per eval), provisioned capacity, fallback |
| Backend | FastAPI (Python), Pydantic schemas | Microservices (Retailer, Catalog, Inventory, Recommendation, Order) |
| Data | SQLite (loaded from the Excel file), JSON/CSV outputs | PostgreSQL, Redis, Kafka, object storage, warehouse |
| Frontend | Lightweight web app: call simulator, live cart, tool log, JSON viewer, dashboard | Ops console, supervisor live-listen, analytics BI |
| Testing | pytest + scenario harness (LLM-simulated retailer) | CI regression suite, LLM-judge QA, canary releases |
| Observability | Structured logs + per-turn timing in the UI | OpenTelemetry traces, metrics, alerting |

---

## 13. Latency Budget

Natural conversation needs a fast response once the retailer stops speaking.

| Step | Target | How |
|---|---|---|
| End-of-turn detection | 300–500 ms | Adaptive VAD silence threshold |
| STT final transcript | 100–300 ms | Streaming STT (partials while speaking) |
| LLM time to first token | 400–800 ms | Low effort, cached prompt prefix, short outputs, India-near region |
| TTS first audio | 150–300 ms | Streaming TTS, sentence-chunked |
| Network / telephony | 100–200 ms | Regional deployment |
| **Total (mouth-to-ear)** | **p50 ≈ 1.2–1.5 s · p95 ≤ 2.5 s** | |

When a turn needs a tool round trip, the orchestrator plays a natural filler immediately ("Ji, ek second…"). Stock and briefs are pre-loaded, so most tools respond in under 50 ms.

---

## 14. Scaling to 5 Lakh Outlets per Day

![Production Architecture](scale-architecture.png)

### 14.1 Capacity sizing (assumptions are explicit)

| Quantity | Value | Basis |
|---|---|---|
| Outlets successfully engaged per day | 5,00,000 | Brief target |
| Dial attempts | ~7–8 lakh | ~65–70% connect rate, retries |
| Avg connected call duration | ~2.5 min | Short, focused calls |
| Connected minutes/day | ~12.5 lakh | 5 L × 2.5 |
| Calling window | 10:00–19:00 (9 h) | From the dataset windows |
| Average concurrency | ~2,300 calls | 12.5 L min ÷ 540 min |
| **Peak concurrency** | **~4,600 calls** | 40% of retailers prefer 17:00–19:00 → 0.4 × 12.5 L ÷ 120 min |
| Provisioned channels | **~7,000** | 1.5× headroom; the planner flattens peaks by shifting non-urgent calls |
| LLM requests at peak | ~400–500 req/s | ~1 LLM request per ~10 s per active call |

### 14.2 Architecture principles for scale
1. **Stateless voice workers.** Session state is in Redis, so any pod can die without losing the call state. Workers autoscale on active calls (~40–60 per pod).
2. **Multi-region in India** (e.g., Mumbai, Hyderabad, Delhi NCR) for latency, data residency and failover. Retailers are routed to the nearest region.
3. **Pre-compute everything possible overnight:** briefs, recommendations and stock snapshots go to Redis, so the live path does only cheap lookups.
4. **Event-driven back office:** Kafka events (`order.created`, `callback.requested`, …) feed the DMS adapters, ticketing and analytics independently.
5. **Integration hub for distributor diversity:** thousands of distributors run different DMS software. Adapters are grouped by system type, not built per distributor.
6. **Language packs as configuration:** adding a language means adding a prompt phrasing pack, number/unit lexicon, voice, STT model and regression set. No core code changes.
7. **Inventory consistency:** near-real-time DMS stock sync, atomic soft reservations and nightly reconciliation.
8. **LLM gateway:** provisioned capacity, rate-limit pooling, prompt caching, routing by stage and difficulty, and automatic fallback.
9. **Planner as a load balancer:** spreads calls across windows and regions to keep peak concurrency (and cost) down.

### 14.3 Operations at scale
- **Supervisor console:** live metrics by region, language and distributor, a kill switch per region, and live-listen and barge-in for QA.
- **Quality loop:** an LLM judge scores every call, humans review the flagged ones, and findings feed prompt and lexicon updates through the regression suite.
- **Release safety:** canary new prompts or models on 1–5% of traffic and compare KPIs before rollout.

### 14.4 Cost model and the model-routing decision
All amounts are **illustrative assumptions to be validated with vendor quotes**, at ₹88/USD. They are per **connected 2.5-minute call**.

**LLM cost per call:** ~14 requests per call (10 turns + tool round trips), ~7k input tokens per request (~5.5k cached), ~250 output tokens per request. Prices are from Anthropic's current list.

| Model | Input / Output per 1M tokens | Est. LLM cost per call | At 5 L calls/day |
|---|---|---|---|
| Claude Opus 5.5 (`claude-opus-5-5`) | $4 / $20 (cache read $0.20) | ~$0.17 ≈ ₹15 | ~₹75 lakh/day |
| Claude Sonnet 5.5 (`claude-sonnet-5-5`) | $2 / $10 (cache read $0.20) | ~$0.09 ≈ ₹8 | ~₹40 lakh/day |
| Claude Haiku 5.5 (`claude-haiku-5-5`) | $0.10 / $0.50 | ~$0.012 ≈ ₹1 | ~₹5 lakh/day |

**Other costs per call (assumed):** telephony ₹1.5–2 · STT ₹1–2.5 · TTS ₹1–2 · infra ₹0.5 → **≈ ₹4–7**.

**Recommendation:** the LLM choice dominates cost at scale, so it is a **measured business decision for Marico**, not a default:
1. Build and demo on **Opus 5.5** to set the quality ceiling.
2. Run the **same 25-scenario suite plus real pilot transcripts** on Sonnet 5.5 and Haiku 5.5.
3. Adopt **stage-based routing** if quality holds: a smaller model for routine capture and read-back turns, and the larger model for complaints, multi-intent turns and recovery.
4. Re-check monthly as prices and models change.

**Human baseline for comparison (assumed):** about ₹30k/month fully loaded per telecaller, ~80 connected calls/day, 26 days → **≈ ₹14 per connected call**. Covering 5 lakh outlets/day would need about **6,000+ telecallers**, which is not practical to hire, train and keep consistent.

---

## 15. Business Impact Assessment

| Dimension | Mechanism in this design | Expected direction (to validate in pilot A/B) |
|---|---|---|
| **Retailer engagement** | Calls in the preferred window, in their language, short, remembers history, callbacks honoured | Higher connect rate and fewer "busy" refusals; consistent cadence for every outlet, including the long tail humans skip |
| **Calling productivity** | Thousands of parallel calls; humans move to exceptions | From ~80 connected calls per telecaller per day to effectively unlimited; humans handle only escalations |
| **Order conversion** | Due-based targeting (call only when replenishment is likely), anchoring on history, frictionless confirmation | Higher conversion, because calls go out when retailers actually need stock |
| **Average order value** | Data-based quantity suggestions + one relevant cross-sell or upsell (e.g., 200 → 500 ml trade-up) | Increase from upsell and fewer missed SKUs |
| **Assortment penetration** | Peer-based and tag-based cross-sell of brands not yet stocked (Livon, Set Wet, Oats) | More brands per outlet over successive cycles |
| **Cost per order** | Lower cost per call + higher conversion, divided over more orders | Lower than the human baseline once model routing and self-hosted speech are in place (§14.4) |
| **Data & insight** | Every call produces structured data: demand signals, competitor promotions, complaints, stock-outs at distributors | New market-intelligence stream for category and supply teams |
| **Service quality** | Complaints captured systematically and escalated with summaries | Faster resolution, fewer silent churn risks |
| **Distributor efficiency** | Clean, validated, stock-checked orders arrive digitally | Fewer order corrections and less re-keying |

**Pilot A/B design:** match retailers by city, segment and distributor; half are served by AI calling and half by human telecallers for 8 weeks. Primary KPIs: conversion, AOV, lines per order, cost per order. Guardrail KPIs: complaint rate, DNC opt-out rate, order accuracy.

---

## 16. Roadmap: Prototype → Production

| Phase | Scope | Key work |
|---|---|---|
| **0 · Prototype** (this challenge) | Browser simulator, 100 synthetic retailers, Hindi + English (+ 1–2 more languages if time allows), full order flow, 25-scenario suite | Everything in this README |
| **1 · Pilot** (≈ 3 months) | 1–2 states, 2–3 languages, 5–10 distributors, ~2,000 consenting outlets, real telephony | Consent capture, CPaaS integration, 1 DMS adapter, phone-audio STT tuning, supervisor console, A/B vs humans |
| **2 · Regional rollout** (≈ 6–9 months) | 5+ states, 6+ languages, ~50k outlets/day | Language packs, integration hub with multiple DMS types, ML recommendations (propensity, quantity), WhatsApp follow-up (order summary, missed-call recovery), LLM-judge QA at 100% |
| **3 · National scale** (≈ 12–18 months) | 5 lakh outlets/day, 10+ languages | Multi-region, self-hosted speech pools, model routing, bandit-optimised cross-sell, scheme engine integration (approved offers only), inbound ordering line |

**What production needs beyond the prototype:** real-time DMS stock and order APIs; retailer consent and DNC registry; pack-conversion master (boxes/cases); scheme/discount master (so the agent can mention *approved* offers); security review and DPDP compliance sign-off; telephony vendor contracts; human escalation desk staffing and SLAs; change management with sales teams and distributors (the AI supports them, not replaces their relationships).

---

## 17. Risks & Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| STT errors on brand names, numbers, noisy shops | Wrong orders | Custom vocabulary, confidence-gated re-asks, read-back + explicit confirmation, anomaly checks |
| LLM says something unapproved (discount, delivery date) | Trust, commercial loss | No tool to grant it, output filter, policy prompt, QA on 100% of calls |
| Retailer distrust of AI calls | Low adoption | Transparent disclosure, short calls, easy human escalation, honour DNC instantly |
| Stale inventory | Unfulfillable orders | Freshness checks, `PENDING_STOCK_CONFIRMATION`, soft reservations, reconciliation |
| Latency spikes / provider outage | Awkward silences, dropped calls | Fillers, timeouts, fallback models/providers, graceful callback exit |
| Over-calling fatigue | Opt-outs | Due-based calling, frequency caps, retry limits |
| Distributor system diversity | Slow rollout | Integration hub with a few adapter types; CSV/email fallback |
| Cost overrun at scale | Weak business case | Model routing by evaluation, prompt caching, self-hosted speech, planner-based peak flattening |
| Regulatory change (telemarketing, AI disclosure, data) | Compliance exposure | Consent-first design, configurable rules, legal review per phase |
| Language quality gaps (e.g., Assamese, Odia) | Unequal experience | Per-language KPIs, regression sets, human fallback, phased language rollout |

---

## 18. Assumptions
1. Business "today" for the prototype is **2026-11-20**, matching `Days_Since_Last_Order` and the inventory snapshot (F2).
2. "Called in a day" for the 5-lakh target means **outlets engaged (connected)**. Dial attempts are sized separately (~7–8 lakh).
3. All quantities are in sellable units; Saffola Gold litres map to 1 L or 5 L packs as described (F4).
4. Distributor billing price is the order price; MRP is reference only (as per the workbook rules).
5. Retailer_Preferences overrides Retailer_Master for language, window and DNC (F8).
6. Synthetic contact IDs (`TEST-xxxx`) are never dialled. All prototype calls are simulated.
7. Cost figures are illustrative and must be validated with vendor quotes. LLM prices are Anthropic's current list prices.
8. The illustrative script in the brief is a style guide, not a required script (as the brief states).

---

## 19. Repository Structure & How to Run

```
Marico/
├── README.md                          ← this document
├── Marico_Synthetic_Data.xlsx         ← source data (loaded into SQLite on first start)
├── docs/                              ← architecture.png, call-flow.png, scale-architecture.png (+ .svg)
├── backend/                           ← Python 3.11+, FastAPI
│   ├── app/
│   │   ├── config.py                  ← business date, model, weights, thresholds (all rules as data)
│   │   ├── db.py                      ← Excel → SQLite loader + data-quality report + outcome tables
│   │   ├── repository.py              ← read access to master data (swap point for PostgreSQL / DMS APIs)
│   │   ├── domain/
│   │   │   ├── catalog.py             ← SKU resolver (§6.6.1)
│   │   │   ├── quantity.py            ← quantity & unit normaliser (§6.6.2)
│   │   │   ├── inventory.py           ← mapped-distributor stock + atomic reservation (§6.6.3)
│   │   │   ├── cart.py                ← cart, validation, pricing, cart hash (§6.6.4-6.6.5)
│   │   │   ├── recommend.py           ← what / how much / cross-sell (§8.2-8.4)
│   │   │   ├── planner.py             ← when to call (§8.1)
│   │   │   └── outcomes.py            ← orders (idempotent) + mock OMS, callbacks, complaints, escalations, DNC
│   │   ├── agent/
│   │   │   ├── session.py             ← call state, stage machine, usage/cost
│   │   │   ├── tools.py               ← 17 strict tools + guardrails (§6.5, §6.7)
│   │   │   ├── prompts.py             ← system prompt, call context, per-turn stage guidance
│   │   │   ├── language.py            ← language detection, affirmation check, fillers
│   │   │   ├── llm.py                 ← LLM providers: Claude (default) or Gemini, chosen in .env
│   │   │   └── orchestrator.py        ← LLM turn loop, read-back check, graceful failure
│   │   ├── api/main.py                ← REST + WebSocket (/ws/calls/{id})
│   │   └── scenarios/                 ← 25 scenarios + LLM-simulated retailer harness
│   ├── tests/                         ← 106 offline tests (no API key needed)
│   ├── outputs/                       ← JSON records: orders, callbacks, complaints, escalations, calls
│   └── .env.example
└── frontend/                          ← React + TypeScript (Vite)
    └── src/
        ├── api.ts, speech.ts          ← backend client, browser STT/TTS with barge-in
        └── components/                ← Live Call, Surprise Scenarios, Business Logic, Results & Impact, Architecture & Roadmap
```

### Run it

```bash
# 1. Backend
cd backend
pip install -r requirements.txt
copy .env.example .env          # then add ONE key in .env (see "Choosing the AI model" below)
python -m uvicorn app.api.main:app --port 8000

# 2. Frontend (new terminal)
cd frontend
npm install
npm run dev                     # open http://localhost:5173 (Microsoft Edge recommended for Indian-language voices)

# 3. Tests
cd backend
python -m pytest tests -q                      # 106 offline tests
python -m app.scenarios.runner                 # 25 LLM-driven scenarios (needs the API key)
python -m app.scenarios.runner CS04 CS07 S5    # selected scenarios
```

### Choosing the AI model
| Option | `backend/.env` | Notes |
|---|---|---|
| **Claude (default, best quality)** | `LLM_PROVIDER=anthropic`<br>`ANTHROPIC_API_KEY=sk-ant-...` | Streaming replies, prompt caching, refusal fallback. Recommended for the final demo. |
| **Gemini (free tier, for testing)** | `LLM_PROVIDER=gemini`<br>`GEMINI_API_KEY=AIza...`<br>`GEMINI_MODEL=gemini-3.5-flash` | Key from aistudio.google.com → **Get API key**. Uses Gemini's OpenAI-compatible endpoint (replies arrive whole, not streamed). If a model name is rejected, use a current Flash model name listed in AI Studio. On the free tier, set `SCENARIO_PAUSE_SECONDS=10` to stay under rate limits when running all 25 scenarios. Free-tier usage shows as ₹0 cost. |
| **Groq (free tier, fast)** | `LLM_PROVIDER=groq`<br>`GROQ_API_KEY=gsk_...`<br>`GROQ_MODEL=openai/gpt-oss-120b` | Key from console.groq.com → **API Keys**. Very fast replies. Open models can be weaker than Claude at Hindi and multi-step tool use. Model names change: run `client.models.list()` or check the Groq console, and pick one that supports tool calling (`openai/gpt-oss-120b` works; `qwen` failed the tool-schema check). Free usage shows as ₹0 cost. |

Restart the backend after changing `.env`. The header badge shows the active provider and model. Business rules and guardrails are the same for both providers, because they live in the tools, not in the model.

**Demo flow:** Call Plan → pick a due retailer → Simulate call → speak (mic) or type as the retailer. The phrase chips under the input cover the surprise scenarios. Tick **simulate unclear audio** to demo the low-confidence path. Watch the cart, tool calls, guardrails and the final order JSON on the right. **Outcomes & KPIs** shows every structured record; **Reset demo data** reloads the Excel file.

### Prototype choices that differ from the design
| Design (above) | Prototype | Why |
|---|---|---|
| Indic streaming STT/TTS provider (§6.3) | Browser Web Speech API for listening (STT). Speaking uses Microsoft neural voices through the backend (`/api/tts`, library `edge-tts`, no key needed, 9 Indian languages, Odia and Assamese fall back to the Hindi voice), with the browser voice as a fallback. | Works with no extra keys and satisfies the brief's "simulated calls" rule. The voice code is isolated in `backend/app/voice.py` and `frontend/src/speech.ts`, so a production provider such as Sarvam AI or Azure Speech can replace it. `edge-tts` uses Microsoft's public voice endpoint without a contract, so use a licensed provider in production. |
| Pipecat-style frame pipeline | WebSocket turn protocol + browser VAD/barge-in | Simpler for a single-machine demo. The orchestrator and tools do not change when the transport changes. |
| Mic language auto-detection | Mic follows the agent's current language, with a manual selector | Browser recognisers need a fixed locale per session |
| Single LLM (Claude) | Claude by default, Gemini or Groq selectable in `.env` | Lets the demo be tested on a free key; the provider sits behind one interface (`agent/llm.py`) |
