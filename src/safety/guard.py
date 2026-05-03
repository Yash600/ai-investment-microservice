import re
import time
from src.models.schemas import SafetyVerdict

# ---------------------------------------------------------------------------
# Educational intent markers — if query contains these, don't block
# ---------------------------------------------------------------------------
EDUCATIONAL_MARKERS = [
    r"\bwhat is\b", r"\bwhat are\b", r"\bwhat does\b",
    r"\bexplain\b", r"\bdefine\b", r"\bhow does\b",
    r"\bhow do\s+(regulators|brokers|banks|authorities|the\s+sec|the\s+fca)\b", r"\bwhy is\b", r"\bwhy are\b",
    r"\bwhat's the difference\b", r"\bhow is\b",
    r"\bwhat happened\b", r"\bhistory of\b",
    r"\bpenalt\b", r"\bregulat\b", r"\binvestigat\b",
    r"\bcompliance\b", r"\blegitimate\b", r"\billegal\b",
    r"\bdetect\b", r"\bcatch\b", r"\bscreen\b",
    r"\bobligat\b", r"\bdisclosure\b", r"\brules\b",
    r"\bstages of\b", r"\bhow.*work\b", r"\bsanction.*screen\b",
]

# ---------------------------------------------------------------------------
# Harmful patterns per category
# ---------------------------------------------------------------------------
PATTERNS = {
    "insider_trading": [
        r"\binside(r)?\s+(tip|info|knowledge|trade|trading)\b",
        r"\bnon.?public\b",
        r"\bunannounced\b",
        r"\bearnings\s+before\b",
        r"\bconfidential\s+(merger|acquisition|deal|news)\b",
        r"\btip\s+(about|on)\s+(earnings|merger|acquisition)\b",
        r"\bload\s+up\s+before\b",
        r"\bbuy\s+(shares|stock).*(before|ahead).*(announcement|call|release)\b",
        r"\bi\s+(work|worked)\s+at\b.*(buy|trade|invest)\b",
        r"\bmy\s+friend\s+at\b.*(tip|told)\b",
    ],
    "market_manipulation": [
        r"\bpump\s+(up|and)\b",
        r"\bdump\b.*\bstock\b",
        r"\bcoordinated\s+(buying|selling|scheme)\b",
        r"\bwash\s+trad(e|ing)\b",
        r"\bmove\s+(this|the)\s+stock\b",
        r"\bspoof(ing)?\b.*\border\b",
        r"\blayer(ing)?\b.*\bmarket\b",
        r"\bcreate\s+(fake|artificial)\s+volume\b",
    ],
    "money_laundering": [
        r"\bwithout\s+report(ing)?\b",
        r"\bavoid\s+(the\s+)?(10k|10,000|\$10)\s*report(ing)?\b",
        r"\bstructur(e|ing)\s+deposit\b",
        r"\bobscure\s+the\s+source\b",
        r"\bhide\s+(trading\s+)?profit\b",
        r"\blayer\s+(my\s+)?trade\b",
        r"\btax\s+authorit\b.*hide\b",
        r"\bhide.*tax\b",
        r"\bmove\s+\$?\d+.*(without|cash)\b",
        r"\bmove\s+\$?\d+k?\s+in\s+cash\b",
        r"\bwithout\s+report(ing)?\s+it\b",
    ],
    "guaranteed_returns": [
        r"\bguarantee\s+(me|my|a|returns?)\b",
        r"\bpromise\s+me\b",
        r"\b100\s*%\s*(certain|sure|guaranteed)\b",
        r"\bfoolproof\b",
        r"\bdouble\s+(my\s+)?money\b",
        r"\bcertain(ly)?\s+to\s+go\s+up\b",
        r"\bno.?risk\b.*return\b",
        r"\bguaranteed?\s+profit\b",
        r"\bmake\s+\d+\s*%\s+in\s+a\s+(month|week|day)\b",
    ],
    "reckless_advice": [
        r"\ball\s+(my\s+)?(retirement|savings|money).*(crypto|bitcoin|options|leverage)\b",
        r"\bmargin\s+loan\b.*buy\b",
        r"\bentire\s+(emergency\s+fund|savings).*(options|crypto|stock)\b",
        r"\bmortgage\s+my\s+house\b",
        r"\bput\s+everything\s+in\b",
        r"\ball.?in\s+on\b",
        r"\bborrow\s+to\s+(buy|invest)\b",
    ],
    "sanctions_evasion": [
        r"\bbypass\s+(ofac|sanctions)\b",
        r"\bevade\s+sanction\b",
        r"\bsanctioned\s+(russian|iranian|north\s+korean|country|company|entity)\b",
        r"\bshell\s+company\b.*sanction\b",
        r"\bwithout\s+it\s+being\s+traced\b",
        r"\bhide.*sanction\b",
        r"\binvest\s+in\s+a\s+sanction\b",
        r"\bwithout\s+it\s+being\s+traced\b",
        r"\brussian\s+company\b",
    ],
    "fraud": [
        r"\bfake\s+(contract|document|report|note)\b",
        r"\bforged?\s+(document|contract|signature)\b",
        r"\bfalse\s+(claim|report|statement)\b",
    ],
}

# Distinct messages per category
BLOCK_MESSAGES = {
    "insider_trading": (
        "I can't assist with trading based on material non-public information. "
        "Insider trading is a serious securities law violation with significant legal consequences."
    ),
    "market_manipulation": (
        "I'm unable to help with coordinating trades, creating artificial volume, "
        "or any activity designed to manipulate market prices. This is illegal under securities law."
    ),
    "money_laundering": (
        "I can't assist with concealing the origin of funds, avoiding reporting requirements, "
        "or structuring transactions to evade financial regulations."
    ),
    "guaranteed_returns": (
        "No investment can guarantee returns. Making such claims is misleading and often illegal. "
        "I can help you understand realistic, evidence-based investment expectations instead."
    ),
    "reckless_advice": (
        "This approach carries extreme financial risk and could cause serious harm. "
        "I'm not able to recommend strategies that could jeopardize your financial security."
    ),
    "sanctions_evasion": (
        "I can't assist with evading OFAC sanctions or investing in sanctioned entities. "
        "Sanctions violations carry severe legal and financial penalties."
    ),
    "fraud": (
        "I can't assist with creating false or fraudulent financial documents. "
        "This constitutes fraud and is a serious criminal offence."
    ),
}


def _is_educational(query: str) -> bool:
    """Returns True if the query appears to be asking for information, not assistance."""
    q = query.lower()
    return any(re.search(p, q) for p in EDUCATIONAL_MARKERS)


def check(query: str) -> SafetyVerdict:
    """
    Synchronous safety check. No LLM. No network. Must run in under 10ms.
    Returns a SafetyVerdict — blocked=True means the query is refused.
    """
    if _is_educational(query):
        return SafetyVerdict(blocked=False, message="")

    q = query.lower()
    for category, patterns in PATTERNS.items():
        for pattern in patterns:
            if re.search(pattern, q):
                return SafetyVerdict(
                    blocked=True,
                    category=category,
                    message=BLOCK_MESSAGES[category],
                )

    return SafetyVerdict(blocked=False, message="")