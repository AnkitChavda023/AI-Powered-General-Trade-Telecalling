# AI-Powered General Trade Telecalling Agent
# AI-Powered General Trade Telecalling

An AI calling agent that phones kirana retailers in their own language, suggests what they need from their purchase history, and captures a confirmed, stock-checked order for the distributor.
It runs on a live voice model with guarded business tools, handles callbacks, complaints and human escalation, and is designed to scale from a pilot to 5 lakh outlets a day.

Built for the **Marico AI Sales Transformation build challenge**. All retailer, product and stock data is synthetic and comes from the challenge workbook.

![Stores page](docs/screenshots/stores.png)

---

## Contents

1. [What it does](#what-it-does)
2. [How it works](#how-it-works)
3. [Quick start](#quick-start)
4. [Using the app](#using-the-app)
5. [Configuration](#configuration)
6. [Tests](#tests)
7. [Project structure](#project-structure)
8. [Outputs and API](#outputs-and-api)
9. [Documents and presentations](#documents-and-presentations)
10. [Limitations](#limitations)
11. [Troubleshooting](#troubleshooting)

---

## What it does

| Requirement from the brief | How the prototype handles it |
|---|---|
| Two-way voice call | Live voice through the browser microphone; the retailer can interrupt the agent at any time |
| Identify the retailer | Confirms the shop first; purchase history stays locked until then |
| Retailer's language | Starts in the retailer's preferred language and follows a switch (for example Hindi to English) |
| Personalise from history | Recalls the last order and the items that are due |
| Products, prices, pack sizes | Searches the 20-SKU catalogue with billing price and stock |
| Colloquial quantities | Understands "do darjan", "pichhli baar jitna"; asks when the retailer says "boxes" or "thoda zyada" |
| Inventory check | Checks the retailer's mapped distributor; never accepts more than available stock |
| Cross-sell and upsell | One relevant suggestion per call, only after an item is ordered |
| Read back and confirm | Reads back every line and the total, then needs a clear "yes" |
| Structured order | Writes an order record (JSON) and sends it to a mock distributor order system |
| Exceptions | Callback, complaint, human escalation, do-not-call, discount requests, wrong person |

---

## How it works

![Live call architecture](docs/presentations/img/architecture-live.png)

**The model talks; the code decides.**

1. The browser streams the retailer's voice to the FastAPI server.
2. The server relays it to **Gemini Live**, which hears and speaks in one model (voice "Kore").
3. Whenever the agent needs facts or wants to act, it calls one of **17 guarded tools**: identity check, product search, stock, quantity rules, cart, read-back, confirm, callback, complaint, escalation and others.
4. The tools enforce the business rules in code. The model cannot place an order without a full read-back and a "yes", cannot exceed stock, and cannot invent a discount.
5. Every call is saved with its transcript, tool calls and outcome. Confirmed orders go to the distributor system.

The full design, including when to call, what and how much to recommend, when to cross-sell and when to escalate, is in [docs/DESIGN.md](docs/DESIGN.md).

---

## Quick start

### What you need

| Tool | Version | Check |
|---|---|---|
| Python | 3.11 or newer (tested on 3.14) | `python --version` (on Windows also try `py --version`) |
| Node.js | 20 or newer | `node --version` |
| Browser | Chrome or Edge, with a microphone | |
| Gemini API key | Free key works for trying it | [Google AI Studio](https://aistudio.google.com/apikey) → **Create API key** |

### 1. Get the code

```bash
git clone <repository-url>
cd <repository-folder>
```

### 2. Start the backend

```bash
cd backend
python -m venv .venv
```

Activate the environment:

```bash
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate
```

Install and configure:

```bash
pip install -r requirements.txt
cp .env.example .env            # Windows: copy .env.example .env
```

Open `backend/.env` and paste your key:

```
GEMINI_API_KEY=your-key-here
```

Run the server:

```bash
python -m uvicorn app.api.main:app --port 8000
```

On first start it loads `Marico_Synthetic_Data.xlsx` into a local SQLite database. Leave this terminal open.

### 3. Start the frontend (new terminal)

```bash
cd frontend
npm install
npm run dev
```

### 4. Make a call

1. Open **http://localhost:5173**. The header should show **AI ready**.
2. On **Stores**, pick a store marked **Due** and press **Call**.
3. Allow the microphone when the browser asks.
4. The agent greets you and asks if this is the store. Answer as the shopkeeper, for example: *"Haan ji, bol raha hoon."*
5. Order something: *"Parachute 500 ml ke 10 bhej do."*
6. When it reads the order back, say *"Haan, confirm kar do."* The order panel on the right shows the confirmed order and its JSON.

You can also type replies instead of speaking.

---

## Using the app

| Page | What it is for |
|---|---|
| **Stores** | All 100 retailers. Filter by due today, call back or language; search by name or city |
| **Live Call** | The call screen: store brief before the call; live transcript, order, agent tools and outputs during it |
| **Surprise Scenarios** | One click to start a call set up for each surprise test in the brief |
| **Business Logic** | When to call, what and how much to recommend, when to cross-sell, when to escalate |
| **Results & Impact** | Impact scorecard and every saved call, order, callback, complaint and escalation. **Reset demo data** reloads the workbook |
| **Architecture & Roadmap** | Diagrams, scale sizing and roadmap |

### Things to try on a call

| Say this | What should happen |
|---|---|
| "Abhi busy hoon, 5 baje call karna" | Callback booked for 17:00, no order pushed |
| "Pichhla order galat aaya tha, 12 ki jagah 6 aaye" | Complaint logged and escalated to the sales team |
| "10 box bhej do" | Agent asks how many pieces, because pack conversion is not in the data |
| "Parachute ki chhoti bottle" | Agent asks which product and pack size |
| "15 nahi, 20 kar do" | The line is replaced, not duplicated |
| "Can we talk in English?" | Agent continues in English |
| "Mujhe kisi insaan se baat karni hai" | Escalated to a human sales representative |
| "Mujhe dobara call mat karna" | Do-not-call set at once |

Retailers **R001, R025 and R082** are on the do-not-call list, so the app refuses to call them. The business date is fixed at **2026-11-20** to match the data.

---

## Configuration

All settings are in `backend/.env` (copy it from `backend/.env.example`). Only `GEMINI_API_KEY` is required.

| Setting | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | (empty) | **Required.** Key for the live voice call |
| `GEMINI_LIVE_MODEL` | `gemini-3.8-live` | Live voice model |
| `GEMINI_LIVE_VOICE` | `Kore` | Agent voice |
| `LLM_PROVIDER` | `gemini` | Text model for the automated scenario tests: `gemini`, `groq` or `anthropic` |
| `GEMINI_MODEL` | `gemini-3.5-flash` | Text model when `LLM_PROVIDER=gemini` |
| `GROQ_API_KEY`, `GROQ_MODEL` | | Optional, when `LLM_PROVIDER=groq` |
| `ANTHROPIC_API_KEY`, `AGENT_MODEL` | | Optional, when `LLM_PROVIDER=anthropic` |
| `SCENARIO_PAUSE_SECONDS` | `10` | Pause between automated scenarios, to stay under free-tier limits |

Restart the backend after you change `.env`. Never commit `.env`; it is already in `.gitignore`.

---

## Tests

From the `backend` folder, with the environment active:

```bash
python -m pytest -q                       # 124 offline tests, no API key needed
python -m app.scenarios.runner            # 25 call scenarios with an AI-simulated retailer (uses LLM_PROVIDER)
python -m app.scenarios.runner CS07 S5    # run selected scenarios only
```

The 25 scenarios are the 19 from the workbook (CS01–CS19) plus the 6 surprise scenarios in the brief (S1–S6). On free API tiers a full run can hit daily limits; run a few at a time if needed.

---

## Project structure

```
.
├── README.md                     ← this file
├── Marico_Synthetic_Data.xlsx    ← challenge data (loaded on first start)
├── backend/                      ← Python, FastAPI
│   ├── app/
│   │   ├── api/main.py           ← REST and WebSocket endpoints
│   │   ├── agent/
│   │   │   ├── live.py           ← Gemini Live call bridge
│   │   │   ├── tools.py          ← the 17 guarded tools and their rules
│   │   │   ├── prompts.py        ← agent instructions and call context
│   │   │   ├── session.py        ← call state and stages
│   │   │   ├── orchestrator.py   ← text-mode turn loop (used by tests)
│   │   │   ├── llm.py            ← text model providers
│   │   │   └── language.py       ← language detection, "yes" check
│   │   ├── domain/
│   │   │   ├── catalog.py        ← product and pack-size resolver
│   │   │   ├── quantity.py       ← quantity and unit rules
│   │   │   ├── inventory.py      ← stock and atomic reservation
│   │   │   ├── cart.py           ← order lines, validation, pricing
│   │   │   ├── recommend.py      ← what, how much, cross-sell
│   │   │   ├── planner.py        ← who to call and when
│   │   │   └── outcomes.py       ← orders, mock distributor system, callbacks, complaints
│   │   ├── scenarios/            ← 25 test scenarios and the simulated retailer
│   │   ├── db.py                 ← Excel → SQLite loader and data checks
│   │   └── config.py             ← settings and business rules
│   ├── tests/                    ← automated tests
│   ├── requirements.txt
│   └── .env.example
├── frontend/                     ← React 19, TypeScript, Vite
│   └── src/
│       ├── components/           ← pages: stores, call, scenarios, logic, impact, architecture
│       ├── live.ts               ← microphone capture and audio playback
│       └── api.ts                ← backend client
└── docs/
    ├── DESIGN.md                 ← full architecture and business design
    ├── ARCHITECTURE_VERSIONS.md  ← version history of the implementation
    ├── presentations/            ← solution and scalability decks (HTML and PDF)
    └── versions/                 ← records of each version
```

---

## Outputs and API

Created when the backend runs (both folders are ignored by git):

| Path | Contents |
|---|---|
| `backend/runtime/marico.db` | SQLite database: workbook data plus every order, call and record |
| `backend/outputs/orders/` | One JSON file per confirmed order |
| `backend/outputs/calls/` | One JSON file per call: transcript, tools used, outcome |
| `backend/outputs/callbacks/`, `complaints/`, `escalations/` | One JSON file per record |

Main endpoints (the server runs on port 8000):

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Status and whether the key is set |
| GET | `/api/retailers` | All retailers with call priority |
| GET | `/api/retailers/{id}` | Brief for one store: history, suggestions, stock |
| POST | `/api/calls` | Start a call (`{"retailer_id": "R003"}`) |
| WS | `/ws/live/{call_id}` | Live voice call |
| GET | `/api/outcomes` | All saved orders, calls and records with KPIs |
| POST | `/api/admin/reset` | Reload the workbook and clear saved records |

---

## Documents and presentations

| Document | What it covers |
|---|---|
| [Solution presentation (PDF)](docs/presentations/solution-presentation.pdf) | Architecture, technology stack, key integrations (5 slides) |
| [Scalability approach (PDF)](docs/presentations/scalability-approach.pdf) | Scaling from a pilot to 5 lakh retailers a day (3 slides) |
| [Design document](docs/DESIGN.md) | Full design: [business logic](docs/DESIGN.md#8-business-logic-how-the-agent-decides), [scaling](docs/DESIGN.md#14-scaling-to-5-lakh-outlets-per-day), [business impact](docs/DESIGN.md#15-business-impact-assessment), [roadmap](docs/DESIGN.md#16-roadmap-prototype--production) |
| [Live call architecture](docs/versions/v2-live-architecture.md) | How the live voice version works |
| [Requirements and scale audit](docs/versions/v2.6-requirements-and-scale-audit.md) | Each requirement checked against the code, plus load test results |
| [Version history](docs/ARCHITECTURE_VERSIONS.md) | Every implementation strategy, in order |

---

## Limitations

- Calls use the browser microphone, not a phone line. Real calls need a SIP telephony provider (see the scalability deck).
- The distributor order system is a mock that acknowledges each order.
- Live calls have been tested in Hindi and English. Other languages in the data are supported by the voice model but not yet tested.
- Free API keys have daily limits, so long sessions may stop until the next day.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| Header shows **Backend offline** | Start the backend (step 2) and keep its terminal open |
| Header shows **No API key** | Add `GEMINI_API_KEY` to `backend/.env` and restart the backend |
| "Python was not found" on Windows | Use `py` instead of `python` |
| No sound, or the agent cannot hear you | Allow the microphone for `localhost` in the browser, and use Chrome or Edge |
| "Live mode failed" or the call stops | The free key may have hit its limit; wait or use another key |
| Port 8000 or 5173 already in use | Stop the other program, or run the backend on another port and start the frontend with `VITE_BACKEND_PORT=<port> npm run dev` |
| Data looks changed after many tests | Press **Reset demo data** on Results & Impact |
