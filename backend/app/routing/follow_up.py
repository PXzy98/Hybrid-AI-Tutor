"""Y19 and Y23: which questions of a conversation are follow-ups (docs/design/follow-up-routing.md).

A follow-up needs the earlier turns to be understood:

- it refers back ("explain it again more simply", "why is that?", "give me a question on this") and names no
  content of its own: no content word that the earlier questions did not already use;
- or it points back with a pronoun ("it", "its", "them", "that" standing alone) and adds at most two new words
  of its own ("with a small example", "in Python", "why is that faster?", "what is its time complexity?"):
  acceptance M-6, 2026-12-07. Words that only relate or compare ("relate", "compare", "difference") are not
  content, so "how does this relate to superposition?" is a follow-up. A determiner ("what is that formula for
  Norton current sources?") is not a pointer, so a question that names new content stays self-contained;
- or it is a few words with no content at all ("Why?", "And then?");
- or it is about the conversation itself ("summarize what we discussed", "based on what I asked here").

Every other question is self-contained: it is routed, retrieved and evidence-checked on its own words (Y23).
A rule, like Y17, so it is the same for every course type and can be tested on a fixed list.
"""
import re
from collections.abc import Sequence

# pointers back to the conversation (wider than session_health.REFERS_BACK_RE, which is about health terms)
REFERS_BACK_RE = re.compile(
    r"\b(?:it|its|this|that|these|those|they|them|again|above|previous|earlier|"
    r"more\s+simply|simpler|in\s+other\s+words|what\s+you\s+(?:just\s+)?(?:said|wrote|meant|explained)|"
    r"(?:the|your)\s+(?:last|previous|earlier)\s+(?:answer|reply|explanation|example|one)|"
    r"the\s+(?:same|first|second|last)\s+(?:one|example|part|step))\b", re.I)
# the conversation itself: its earlier answers are needed, which never go to the cloud
ABOUT_CONVERSATION_RE = re.compile(
    r"\bwe(?:'ve|\s+have)?\s+(?:discussed|talked\s+about|covered|gone\s+over|went\s+over|done)\b"
    r"|\b(?:this|our|the)\s+(?:conversation|chat|discussion|session\s+so\s+far)\b"
    r"|\b(?:what|everything)\s+I(?:'ve|\s+have)?\s+asked\b"
    r"|\b(?:questions?|things)\s+I(?:'ve|\s+have)?\s+asked\b"
    r"|\bI(?:'ve|\s+have)?\s+asked\s+(?:here|so\s+far|earlier|before|today|you)\b"
    r"|\bmy\s+(?:earlier|previous|last|first)\s+questions?\b"
    r"|\bso\s+far\s+in\s+(?:this|our)\b", re.I)
_WORD_RE = re.compile(r"[^\W\d_]+", re.U)  # short words too: "What is AI?", "What is C?" name content
PRONOUNS = frozenset({"it", "its", "them", "they"})
DEMONSTRATIVES = frozenset({"this", "that", "these", "those"})
MAX_NEW_WORDS = 2  # new words a pronoun follow-up may add ("a small example", "time complexity")
MAX_FOLLOW_UP_WORDS = 14
# words that carry no course content of their own: asking, explaining, pointing back
_GENERIC = frozenset("""
about above again also another answer answers anything because before being better briefly cannot could
detail details different does doing done each earlier easier example examples explain explained explaining
explanation first from give have help just know last later like little make mean meant more much need only
other part please point previous question questions quick really reason reply rewrite said same say second
show shorter should simple simpler simply some step steps still summarize summarise summary tell than
thank thanks that their them then there these they thing things think this those through understand using
very want what when where which while whole why will with words would write wrote your yours sure okay
and the how who you can did was are its not for any get see use ask way yes too all own our out may one let
put try now check checking understood test quiz practice exercise exercises problem problems solve next study
learn level harder don doesn didn isn aren wasn won couldn wouldn shouldn
elaborate elaboration clarify clarification expand rephrase restate unpack break down go further
a an i is it of to in on at by or as be do so me my we us up if no ok oh am t s d m ll re ve
""".split())
# words about how to present or relate an answer: no content of their own in a question that points back
# ("explain that with a small example", "how does this relate to superposition?"), but content in a question
# of its own ("What is a list?", "What is code?")
_PRESENTATION = frozenset("""
always never true false correct wrong
small short long longer concrete real world everyday life analogy analogies metaphor intuition intuitive
diagram draw picture visual table bullet list code pseudocode plain english terms beginner
relate relates related relation relationship connect connected connection compare compared comparison differ
differs difference differences similar same versus
""".split())
# "why is that faster?": a demonstrative after these, with one word after it, is the subject of a predicate
_COPULAS = frozenset("is was are were isn wasn aren weren does do did doesn didn".split())
_WH = frozenset("what which who whose".split())
_BE = frozenset("is was isn wasn s".split())  # "is it", "it is", "it's"


def about_conversation(question: str) -> bool:
    """"Summarize what we discussed", "based on what I asked here, what next?"."""
    return bool(ABOUT_CONVERSATION_RE.search(question))


def _content(text: str) -> set[str]:
    return {w for w in (m.group().lower() for m in _WORD_RE.finditer(text)) if w not in _GENERIC}


def is_follow_up(question: str, earlier: Sequence[str]) -> bool:
    """The question needs the earlier student questions `earlier` to be understood (none: never)."""
    earlier = [q for q in earlier if q.strip()]
    if not earlier:
        return False
    if about_conversation(question):
        return True
    if not _content(question) and len(question.split()) <= 4:  # "Why?", "And then?", "How so?"
        return True
    if not REFERS_BACK_RE.search(question):
        return False
    known = set().union(*(_content(q) for q in earlier))
    new = _content(question) - known - _PRESENTATION
    if not new:
        return True
    return (len(new) <= MAX_NEW_WORDS and len(question.split()) <= MAX_FOLLOW_UP_WORDS
            and _points_back(question, new))


def _points_back(question: str, new: set[str]) -> bool:
    """A pronoun that stands for something earlier: "it", "its", "them", "they", or "this", "that", "these",
    "those" not used as a determiner of a new word ("this theorem"). A new word right after it that ends the
    question after "is"/"does" is a predicate, not a noun it determines ("why is that faster?", but not "what
    is this theorem?"). A pronoun after a new word of
    the question itself points to that word ("what are arteries, and what do they carry?"), and "what does
    it mean" and "why is it dark at night?" point to nothing."""
    words = [m.group().lower() for m in _WORD_RE.finditer(question)]
    for i, w in enumerate(words):
        if any(earlier in new for earlier in words[:i]):
            return False
        if w in PRONOUNS:
            if w == "it" and (i + 1 < len(words) and words[i + 1] in ("mean", "means", "meant")
                              or _dummy_it(words, i, new)):
                continue
            return True
        if w in DEMONSTRATIVES:
            following = words[i + 1] if i + 1 < len(words) else None
            if following is None or following not in new or (
                    i + 2 == len(words) and i > 0 and words[i - 1] in _COPULAS and words[0] not in _WH):
                return True
    return False


def _dummy_it(words: list[str], i: int, new: set[str]) -> bool:
    """"it" as the subject of "is" that stands for nothing: new content after its predicate ("why is it dark
    at night?", "is it true that current flows?"). "Why is it faster?", "is it always true?" point back."""
    if not (i > 0 and words[i - 1] in _BE) and not (i + 1 < len(words) and words[i + 1] in _BE):
        return False
    rest = words[i + 1:]
    if rest and rest[0] in _BE:
        rest = rest[1:]
    return any(w in new for w in rest[1:])
