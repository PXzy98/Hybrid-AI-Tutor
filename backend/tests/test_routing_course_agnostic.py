"""Course-agnostic routing: the course's own facts as evidence, logistics questions answered locally from the
course's files, and the course material as training support. Fictional data and fake models only."""

import numpy as np
import pytest

from app.core.schemas import (
    AskRequest,
    Chunk,
    CourseRef,
    PIIResult,
    RequestContext,
    RouteInput,
    SemanticAnalysis,
)
from app.core.services import build_services
from app.pipeline.steps.route import RouteStep
from app.platform import course_scope
from app.platform.course_scope import CourseScope
from app.routing import semantic
from app.routing.course_info import COURSE_INFO_ORIGIN, about_course, course_info_chunk, with_course_info
from app.routing.semantic import SemanticRouter

COURSE = CourseRef(id=7, code="ABC 1234", title="Introduction to Widgets")


def course_chunk(text="Widgets are assembled from three parts.", module_id=3):
    return Chunk(text=text, source="course/7/3/lecture1.pdf", topic="course:7", score=1.0,
                 metadata={"course_id": 7, "module_id": module_id})


def syllabus_chunk(text="Homework 2 is due on the Friday of week 5."):
    return course_chunk(text, module_id=None)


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


# ------------------------------------------------------------------ the course information passage


def test_course_info_passage_holds_the_course_record():
    info = course_info_chunk(COURSE)
    assert "Introduction to Widgets" in info.text and "ABC 1234" in info.text
    assert info.topic == "course:7" and info.metadata["module_id"] is None
    assert info.metadata["origin"] == COURSE_INFO_ORIGIN
    assert course_info_chunk(None) is None  # API v1: no stored course


@pytest.mark.parametrize("question, expected", [
    ("what is the name of the course", True),
    ("What's the course code?", True),
    ("Who is the instructor?", True),
    ("When is homework 2 due?", False),  # answered by the course's files
    ("Can I use an AI assistant in this course?", False),
    ("How do widgets rotate?", False),
])
def test_only_questions_about_the_course_record_get_the_passage(question, expected):
    assert about_course(question) is expected
    passages = with_course_info([course_chunk()], COURSE, question)
    assert (len(passages) == 2) is expected
    assert passages[0] == course_chunk()  # the retriever's order (citation numbers) is kept


def test_course_info_is_added_once():
    once = with_course_info([], COURSE, "what is this course called?")
    assert with_course_info(once, COURSE, "what is this course called?") == once


# ------------------------------------------------------------------ logistics questions


def logistics(**kw):
    # inside the training support, but the capability head is unsure, so the capability gate fails
    return analysis(question_kind="logistics", cloud_probability=0.9, **kw)


def test_logistics_question_goes_local_on_relevant_course_level_material(router, monkeypatch):
    monkeypatch.setattr("app.routing.evidence.pair_scores", scores(0.9, 0.3))
    r = router.decide(input_for("When is homework 2 due?", [syllabus_chunk()]), logistics(), 0.6)
    assert r.target == "local" and r.evidence.checked
    assert "logistics" in r.reasons[-1]


def test_logistics_question_keeps_the_out_of_distribution_gate(router, monkeypatch):
    # course material does not relax the out-of-distribution gate (guide T17), even with QA support
    monkeypatch.setattr("app.routing.evidence.pair_scores", scores(0.99, 0.99))
    a = logistics(reliable=False)
    assert router.decide(input_for("When is homework 2 due?", [syllabus_chunk()]), a, 0.6).target == "cloud"


def test_logistics_question_needs_course_level_material(router, monkeypatch):
    monkeypatch.setattr("app.routing.evidence.pair_scores", scores(0.9, 0.3))
    a = logistics()
    assert router.decide(input_for("When is homework 2 due?", [course_chunk()]), a, 0.6).target == "cloud"


def test_logistics_question_with_nothing_relevant_goes_cloud(router, monkeypatch):
    monkeypatch.setattr("app.routing.evidence.pair_scores", scores(0.01, 0.01))
    a = logistics()
    assert router.decide(input_for("When is homework 2 due?", [syllabus_chunk()]), a, 0.6).target == "cloud"


def test_current_logistics_needs_supported_evidence(router, monkeypatch):
    monkeypatch.setattr("app.routing.evidence.pair_scores", scores(0.9, 0.3))
    a = logistics(requires_fresh_evidence=True)
    assert router.decide(input_for("Is homework 2 still due Friday?", [syllabus_chunk()]), a, 0.6).target \
        == "cloud"


def test_logistics_shortcut_can_be_turned_off(router, monkeypatch):
    monkeypatch.setattr("app.routing.evidence.pair_scores", scores(0.9, 0.3))
    monkeypatch.setattr(semantic, "LOGISTICS_LOCAL", False)
    a = logistics()
    assert router.decide(input_for("When is homework 2 due?", [syllabus_chunk()]), a, 0.6).target == "cloud"


def test_concept_questions_keep_the_capability_gate(router, monkeypatch):
    monkeypatch.setattr("app.routing.evidence.pair_scores", scores(0.99, 0.99))
    a = analysis(reliable=False)
    assert router.decide(input_for("How do widgets rotate?", [syllabus_chunk()]), a, 0.6).target == "cloud"


# ------------------------------------------------------------------ course material as training support


def fake_encoder(monkeypatch, router, similarity, course_support=True):
    monkeypatch.setattr(semantic, "COURSE_SUPPORT", course_support)
    monkeypatch.setattr(router, "embed", lambda text: np.array([1.0, 0.0], dtype=np.float32))
    other = np.sqrt(max(0.0, 1 - similarity ** 2))
    monkeypatch.setattr(semantic, "encode_passages",
                        lambda texts, cfg: np.array([[similarity, other]] * len(texts), dtype=np.float32))


def test_course_support_is_off_by_default(router, monkeypatch):
    # the out-of-distribution gate stays until the decision of 2026-11-13 is revised (guide T17)
    assert semantic.COURSE_SUPPORT is False
    fake_encoder(monkeypatch, router, 0.99, course_support=False)
    a = analysis(reliable=False, requires_evidence=False)
    assert router.with_course_support(a, input_for("How do widgets rotate?", [course_chunk()])) == a


def test_close_course_material_brings_a_question_into_the_support(router, monkeypatch):
    fake_encoder(monkeypatch, router, 0.8)
    a = router.with_course_support(analysis(reliable=False, requires_evidence=False),
                                   input_for("How do widgets rotate?", [course_chunk()]))
    assert a.reliable and a.requires_evidence  # it must now be answered from the material


def test_distant_material_leaves_a_question_outside(router, monkeypatch):
    fake_encoder(monkeypatch, router, 0.2)
    a = analysis(reliable=False)
    assert router.with_course_support(a, input_for("How do widgets rotate?", [course_chunk()])) == a
    assert router.with_course_support(a, input_for("How do widgets rotate?")) == a  # no passages


def test_course_support_without_an_encoder_changes_nothing(router, monkeypatch):
    def fail(*args):
        raise OSError("no encoder")

    monkeypatch.setattr(router, "embed", fail)
    a = analysis(reliable=False)
    assert router.with_course_support(a, input_for("How do widgets rotate?", [course_chunk()])) == a


def test_supported_but_unanswered_question_still_goes_cloud(router, monkeypatch):
    fake_encoder(monkeypatch, router, 0.8)
    monkeypatch.setattr("app.routing.evidence.pair_scores", scores(0.9, 0.1))
    x = input_for("How do widgets rotate?", [course_chunk()])
    a = router.with_course_support(analysis(reliable=False, requires_evidence=False), x)
    assert router.decide(x, a, 0.6).target == "cloud"


# ------------------------------------------------------------------ the route step


async def route_course_name_question(use_config, monkeypatch, reliable):
    """The reported case: "what is the name of the course" in the whole course. Only the course record
    answers it."""
    services = build_services(use_config({"routing": {"impl": "semantic"}}))
    fake_encoder(monkeypatch, services.router, 0.7, course_support=False)

    def support(name, pairs, cfg):  # only the course information passage answers the question
        return np.array([0.95 if "name (title)" in passage else 0.05 for _, passage in pairs])

    monkeypatch.setattr("app.routing.evidence.pair_scores", support)
    question = "what is the name of the course"
    request = AskRequest(student_id="s", topic="general", question=question)
    ctx = RequestContext(request_id="r", request=request, course=COURSE)
    ctx.pii = PIIResult(sanitized_text=question)
    ctx.passages = [course_chunk()]
    ctx.retrieval_status = "returned"
    ctx.semantic_analysis = analysis(reliable=reliable, cloud_probability=0.2)
    scope = CourseScope(course_id=7, content=None, learner=None, retriever=None, sessions=None, modules={})
    with course_scope.use(scope):
        return await RouteStep(services).run(ctx)


async def test_the_course_name_question_is_answered_locally(use_config, monkeypatch):
    # the course record supplies the answer, the evidence models confirm it, and the local model answers
    ctx = await route_course_name_question(use_config, monkeypatch, reliable=True)
    assert ctx.target == "local"
    assert any(c.metadata.get("origin") == COURSE_INFO_ORIGIN for c in ctx.passages)  # cited in the answer


async def test_the_course_name_question_outside_the_support_goes_cloud(use_config, monkeypatch):
    # the course material does not relax the out-of-distribution gate (guide T17)
    ctx = await route_course_name_question(use_config, monkeypatch, reliable=False)
    assert ctx.target == "cloud"
