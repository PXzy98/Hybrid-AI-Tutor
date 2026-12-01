"""The course's own facts as one evidence passage (course-agnostic routing).

The course name, code and term live in the course record, not in the uploaded material, so a question such
as "what is the name of this course?" found no passage that answers it: the evidence check failed and the
question went to the cloud model. The route step adds this passage to the retrieved ones when the question is
about the course itself; it is checked by the same relevance and QA-support models as every other passage,
and reaches the answer only when they accept it (or as an unverified source, like any retrieved passage).
"""

import re

from app.core.schemas import Chunk

COURSE_INFO_ORIGIN = "course_info"
# A question about the course record itself: its name, title, code or number, term, or who teaches it. Other
# logistics questions (deadlines, grading) are answered by the course's files and do not get the passage.
_COURSE_WORD = r"\b(course|class)\b"
_RECORD_WORD = r"\b(name|named|called|title|code|number)\b"
_ABOUT_COURSE = re.compile(
    rf"{_COURSE_WORD}.*{_RECORD_WORD}|{_RECORD_WORD}.*{_COURSE_WORD}"
    r"|\b(instructor|professor|lecturer|teacher|teaches|teaching|term|semester)\b",
    re.IGNORECASE,
)


def about_course(question: str) -> bool:
    return bool(_ABOUT_COURSE.search(question))


def course_info_chunk(course) -> Chunk | None:
    """The course record as a course-level passage (`module_id` None, topic `course:<id>`), or None without
    a stored course (API v1)."""
    course_id = getattr(course, "id", None)
    title = " ".join(str(getattr(course, "title", "") or "").split())
    if course_id is None or not title:
        return None
    code = " ".join(str(getattr(course, "code", "") or "").split())
    term = " ".join(str(getattr(course, "term_label", "") or "").split())
    lines = [f"Course information. The name (title) of this course is {title}."]
    if code:
        lines.append(f"The course code is {code}, so the course is {code}: {title}.")
    if term:
        lines.append(f"The course is offered in the term {term}.")
    return Chunk(
        text=" ".join(lines),
        source=f"course/{course_id}/_course/course_info",
        topic=f"course:{course_id}",
        score=0,
        metadata={"course_id": course_id, "module_id": None, "origin": COURSE_INFO_ORIGIN},
    )


def with_course_info(passages: list[Chunk], course, question: str) -> list[Chunk]:
    """The retrieved passages plus the course information passage when the question is about the course;
    unchanged otherwise or when it is already there. Appended, so the retriever's order (and citation numbers)
    of the course material stays as it was."""
    if not about_course(question):
        return passages
    info = course_info_chunk(course)
    if info is None or any(c.metadata.get("origin") == COURSE_INFO_ORIGIN for c in passages):
        return passages
    return [*passages, info]
