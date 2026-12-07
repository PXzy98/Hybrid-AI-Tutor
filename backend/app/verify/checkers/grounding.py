"""Grounding (design §7.1 step 8): is the answer supported by the retrieved course material?

Heuristic: an answer sentence counts as supported when at least 20% of its content words appear in one
passage. If fewer than half of the sentences are supported, warn. A missing source or unsupported
numeric claim warns rather than being labelled as verified; this also catches course details the local model
adds to its examples ("Lecture 21 is on November 10th", browser test finding M1). Citation markers and list
numbers are not numeric claims (G1-98: they made the numeric check warn on most answers). A reviewed
misconception note appended by the restore step (Step 12) is catalog text, not generated text, so it is not
checked.
"""

import re

from app.core.registry import checkers
from app.core.schemas import CheckResult, RequestContext
from app.learner.misconceptions import NOTE_HEADER
from app.rag.evidence import check_numeric_claim, evidence_from_chunks

NAME = "grounding"
SENTENCE_OVERLAP = 0.2
SUPPORTED_SHARE = 0.5
MIN_WORDS = 4  # very short sentences ("Good question!") are ignored
WORD_RE = re.compile(r"[a-z]{3,}")
STOPWORDS = set(
    """the and for are but not you your with this that from have has had was were will would can
could should may might their there they them then than what when where which who why how all any some
more most less much many also into onto over under about after before because while does did done its
our out own same such too very just only both each few other these those here been being""".split()
)
# not claims: citation markers ("[1]", "[2, 3]") and list or step numbers ("1.", "2)", "**3.**", "Step 4:")
CITATION = re.compile(r"\[\d+(?:\s*[,–-]\s*\d+)*\]")
LIST_NUMBER = re.compile(r"^\s*(?:[#>*-]+\s*)*(?:\*\*)?(?:step\s+)?\d+[.):](?:\*\*)?(?=\s|$)", re.I | re.M)


def claim_text(answer: str) -> str:
    """The answer without the numbers that only number a list or cite the material."""
    return LIST_NUMBER.sub("", CITATION.sub("", answer))


def content_words(text: str) -> set[str]:
    return {w for w in WORD_RE.findall(text.lower()) if w not in STOPWORDS}


def supported_share(answer: str, passages: list[str]) -> tuple[float, int]:
    """(share of sentences supported by some passage, number of sentences considered)."""
    sources = [content_words(p) for p in passages]
    considered = supported = 0
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", answer):
        words = content_words(sentence)
        if len(words) < MIN_WORDS:
            continue
        considered += 1
        if any(len(words & src) / len(words) >= SENTENCE_OVERLAP for src in sources):
            supported += 1
    return (supported / considered if considered else 1.0), considered


@checkers.register(NAME)
class GroundingChecker:
    name = NAME

    def __init__(self, services) -> None:
        self.services = services

    def check(self, ctx: RequestContext) -> CheckResult:
        if not ctx.passages:
            return CheckResult(name=NAME, status="warn", detail="no material")
        generated = (ctx.answer or "").split(NOTE_HEADER)[0]
        share, n = supported_share(generated, [c.text for c in ctx.passages])
        detail = f"{share:.0%} of {n} sentences supported"
        records = evidence_from_chunks(ctx.passages)
        missing_numbers = sum(
            check_numeric_claim(sentence, records).status == "numeric_evidence_missing"
            for sentence in re.split(r"(?<=[.!?])\s+|\n+", claim_text(generated))
            if sentence.strip()
        )
        if missing_numbers:
            detail += f"; {missing_numbers} sentence(s) have numeric claims absent from any single passage"
        status = "pass" if share >= SUPPORTED_SHARE and not missing_numbers else "warn"
        return CheckResult(name=NAME, status=status, detail=detail)
