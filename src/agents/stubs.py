from src.models.schemas import ClassificationResult, StubResponse


def run(classification: ClassificationResult) -> dict:
    """
    Returns a structured 'not implemented' response.
    Never crashes. Always returns something useful.
    """
    return StubResponse(
        intent=classification.intent,
        entities=classification.entities,
        agent=classification.agent,
        message=(
            f"The '{classification.agent}' agent is not implemented in this build. "
            f"Intent '{classification.intent}' was correctly classified and would be "
            f"handled by this agent in the full system."
        ),
    ).model_dump()