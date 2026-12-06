"""Y21: questions about the course itself that the question type head does not mark as logistics.

"What is lecture 3 about?", "I missed week 5, what did it go over?", "Can you summarize the syllabus?": the
answer is in the course's own material (the module of that lecture, the syllabus), but no single passage
"answers" a summary question, so the passage-by-passage evidence check rejected them and they went to the
cloud. A rule, like Y17, so it is the same for every course type and can be tested on a fixed list.

`referenced_module` maps "lecture 3", "week 2", "session 5", "the third recitation" to the course module: by
the number in the module titles ("Lecture 20: Course review", "Week 2: Arrays") only. A course whose modules
are titled by topic does not number them as its calendar does (the sixth module of a pathology course is not
its session 6), so there the question is not tied to a module: it searches the course's calendar and syllabus
first.
"""
import re
from collections.abc import Sequence

_UNITS = r"lecture|lec|week|session|recitation|class|module|unit|chapter|lesson|topic"
_ORDINALS = {w: i for i, w in enumerate(
    "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth "
    "fifteenth sixteenth seventeenth eighteenth nineteenth twentieth".split(), 1)}
UNIT_RE = re.compile(rf"\b(?P<unit>{_UNITS})\s*(?:notes?\s*)?(?:#|no\.?\s*)?(?P<n>\d{{1,3}})\b"
                     rf"|\bthe\s+(?P<ord>{'|'.join(_ORDINALS)})\s+(?P<unit2>{_UNITS})\b", re.I)
# Words about what a lecture covers. "about" only at the end ("what is lecture 3 about?"), not "what does
# lecture 3 say about X?"; no "explain": "explain the chain rule from lecture 3" asks for the content itself.
_ABOUT = (r"about(?=\W*$)|cover(?:s|ed)?|summar(?:y|ise|ize)|recap|overview|go(?:es)? over|went over|"
          r"discussed|topics?|learned|learnt|(?:did|do|will)\s+we\s+learn|taught|happened|outline|"
          r"key (?:ideas|points)|main (?:ideas|points)|missed")
UNIT_ABOUT_RE = re.compile(rf"\b(?:{_ABOUT})\b", re.I)
# a question about content that only names the lecture it comes from: "why is the derivation in lecture 3
# wrong?", "how do I solve problem 2 of week 4?"
CONTENT_RE = re.compile(r"\b(?:why|how\s+(?:do|does|did|can|should|would|is|are)|explain|derive|derivation|"
                        r"prove|proof|solve|calculate|compute|example\s+of)\b", re.I)
# units that name the same thing: "session 5" of a course whose modules are "Lecture 5", but never "week 2"
# for "Lecture 2"
_SAME_UNIT = ({"lecture", "lec", "class", "session", "lesson"}, {"week"}, {"recitation"},
              {"module", "unit", "chapter", "topic"})
# the course or its syllabus as a whole: "what is this course about", "summarize the syllabus"
OVERVIEW_RE = re.compile(
    r"\b(?:summar(?:y|ise|ize)|overview|outline|recap)\b.{0,40}\b(?:syllabus|course|class)\b"
    r"|\bsyllabus\b.{0,30}\b(?:summar(?:y|ise|ize)|overview)\b"
    r"|\bwhat\b.{0,20}\b(?:this|the)\s+(?:course|class)\s+(?:is\s+|was\s+|will\s+be\s+)?(?:all\s+)?about\b"
    r"|\bwhat\s+(?:does|will)\s+(?:this|the)\s+(?:course|class)\s+(?:cover|teach)\b", re.I)


def unit_reference(question: str) -> tuple[str, int] | None:
    """("lecture", 3) for "what is lecture 3 about?", ("recitation", 3) for "the third recitation"."""
    m = UNIT_RE.search(question)
    if not m:
        return None
    if m.group("n"):
        return m.group("unit").lower(), int(m.group("n"))
    return m.group("unit2").lower(), _ORDINALS[m.group("ord").lower()]


def is_course_question(question: str) -> bool:
    """A question about a part of the course (a lecture, week, session) or about the course as a whole."""
    return bool(OVERVIEW_RE.search(question)
                or (unit_reference(question) is not None and UNIT_ABOUT_RE.search(question)
                    and not CONTENT_RE.search(question)))


def _same_unit(a: str, b: str) -> bool:
    return any(a.lower() in group and b.lower() in group for group in _SAME_UNIT)


def referenced_module(question: str, modules: Sequence[tuple[str, str, int]]) -> str | None:
    """The code of the module whose title carries the unit and number the question names ("week 2" ->
    "Week 2: Arrays", never "Lecture 2"), from (code, title, position) rows; None when it names none or no
    module title has that unit and number."""
    ref = unit_reference(question)
    if ref is None:
        return None
    for code, title, _ in modules:
        m = re.match(rf"\s*({_UNITS})\s*(\d{{1,3}})\b", title, re.I)
        if m and int(m.group(2)) == ref[1] and _same_unit(m.group(1), ref[0]):
            return code
    return None
