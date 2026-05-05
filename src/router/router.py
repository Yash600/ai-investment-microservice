from src.models.schemas import ClassificationResult, StubResponse
from src.agents import portfolio_health, stubs

# ---------------------------------------------------------------------------
# All known agents from the taxonomy
# ---------------------------------------------------------------------------
IMPLEMENTED_AGENTS = {"portfolio_health"}

STUB_AGENTS = {
    "market_research",
    "investment_strategy",
    "financial_planning",
    "financial_calculator",
    "risk_assessment",
    "product_recommendation",
    "predictive_analysis",
    "customer_support",
    "general_query",
}


def route(
    classification: ClassificationResult,
    user: dict,
    query: str,
) -> dict:
    """
    Route the classification result to the correct agent.
    Returns a dict response — either full agent output or stub.
    Must never crash regardless of agent name.
    """
    agent_name = classification.agent

    # --- Fully implemented agents ---
    if agent_name == "portfolio_health":
        return portfolio_health.run(user)

    # --- Stub agents ---
    if agent_name in STUB_AGENTS:
        return stubs.run(classification)

    # --- Unknown agent (safety net) ---
    return StubResponse(
        intent=classification.intent,
        entities=classification.entities,
        agent=agent_name,
        message=f"Agent '{agent_name}' is not recognised in this build.",
    ).model_dump()

