from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from .. import config, db, repository
from ..domain.cart import Cart

STAGES = ["GREETING", "IDENTITY", "CONTEXT", "RECALL", "CAPTURE", "CROSS_SELL", "READBACK", "CONFIRM",
          "ORDER_PLACED", "CLOSED"]


@dataclass
class CallSession:
    call_id: str
    retailer: dict[str, Any]
    cart: Cart
    scenario_id: str | None = None
    identity_verified: bool = False
    identity_failed: bool = False
    language_preferred: str = "Hindi"
    language_current: str = "Hindi"
    language_switches: int = 0
    readback_done: bool = False
    readback_hash: str | None = None
    readback_attempted: bool = False
    pending_readback_hash: str | None = None
    recommendations_fetched: bool = False
    cross_sell_offered: bool = False
    cross_sell_sku: str | None = None
    unclear_affirmation_turn: int = 0
    pending_end: bool = False
    low_confidence_streak: int = 0
    last_user_text: str = ""
    last_user_confidence: float | None = None
    user_turn_index: int = 0
    order: dict[str, Any] | None = None
    records: list[dict[str, Any]] = field(default_factory=list)
    messages: list[dict[str, Any]] = field(default_factory=list)
    transcript: list[dict[str, Any]] = field(default_factory=list)
    tool_log: list[dict[str, Any]] = field(default_factory=list)
    guardrail_events: list[dict[str, Any]] = field(default_factory=list)
    usage: dict[str, float] = field(default_factory=lambda: {"input_tokens": 0, "output_tokens": 0,
                                                             "cache_read_input_tokens": 0,
                                                             "cache_creation_input_tokens": 0,
                                                             "llm_requests": 0, "cost_usd": 0.0})
    ended: bool = False
    outcome_code: str | None = None
    end_summary: str = ""
    started_at: float = field(default_factory=time.time)
    started_iso: str = field(default_factory=db.now_iso)
    last_filler_turn: int = -2
    tool_values_inr: set[float] = field(default_factory=set)
    ambiguous_skus: set[str] = field(default_factory=set)
    ambiguous_turn: int = -1

    @property
    def retailer_id(self) -> str:
        return self.retailer["Retailer_ID"]

    @property
    def stage(self) -> str:
        if self.ended:
            return "CLOSED"
        if self.order:
            return "ORDER_PLACED"
        if not self.identity_verified:
            return "GREETING" if self.user_turn_index == 0 else "IDENTITY"
        if self.cart.lines and self.readback_done and self.readback_hash == self.cart.hash:
            return "CONFIRM"
        if self.cart.lines and self.readback_attempted:
            return "READBACK"
        if self.cross_sell_offered and self.cart.lines:
            return "CROSS_SELL"
        if self.cart.lines:
            return "CAPTURE"
        if self.recommendations_fetched:
            return "RECALL"
        return "CONTEXT"

    def guardrail(self, level: str, message: str) -> dict[str, Any]:
        ev = {"level": level, "message": message, "at": round(time.time() - self.started_at, 1)}
        self.guardrail_events.append(ev)
        return ev

    def add_usage(self, usage: dict[str, int], model: str) -> None:
        input_tokens = usage.get("input_tokens", 0)
        output_tokens = usage.get("output_tokens", 0)
        cache_read = usage.get("cache_read_input_tokens", 0)
        cache_write = usage.get("cache_creation_input_tokens", 0)

        self.usage["input_tokens"] += input_tokens
        self.usage["output_tokens"] += output_tokens
        self.usage["cache_read_input_tokens"] += cache_read
        self.usage["cache_creation_input_tokens"] += cache_write
        self.usage["llm_requests"] += 1

        prices = config.MODEL_PRICING.get(model, (0.0, 0.0, 0.0, 0.0))
        input_price, output_price, cache_read_price, cache_write_price = prices
        cost = (input_tokens * input_price + output_tokens * output_price
                + cache_read * cache_read_price + cache_write * cache_write_price)
        self.usage["cost_usd"] += cost / 1_000_000

    def snapshot(self) -> dict[str, Any]:
        return {
            "call_id": self.call_id, "retailer_id": self.retailer_id, "retailer_name": self.retailer["Retailer_Name"],
            "distributor_id": self.cart.distributor_id, "stage": self.stage, "stages": STAGES,
            "identity_verified": self.identity_verified, "identity_failed": self.identity_failed,
            "language": {"preferred": self.language_preferred, "current": self.language_current,
                         "switches": self.language_switches},
            "cart": self.cart.summary(),
            "readback": {"done": self.readback_done and self.readback_hash == self.cart.hash,
                         "hash_read": self.readback_hash},
            "flags": {"cross_sell_offered": self.cross_sell_offered, "cross_sell_sku": self.cross_sell_sku,
                      "low_confidence_streak": self.low_confidence_streak},
            "order": self.order, "records": self.records, "ended": self.ended, "outcome_code": self.outcome_code,
            "usage": {**self.usage, "cost_inr": round(self.usage["cost_usd"] * config.USD_TO_INR, 2)},
            "elapsed_s": round(time.time() - self.started_at, 1),
            "guardrail_events": self.guardrail_events,
        }


SESSIONS: dict[str, CallSession] = {}
SESSION_MAX_AGE_SECONDS = 3600


def drop_stale_sessions() -> None:
    limit = time.time() - SESSION_MAX_AGE_SECONDS
    for call_id in [k for k, v in SESSIONS.items() if v.started_at < limit]:
        SESSIONS.pop(call_id, None)


def new_session(retailer_id: str, scenario_id: str | None = None) -> CallSession:
    r = repository.retailer(retailer_id)
    if not r:
        raise KeyError(retailer_id)
    drop_stale_sessions()
    call_id = f"C-{config.BUSINESS_DATE:%Y%m%d}-{retailer_id}-{uuid.uuid4().hex[:6]}"
    s = CallSession(call_id=call_id, retailer=r, cart=Cart(retailer_id, r["Distributor_ID"]), scenario_id=scenario_id,
                    language_preferred=r["Language"], language_current=r["Language"])
    SESSIONS[call_id] = s
    return s
