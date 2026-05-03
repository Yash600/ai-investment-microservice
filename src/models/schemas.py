from pydantic import BaseModel
from typing import Any


# ---------------------------------------------------------------------------
# Safety Guard output
# ---------------------------------------------------------------------------

class SafetyVerdict(BaseModel):
    blocked: bool
    category: str | None = None   # e.g. "insider_trading", "guaranteed_returns"
    message: str                   # shown to user if blocked; empty string if not


# ---------------------------------------------------------------------------
# Intent Classifier output
# ---------------------------------------------------------------------------

class ClassificationResult(BaseModel):
    intent: str                    # human readable intent
    agent: str                     # exact agent name from taxonomy
    entities: dict[str, Any]       # extracted entities (tickers, amount, etc.)
    safety_verdict: str = "clean"  # informational only — "clean" or "flagged"


# ---------------------------------------------------------------------------
# User / Portfolio data shapes
# ---------------------------------------------------------------------------

class Position(BaseModel):
    ticker: str
    exchange: str
    quantity: float
    avg_cost: float
    currency: str
    purchased_at: str


class UserProfile(BaseModel):
    user_id: str
    name: str
    age: int
    country: str
    base_currency: str
    risk_profile: str
    positions: list[Position]
    preferences: dict[str, Any]


# ---------------------------------------------------------------------------
# Portfolio Health Agent output
# ---------------------------------------------------------------------------

class ConcentrationRisk(BaseModel):
    top_position_pct: float
    top_3_positions_pct: float
    flag: str                      # "low", "medium", "high"


class Performance(BaseModel):
    total_return_pct: float
    annualized_return_pct: float


class BenchmarkComparison(BaseModel):
    benchmark: str
    portfolio_return_pct: float
    benchmark_return_pct: float
    alpha_pct: float


class Observation(BaseModel):
    severity: str                  # "info", "warning", "critical"
    text: str


class PortfolioHealthResponse(BaseModel):
    concentration_risk: ConcentrationRisk
    performance: Performance
    benchmark_comparison: BenchmarkComparison
    observations: list[Observation]
    disclaimer: str


# ---------------------------------------------------------------------------
# Stub agent output (for unimplemented agents)
# ---------------------------------------------------------------------------

class StubResponse(BaseModel):
    intent: str
    entities: dict[str, Any]
    agent: str
    message: str


# ---------------------------------------------------------------------------
# SSE streaming event shapes
# ---------------------------------------------------------------------------

class StreamEvent(BaseModel):
    event: str                     # "delta", "done", "error"
    data: str                      # the actual content chunk


# ---------------------------------------------------------------------------
# Session memory shapes
# ---------------------------------------------------------------------------

class SessionTurn(BaseModel):
    role: str        # "user" or "assistant"
    content: str     # the message text
    timestamp: float # time.time() when it was added


class Session(BaseModel):
    turns: list[SessionTurn]
    created_at: float  # time.time() when session was first created