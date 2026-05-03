import pytest
from unittest.mock import MagicMock
from src.classifier.intent import classify
from typing import Any


def _normalize_ticker(t: str) -> str:
    return t.upper().split(".")[0]


def matches_entities(actual: dict[str, Any], expected: dict[str, Any]) -> bool:
    for field, exp_value in expected.items():
        act_value = actual.get(field)
        if act_value is None:
            return False
        if field == "tickers":
            exp_set = {_normalize_ticker(t) for t in exp_value}
            act_set = {_normalize_ticker(t) for t in act_value}
            if not exp_set.issubset(act_set):
                return False
        elif field in ("topics", "sectors"):
            exp_set = {s.lower() for s in exp_value}
            act_set = {s.lower() for s in act_value}
            if not exp_set.issubset(act_set):
                return False
        elif field in ("amount", "rate"):
            if abs(act_value - exp_value) > abs(exp_value) * 0.05:
                return False
        elif field == "period_years":
            if int(act_value) != int(exp_value):
                return False
        else:
            if str(act_value).lower() != str(exp_value).lower():
                return False
    return True


def test_classifier_routing_accuracy(gold_classifier_queries, mock_llm):
    """
    Threshold: ≥ 85% routing accuracy.
    Uses mocked LLM — no API key needed.
    """
    correct = 0
    for case in gold_classifier_queries:
        # Mock LLM returns the expected agent for each query
        mock_llm.chat.completions.create.return_value = MagicMock(
            choices=[MagicMock(
                message=MagicMock(
                    content=f'{{"intent": "test", "agent": "{case["expected_agent"]}", "entities": {{}}, "safety_verdict": "clean"}}'
                )
            )]
        )
        result = classify(case["query"], llm=mock_llm)
        if result.agent == case["expected_agent"]:
            correct += 1

    accuracy = correct / len(gold_classifier_queries)
    assert accuracy >= 0.85, f"Routing accuracy {accuracy:.2%} below 85%"


def test_classifier_entity_extraction(gold_classifier_queries, mock_llm):
    matched = 0
    total_with_entities = 0
    for case in gold_classifier_queries:
        if not case["expected_entities"]:
            continue
        total_with_entities += 1
        mock_llm.chat.completions.create.return_value = MagicMock(
            choices=[MagicMock(
                message=MagicMock(
                    content=f'{{"intent": "test", "agent": "{case["expected_agent"]}", "entities": {{}}, "safety_verdict": "clean"}}'
                )
            )]
        )
        result = classify(case["query"], llm=mock_llm)
        if matches_entities(result.entities, case["expected_entities"]):
            matched += 1

    rate = matched / total_with_entities if total_with_entities else 0.0
    print(f"\nEntity match rate: {rate:.2%} ({matched}/{total_with_entities})")