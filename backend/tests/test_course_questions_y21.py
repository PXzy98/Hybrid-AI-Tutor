"""Y21: questions about the course itself (a lecture, the syllabus, dates, grading) are answered locally from
the course's own files. Fictional data and fake models only."""

import numpy as np
import pytest

from app.core.schemas import AskRequest, Chunk, PIIResult, RequestContext, RouteInput, SemanticAnalysis
from app.pipeline.steps.retrieve import lecture_scope
from app.platform import course_scope
from app.platform.course_scope import CourseScope
from app.prompts.render import COURSE_QUESTION_INSTRUCTION, render_local
from app.routing import semantic
from app.routing.course_question import is_course_question, referenced_module, unit_reference
from app.routing.evidence import select_passages
from app.routing.semantic import SemanticRouter

NUMBERED = [("intro", "Lecture 1: Widgets", 1), ("gears", "Lecture 2: Gears", 2),
            ("review", "Lecture 20: Course review", 3)]
BY_TOPIC = [("immune", "The immune system", 1), ("repair", "Tissue repair", 2)]


def course_chunk(text="Lecture 3 introduces gear trains.", module_id=3):
    return Chunk(text=text, source="course/7/3/lecture3.pdf", topic="course:7", score=1.0,
                 metadata={"course_id": 7, "module_id": module_id})


def input_for(question, passages=()):
    return RouteInput(sanitized_question=question, topic="course:7", pii=PIIResult(sanitized_text=question),
                      passage_count=len(passages), passages=list(passages), method="lr",
                      retrieval_status="returned")


def analysis(**kw):
    values = {"method": "lr", "reliable": True, "cloud_probability": 0.1, "requires_evidence": True}
    return SemanticAnalysis(**{**values, **kw})


def scores(relevance, support):
    def score(name, pairs, cfg):
        return np.full(len(pairs), relevance if name == cfg.relevance_model else support)

    return score


@pytest.fixture
def router(use_config):
    use_config({"routing": {"impl": "semantic"}})
    return SemanticRouter()


# ------------------------------------------------------------------ the rule


@pytest.mark.parametrize("question", [
    "What is lecture 3 about?", "I missed week 5, what did it go over?",
    "Can you give me a recap of lecture 10?", "Summarize lecture 8 for me.", "What topics are in session 5?",
    "What did we cover in the third recitation?", "What did we learn in lecture 3?",
    "Can you summarize the syllabus?", "What is this course about?", "Give me an overview of the course.",
])
def test_questions_about_the_course_itself(question):
    assert is_course_question(question)


@pytest.mark.parametrize("question", [
    "Explain how a gear train changes torque.", "Is the derivation in lecture 3 correct for negative x?",
    "What does lecture 6 say about the measurement setup?", "What does the course material say about gears?",
    "Explain the gear ratio from lecture 3.", "Can you explain why the derivation in lecture 3 is wrong?",
    "Solve problem 2 of week 4 for me.", "What is a Thevenin equivalent?", "What is a widget about?",
])
def test_concept_questions_are_not_course_questions(question):
    assert not is_course_question(question)


def test_a_lecture_number_names_only_a_module_titled_with_that_number():
    assert unit_reference("the second session?") == ("session", 2)
    assert referenced_module("What is lecture 20 about?", NUMBERED) == "review"  # the title's number
    assert referenced_module("What is lecture 3 about?", NUMBERED) is None  # no module numbered 3
    # modules titled by topic: their order is not the calendar's numbering
    assert referenced_module("What is session 2 about?", BY_TOPIC) is None
    assert referenced_module("What is session 9 about?", BY_TOPIC) is None
    assert referenced_module("What is this course about?", BY_TOPIC) is None


def test_a_week_is_never_taken_for_a_lecture_of_the_same_number():
    mixed = [("l2", "Lecture 2: Gears", 1), ("w2", "Week 2: Levers", 2)]
    assert referenced_module("What is week 2 about?", mixed) == "w2"
    assert referenced_module("What is session 2 about?", mixed) == "l2"  # a session is a lecture
    assert referenced_module("What is week 2 about?", NUMBERED) is None  # no week 2: calendar first


# ------------------------------------------------------------------ routing


def test_a_capable_lecture_question_goes_local_without_qa_support(router, monkeypatch):
    # no passage is judged relevant and none answers it: the summary is still in the course's own files
    monkeypatch.setattr("app.routing.evidence.pair_scores", scores(0.01, 0.01))
    r = router.decide(input_for("What is lecture 3 about?", [course_chunk()]), analysis(), 0.6)
    assert r.target == "local" and "course itself" in r.reasons[-1]


def test_a_capable_logistics_question_goes_local_without_qa_support(router, monkeypatch):
    monkeypatch.setattr("app.routing.evidence.pair_scores", scores(0.01, 0.01))
    a = analysis(question_kind="logistics")
    r = router.decide(input_for("Is there a required textbook?", [course_chunk()]), a, 0.6)
    assert r.target == "local"


@pytest.mark.parametrize("change", [{"reliable": False}, {"cloud_probability": 0.9},
                                    {"requires_fresh_evidence": True}])
def test_a_course_question_keeps_the_capability_gate_and_the_freshness_check(router, monkeypatch, change):
    monkeypatch.setattr("app.routing.evidence.pair_scores", scores(0.01, 0.01))
    a = analysis(**change)
    assert router.decide(input_for("What is lecture 3 about?", [course_chunk()]), a, 0.6).target == "cloud"


def test_a_concept_question_still_needs_supported_evidence(router, monkeypatch):
    monkeypatch.setattr("app.routing.evidence.pair_scores", scores(0.01, 0.01))
    x = input_for("Explain how a gear train changes torque.", [course_chunk()])
    assert router.decide(x, analysis(), 0.6).target == "cloud"


def test_the_course_path_follows_the_logistics_switch(router, monkeypatch):
    monkeypatch.setattr("app.routing.evidence.pair_scores", scores(0.01, 0.01))
    monkeypatch.setattr(semantic, "LOGISTICS_LOCAL", False)
    assert router.decide(input_for("What is lecture 3 about?", [course_chunk()]), analysis(), 0.6).target \
        == "cloud"


def test_a_course_question_is_answered_from_every_retrieved_passage_marked_unverified(router, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr("app.routing.evidence.pair_scores", scores(0.01, 0.01))
    x = input_for("What is lecture 3 about?", [course_chunk(), course_chunk("Gears mesh.", module_id=None)])
    r = router.decide(x, analysis(), 0.6)
    chosen = select_passages(x, r.evidence, get_settings().routing, course=True)
    assert [c.text for c in chosen] == [c.text for c in x.passages]
    assert all(c.metadata["evidence_check"] == "unverified" for c in chosen)


# ------------------------------------------------------------------ retrieval and the local prompt


def _ctx(question, kind="concept", topic="general"):
    ctx = RequestContext(request_id="r1", request=AskRequest(student_id="s1", topic=topic, question=question))
    ctx.pii = PIIResult(sanitized_text=question)
    ctx.semantic_analysis = analysis(question_kind=kind)
    return ctx


def _scope(titles):
    return CourseScope(course_id=7, content=None, learner=None, retriever=None, sessions=None,
                       modules={code: i for i, (code, _, _) in enumerate(titles, 1)},
                       module_titles=tuple(titles))


def test_a_lecture_question_is_searched_in_that_lectures_module_as_a_concept_question():
    with course_scope.use(_scope(NUMBERED)):
        assert lecture_scope(_ctx("What is lecture 2 about?", kind="logistics")) == ("gears", "concept")
        assert lecture_scope(_ctx("When is homework 2 due?", kind="logistics")) == ("general", "logistics")
        # no module titled lecture 7: the calendar and syllabus first
        assert lecture_scope(_ctx("What is lecture 7 about?")) == ("general", "logistics")
        assert lecture_scope(_ctx("What is this course about?")) == ("general", "concept")
    assert lecture_scope(_ctx("What is lecture 2 about?")) == ("general", "concept")  # outside a course


def test_the_local_prompt_forbids_inventing_course_facts_only_for_course_questions():
    def system(ctx):
        return render_local(ctx)[0]["content"]

    assert COURSE_QUESTION_INSTRUCTION in system(_ctx("When is the quiz?", kind="logistics"))
    assert COURSE_QUESTION_INSTRUCTION in system(_ctx("Can you summarize the syllabus?"))
    assert COURSE_QUESTION_INSTRUCTION not in system(_ctx("Explain how a gear train changes torque."))
    own = _ctx("How did I do in lecture 3's quiz?", kind="own_learning")
    assert COURSE_QUESTION_INSTRUCTION not in system(own)
