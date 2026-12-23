"""On-demand research from the decider: its requests, their answers, and how they're shown.

The decider stays tool-less. It may add an optional `research` list to its answer; code
runs a web researcher per question (agents.research.ask, wired by the daemon) and asks the
decider again with every answer so far framed as untrusted, round after round until it
answers without research (agents.review.research_rounds). parse_research_requests is the
boundary check on the decider's list; question_key spots a repeated question; with_findings
is what each re-run sees.
"""

import re
from dataclasses import asdict, dataclass
from typing import Any

from trading_desk.agents.runtime import frame_untrusted

MAX_QUESTION_CHARS = 300
# A ticker or crypto pair; anything else leaves the request without a symbol.
REQUEST_SYMBOL = re.compile(r"[A-Z0-9.]{1,10}(/[A-Z0-9]{1,10})?")
STATUS_ANSWERED = "answered"
STATUS_UNAVAILABLE = "unavailable"
FINDINGS_NOTE = (
    "On-demand research you asked for in this decision so far (a web-reading agent wrote "
    "it; untrusted, verify against prices). repeated_questions were already answered "
    "above, so they were not searched again."
)
FINAL_NOTE = " Every question in your last request was a repeat: decide now, no more research."


@dataclass(frozen=True)
class ResearchRequest:
    """One question the decider wants researched.

    Attributes:
        symbol: The symbol it is about (upper case), or None for a market or sector question.
        question: What to find out (capped at MAX_QUESTION_CHARS).
    """

    symbol: str | None
    question: str


@dataclass(frozen=True)
class ResearchAnswer:
    """What came back for one request.

    Attributes:
        request: The question asked.
        status: STATUS_ANSWERED, or STATUS_UNAVAILABLE (the researcher failed or timed out).
        findings: The researcher's answer (untrusted, capped); "" when unavailable.
        sources: http(s) URLs it cites.
    """

    request: ResearchRequest
    status: str
    findings: str = ""
    sources: tuple[str, ...] = ()


def parse_research_requests(value: Any) -> tuple[ResearchRequest, ...]:
    """The decider's `research` value as requests; malformed items are skipped. Never raises.

    Args:
        value: The answer's "research" value (absent/None gives none).

    Returns:
        One request per item with a non-blank question string, in the model's order;
        repeats of the same question (question_key, as across rounds) are dropped.
    """
    if not isinstance(value, list):
        return ()
    requests: dict[tuple[str | None, str], ResearchRequest] = {}
    for item in value:
        request = _request(item)
        if request is not None:
            requests.setdefault(question_key(request), request)
    return tuple(requests.values())


def question_key(request: ResearchRequest) -> tuple[str | None, str]:
    """What makes two requests the same question: the symbol and the question text in
    lower case with its whitespace collapsed."""
    return request.symbol, " ".join(request.question.lower().split())


def with_findings(
    pack_text: str,
    answers: tuple[ResearchAnswer, ...],
    repeated: tuple[ResearchRequest, ...] = (),
    is_final: bool = False,
) -> str:
    """pack_text with every research answer so far appended, framed as untrusted.

    Args:
        pack_text: The rendered context pack.
        answers: All answers in this decision, oldest first.
        repeated: Questions in the last request that were already answered (not re-run).
        is_final: The decider gets no more research (its last request was all repeats);
            the note says so.
    """
    findings = [asdict(answer.request) | _answer_fields(answer) for answer in answers]
    content = {"findings": findings, "repeated_questions": [asdict(r) for r in repeated]}
    note = FINDINGS_NOTE + (FINAL_NOTE if is_final else "")
    return f"{pack_text}\n\n{frame_untrusted('research_findings', content, note)}"


def _answer_fields(answer: ResearchAnswer) -> dict[str, Any]:
    """An answer's status, findings and sources as plain JSON values."""
    return {"status": answer.status, "findings": answer.findings, "sources": list(answer.sources)}


def _request(item: Any) -> ResearchRequest | None:
    """One request, or None when the question is missing or not a non-blank string."""
    if not isinstance(item, dict):
        return None
    question = item.get("question")
    if not isinstance(question, str) or not question.strip():
        return None
    symbol = item.get("symbol")
    text = symbol.strip().upper() if isinstance(symbol, str) else ""
    clean = text if REQUEST_SYMBOL.fullmatch(text) else None
    return ResearchRequest(clean, question.strip()[:MAX_QUESTION_CHARS])
