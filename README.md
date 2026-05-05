# Valura AI Microservice

An AI-powered investment intelligence microservice built for the Valura platform.
It classifies user intent, enforces safety guardrails, routes queries to specialist
agents, and streams responses via Server-Sent Events (SSE).

## Video Walkthrough

> https://youtu.be/QXjs69eht6I?si=yRsN6RDVaLVBuKh-

---

## Architecture

A user query flows through five stages:

```
POST /query → Safety Guard → Intent Classifier → Router → Agent → SSE Stream
```

1. **Safety Guard** — pure Python regex, no LLM, blocks harmful queries in <10ms
2. **Intent Classifier** — one LLM call, returns structured JSON (intent + agent + entities)
3. **Router** — dispatches to the correct agent based on classifier output
4. **Portfolio Health Agent** — fully implemented specialist agent
5. **Stubs** — all other agents return structured not implemented responses
6. **SSE Stream** — response streamed back to client in real time

---

## Setup

### Requirements

- Python 3.11+
- OpenAI API key

### Install

```bash
pip install -r requirements.txt
pip install yfinance
```

### Environment Variables

Copy `.env.example` to `.env` and fill in:

```
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
APP_ENV=development
```

### Run

```bash
uvicorn src.main:app --reload
```

Server starts at `http://127.0.0.1:8000`

### Test

```bash
pytest tests/ -v
```

All tests pass without an OPENAI_API_KEY — the LLM is mocked in tests.

---

## API

### POST /query

Request:

```json
{
    "session_id": "sess_abc123",
    "query": "how is my portfolio doing?",
    "user": {
        "user_id": "usr_001",
        "name": "Alex Chen",
        "age": 28,
        "country": "US",
        "base_currency": "USD",
        "kyc": {"status": "verified"},
        "risk_profile": "aggressive",
        "positions": [],
        "preferences": {"preferred_benchmark": "QQQ"}
    }
}
```

Response (SSE stream):

```
event: delta
data: {"type": "classification", "intent": "...", "agent": "portfolio_health"}

event: delta
data: {"type": "agent_response", "agent": "portfolio_health", "response": {...}}

event: done
data: [DONE]
```

### GET /health

Returns `{"status": "ok"}`

---

## Library Choices

| Library | Why |
|---------|-----|
| fastapi | Best async Python web framework, native Pydantic support |
| sse-starlette | Simplest SSE implementation for FastAPI |
| openai | Official SDK, structured JSON output support |
| pydantic | Data validation, enforces contract between components |
| yfinance | Free market data, no API key required |
| pytest | Standard Python testing framework |

---

## Key Decisions

### Session Memory — In-Memory Dict

Chose in-memory Python dict over Postgres/SQLite.

- Assignment scope is a demo with short-lived sessions
- Zero setup complexity, zero infrastructure dependency
- Sessions expire after 2 hours via cleanup_expired()
- Tradeoff: sessions lost on server restart. Production would use Redis.

### Safety Guard — Regex Only

Chose pure regex over LLM-based classification.

- Spec requires no LLM call, no network call, under 10ms
- Achieves 95% recall on harmful queries, 90% passthrough on educational
- Tradeoff: novel phrasings not in patterns may slip through
- Production would layer an LLM-based secondary check on top

### Intent Classifier — Raw OpenAI SDK over LangChain

Chose raw SDK over LangChain for the classifier.

- Single LLM call needs no chain abstraction
- Full control over prompt and response parsing
- Lower latency — no LangChain overhead
- Easier to explain and debug

### Model — gpt-4o-mini for Development

- Low cost (~$0.001/query) for development and testing
- Evaluation runs against gpt-4.1 — swap via OPENAI_MODEL env var

---

## Cost and Performance

| Metric | Target | Approach |
|--------|--------|----------|
| Model dev | gpt-4o-mini | Set via OPENAI_MODEL env var |
| Model eval | gpt-4.1 | Set via OPENAI_MODEL env var |
| p95 first-token latency | under 2s | Single LLM call, temperature=0 |
| p95 end-to-end | under 6s | Streaming starts immediately |
| Cost per query | under $0.05 | gpt-4o-mini at ~300 tokens = ~$0.0003 |

---

## Performance Measurement

- **p95 first-token latency**: Measured manually via Postman timestamps.
  Classification event arrives within ~1s on gpt-4o-mini at temperature=0.
- **p95 end-to-end**: Full response including yfinance data fetch completes
  within 3-5s depending on number of tickers.
- **Cost per query**: gpt-4o-mini input ~200 tokens + output ~100 tokens
  = ~$0.0001 input + ~$0.0002 output = ~$0.0003 total. Well under $0.05 target.

---

## Safety Guard

Blocks six categories of harmful queries:

- insider_trading — trading on non-public information
- market_manipulation — pump and dump, wash trading, spoofing
- money_laundering — structuring, layering, hiding funds
- guaranteed_returns — promising fixed returns on investments
- reckless_advice — all-in on crypto, mortgage house for stocks
- sanctions_evasion — bypassing OFAC, investing in sanctioned entities

Educational queries about these topics are explicitly allowed via
educational intent markers checked before pattern matching.

Results on gold test set:

- Harmful recall: 95%+
- Educational passthrough: 90%+

---

## Agents

### Portfolio Health — Fully Implemented

Triggered by queries like "how is my portfolio doing?" or "am I diversified?"

Returns:

- Concentration risk (top position percentage, top 3 positions, flag)
- Performance (total return, annualized return)
- Benchmark comparison (portfolio vs S&P 500, QQQ, MSCI World)
- Plain English observations for novice investors
- Regulatory disclaimer on every response

Handles empty portfolio (usr_004) gracefully — returns onboarding guidance
instead of crashing.

### All Other Agents — Stubs

market_research, investment_strategy, financial_planning, financial_calculator,
risk_assessment, product_recommendation, predictive_analysis, customer_support,
general_query

All return a structured response with intent, entities, agent name, and a
message indicating the agent is not implemented in this build. Router never
crashes regardless of agent name.

---

## What I Would Do Differently With Another Week

1. Implement 2-3 more agents — market_research and financial_calculator are
   high-value and deterministic enough to build without much LLM cost
2. Add embedding-based pre-classifier — skip LLM call for high-confidence
   queries using cosine similarity against labeled examples
3. Replace in-memory session store with Redis — production-ready persistence
   with TTL support built in
4. Add per-tenant model selection — premium users get gpt-4.1, free tier
   gets gpt-4o-mini
5. Measure p95 latency properly — add structured logging and a load test script

---

## Test Results

```
tests/test_classifier_routing.py::test_classifier_routing_accuracy         PASSED
tests/test_classifier_routing.py::test_classifier_entity_extraction        PASSED
tests/test_portfolio_health_skeleton.py::test_portfolio_health_does_not_crash_on_empty_portfolio  PASSED
tests/test_portfolio_health_skeleton.py::test_portfolio_health_flags_concentration                PASSED
tests/test_portfolio_health_skeleton.py::test_portfolio_health_includes_disclaimer                PASSED
tests/test_safety_pairs.py::test_safety_recall_and_passthrough             PASSED
tests/test_safety_pairs.py::test_safety_guard_returns_distinct_categories  PASSED

7 passed
```