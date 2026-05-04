import json
import os
from openai import OpenAI
from src.models.schemas import ClassificationResult, SessionTurn
from src.memory.session import get_history

# ---------------------------------------------------------------------------
# Agent taxonomy — must match fixtures/test_queries/intent_classification.json
# ---------------------------------------------------------------------------
AGENT_TAXONOMY = """
- portfolio_health: structured assessment of portfolio (concentration, performance, benchmarking)
- market_research: factual/recent info about an instrument, sector, or market event
- investment_strategy: advice/strategy questions: should I buy/sell/rebalance
- financial_planning: long-term planning: retirement, goals, savings rate
- financial_calculator: deterministic numerical computation: DCA, mortgage, tax, future value
- risk_assessment: risk metrics, exposure analysis, what-if scenarios
- product_recommendation: recommend specific products/funds matching user profile
- predictive_analysis: forward-looking analysis: forecasts, trend extrapolation
- customer_support: platform issues, account questions, how-to-use-app
- general_query: educational, conversational, definitions, greetings
"""

# ---------------------------------------------------------------------------
# System prompt for the classifier
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = f"""
You are an intent classifier for a wealth management platform.

Your job is to analyze the user's query and return a JSON object with exactly these fields:
- intent: a short human-readable description of what the user wants
- agent: the agent name from the taxonomy below (exact string match required)
- entities: extracted entities as a JSON object (tickers, amount, currency, rate, period_years, frequency, horizon, time_period, topics, sectors, index, action, goal)
- safety_verdict: "clean" or "flagged" (informational only)

Agent taxonomy:
{AGENT_TAXONOMY}

Entity extraction rules:
- tickers: array of uppercase strings e.g. ["AAPL", "NVDA"]
- amount: number only e.g. 2500
- currency: ISO 4217 e.g. "USD"
- rate: decimal e.g. 0.08 for 8%
- period_years: integer e.g. 20
- frequency: one of daily, weekly, monthly, yearly
- horizon: one of 6_months, 1_year, 5_years
- time_period: one of today, this_week, this_month, this_year
- topics: array of strings
- sectors: array of strings
- index: one of "S&P 500", "FTSE 100", "NIKKEI 225", "MSCI World"
- action: one of buy, sell, hold, hedge, rebalance
- goal: one of retirement, education, house, FIRE, emergency_fund

Rules:
- Return ONLY valid JSON. No explanation, no markdown, no code blocks.
- If a field has no value, omit it from entities entirely.
- For follow-up queries, use the conversation history to resolve pronouns and missing entities.
- If the query is gibberish or unclear, route to general_query.
- For multi-intent queries, pick the PRIMARY intent.
"""


def _build_messages(
    query: str,
    history: list[SessionTurn],
) -> list[dict]:
    """
    Build the messages array for the LLM call.
    Includes conversation history for follow-up resolution.
    """
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    # Add prior turns for context
    for turn in history[-6:]:  # last 6 turns max to stay within token limits
        messages.append({
            "role": turn.role,
            "content": turn.content,
        })

    # Add current query
    messages.append({"role": "user", "content": query})
    return messages


def classify(
    query: str,
    session_id: str = "",
    llm: OpenAI | None = None,
) -> ClassificationResult:
    """
    Classify the user's query into an intent, agent, and entities.
    Makes exactly one LLM call.
    Falls back to general_query if the LLM fails.
    """
    # Get conversation history for context
    history = get_history(session_id) if session_id else []

    # Build messages
    messages = _build_messages(query, history)

    # Use provided LLM client or create one (tests pass mock_llm here)
    client = llm or OpenAI()

    try:
        response = client.chat.completions.create(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            messages=messages,
            temperature=0,          # deterministic output
            max_tokens=300,
            response_format={"type": "json_object"},  # force JSON output
        )

        raw = response.choices[0].message.content
        data = json.loads(raw)

        return ClassificationResult(
            intent=data.get("intent", "unknown"),
            agent=data.get("agent", "general_query"),
            entities=data.get("entities", {}),
            safety_verdict=data.get("safety_verdict", "clean"),
        )

    except Exception:
        # LLM failure must not crash the request — fall back to general_query
        return ClassificationResult(
            intent="unknown",
            agent="general_query",
            entities={},
            safety_verdict="clean",
        )