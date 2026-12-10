from __future__ import annotations

import os
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent
load_dotenv(BACKEND_DIR / ".env")

DATA_XLSX = Path(os.getenv("DATA_XLSX", PROJECT_DIR / "Marico_Synthetic_Data.xlsx"))
if not DATA_XLSX.is_absolute():
    DATA_XLSX = (BACKEND_DIR / DATA_XLSX).resolve()
RUNTIME_DIR = BACKEND_DIR / "runtime"
OUTPUTS_DIR = BACKEND_DIR / "outputs"
DB_PATH = RUNTIME_DIR / "marico.db"

BUSINESS_DATE = date(2026, 11, 20)

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "anthropic").strip().lower()


def _chat_provider(prefix: str, base_url: str, model: str, simulator_model: str, per_minute: str,
                   reasoning_effort: str = "", fallback_model: str = "") -> dict:
    api_key = os.getenv(f"{prefix}_API_KEY", "")
    if prefix == "GEMINI" and not api_key:
        api_key = os.getenv("GOOGLE_API_KEY", "")
    chat_model = os.getenv(f"{prefix}_MODEL", model)
    return {
        "key_name": f"{prefix}_API_KEY",
        "api_key": api_key,
        "base_url": os.getenv(f"{prefix}_BASE_URL", base_url),
        "model": chat_model,
        "simulator_model": os.getenv(f"{prefix}_SIMULATOR_MODEL", simulator_model or chat_model),
        "fallback_model": os.getenv(f"{prefix}_FALLBACK_MODEL", fallback_model),
        "requests_per_minute": int(os.getenv(f"{prefix}_REQUESTS_PER_MINUTE", per_minute)),
        "reasoning_effort": os.getenv(f"{prefix}_REASONING_EFFORT", reasoning_effort).strip(),
    }


CHAT_PROVIDERS = {
    "gemini": _chat_provider("GEMINI", "https://generativelanguage.googleapis.com/v1beta/openai/",
                             "gemini-3.5-flash", "", "5", fallback_model="gemini-3.5-flash-lite"),
    "groq": _chat_provider("GROQ", "https://api.groq.com/openai/v1",
                           "openai/gpt-oss-120b", "openai/gpt-oss-20b", "25", "low", "openai/gpt-oss-20b"),
}
GEMINI_LIVE_MODEL = os.getenv("GEMINI_LIVE_MODEL", "gemini-3.8-live")
GEMINI_LIVE_VOICE = os.getenv("GEMINI_LIVE_VOICE", "Kore")
LIVE_PRICING = {"in_TEXT": 0.75, "in_AUDIO": 3.00, "out_TEXT": 4.50, "out_AUDIO": 12.00}
SCENARIO_PAUSE_SECONDS = float(os.getenv("SCENARIO_PAUSE_SECONDS", "0"))

AGENT_MODEL = os.getenv("AGENT_MODEL", "claude-opus-5-5")
AGENT_EFFORT = os.getenv("AGENT_EFFORT", "low")
SIMULATOR_MODEL = os.getenv("SIMULATOR_MODEL", "claude-opus-5-5")
AGENT_REFUSAL_FALLBACK = os.getenv("AGENT_REFUSAL_FALLBACK", "true").lower() == "true"
AGENT_MAX_TOKENS = 4096
MAX_TOOL_ROUNDS_PER_TURN = 6

MODEL_PRICING = {
    "claude-opus-5-5": (4.00, 20.00, 0.20, 5.00),
    "claude-sonnet-5-5": (2.00, 10.00, 0.20, 2.50),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
}
USD_TO_INR = 88.0


def llm_configured() -> bool:
    if LLM_PROVIDER in CHAT_PROVIDERS:
        return bool(CHAT_PROVIDERS[LLM_PROVIDER]["api_key"])
    return bool(os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"))


def active_model() -> str:
    if LLM_PROVIDER in CHAT_PROVIDERS:
        return CHAT_PROVIDERS[LLM_PROVIDER]["model"]
    return AGENT_MODEL


def key_name() -> str:
    if LLM_PROVIDER in CHAT_PROVIDERS:
        return CHAT_PROVIDERS[LLM_PROVIDER]["key_name"]
    return "ANTHROPIC_API_KEY"


def missing_key_message() -> str:
    return f"{key_name()} is not set (backend/.env). The agent cannot run without it."


LOW_STOCK_THRESHOLD = 15

DUE_FACTOR = 0.8
PLANNER_WEIGHTS = {"dueness": 0.45, "value": 0.30, "cross_sell": 0.15, "stock": 0.10}
MAX_ATTEMPTS = 3

SKU_WEIGHTS = {"dueness": 0.50, "value": 0.30, "brand": 0.20}
TOP_N_REPLENISH = 3
QTY_CAP_MULTIPLIER = 1.5
CROSS_SELL_TRIAL_CAP = 6
NO_OPPORTUNITY_TAG = "No clear opportunity"

LARGE_LINE_MULTIPLIER = 3.0
LARGE_ORDER_MULTIPLIER = 3.0
MAX_SANE_QTY = 500

LOW_STT_CONFIDENCE = 0.55
LOW_CONFIDENCE_ESCALATE_STREAK = 2
