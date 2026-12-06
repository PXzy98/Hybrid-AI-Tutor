"""Y18: a question about the student's own learning is answered from the student's learning record, which only
the local model sees (rule 2). Fictional data; the models are fakes."""
import pytest

from app.core.schemas import (
    AskRequest,
    LearnerContext,
    OwnRecord,
    PIIResult,
    RecordKc,
    RecordQuiz,
    RequestContext,
)
from app.learner.own_record import MAX_KCS, NO_CONSENT_NOTE, prompt_block
from app.llm.cloud_guard import build_cloud_request
from app.llm.fake import FakeLLMClient
from app.prompts.render import NO_RECORD_INSTRUCTION, render_cloud, render_local
from tests.test_ask_v2 import World, _login
from tests.test_quizzes_v2 import MCQ, TF

OWN = "Did I pass the quiz? Which questions did I get wrong?"


@pytest.fixture
def world(make_client):
    with make_client() as client:
        w = World(client)
        w.enrol("bob")
        w.consent("alice")  # bob never agreed
        quiz = w.prof.post(f"{w.url}/quizzes", json={"title": "Week 1 check", "module_id": w.module,
                                                     "questions": [MCQ, TF]}).json()
        w.prof.patch(f"{w.url}/quizzes/{quiz['id']}", json={"status": "published"})
        for name in ("alice", "bob"):  # the Ohm's law question wrong, the true/false question right
            r = _login(w.app, name).post(f"{w.url}/quizzes/{quiz['id']}/attempt", json={"answers": [1, 1]})
            assert r.status_code == 201, r.text
        w.services.local_llm = FakeLLMClient("Fake local answer.", model="fake-local")
        w.services.cloud_llm = FakeLLMClient("Fake cloud answer.", model="fake-cloud", backend="cloud")
        yield w


def _ask(world, name: str, question: str) -> dict:
    client = _login(world.app, name)
    r = client.post(f"{world.url}/ask", json={"question": question, "module_id": world.module})
    assert r.status_code == 200, r.text
    return r.json()


def test_the_local_model_gets_the_record_as_my_progress_shows_it(world):
    alice = _login(world.app, "alice")
    band = alice.get(f"{world.url}/me/profile").json()["modules"][0]["kcs"][0]["band"]
    body = _ask(world, "alice", OWN)
    assert body["route_target"] == "local"
    sent = world.services.local_llm.sent_text()
    assert f"- Circuits: Ohm's law: {band}" in sent  # the level of My progress, not another one
    assert "- Week 1 check: 1/2; wrong answers on: Ohm's law" in sent
    assert NO_CONSENT_NOTE not in body["warnings"]


def test_a_student_who_did_not_agree_gets_no_record_and_one_note(world):
    body = _ask(world, "bob", OWN)
    assert body["route_target"] == "local" and NO_CONSENT_NOTE in body["warnings"]
    sent = world.services.local_llm.sent_text()
    assert NO_RECORD_INSTRUCTION in sent
    assert "Week 1 check" not in sent and "Ohm's law: " not in sent


def test_a_course_question_gets_no_record(world):
    body = _ask(world, "alice", "Create a lesson plan for this module.")
    assert NO_CONSENT_NOTE not in body["warnings"]
    sent = world.services.local_llm.sent_text() + world.services.cloud_llm.sent_text()
    assert "Week 1 check" not in sent and "learning record" not in sent


RECORD = OwnRecord(kcs=[RecordKc(module="Circuits", name="Ohm's law", band="basic")],
                   misconceptions=["Current is used up in a resistor."],
                   quizzes=[RecordQuiz(title="Week 1 check", score=1, total=2, wrong_kcs=["Ohm's law"])])


def test_the_record_never_reaches_a_cloud_request():
    ctx = RequestContext(request_id="r", request=AskRequest(student_id="s", topic="t", question=OWN),
                         learner=LearnerContext(record=RECORD))
    ctx.pii = PIIResult(sanitized_text=OWN)
    assert "Week 1 check" in "\n".join(m["content"] for m in render_local(ctx))
    cloud = "\n".join(m["content"] for m in render_cloud(build_cloud_request(ctx)))
    assert "Week 1 check" not in cloud and "Ohm's law" not in cloud and "used up" not in cloud


def test_the_prompt_block_lists_bands_misconceptions_and_quizzes():
    text = prompt_block(RECORD)
    assert "- Circuits: Ohm's law: basic" in text
    assert '- "Current is used up in a resistor."' in text
    assert "- Week 1 check: 1/2; wrong answers on: Ohm's law" in text
    empty = prompt_block(OwnRecord())
    assert "- no quiz taken yet" in empty and "- none" in empty


def test_a_course_with_many_kcs_keeps_the_weakest():
    from types import SimpleNamespace

    from app.core.schemas import KcState
    from app.learner.own_record import kc_bands

    kcs = [SimpleNamespace(id=f"K{i}", name=f"KC {i}") for i in range(MAX_KCS + 6)]
    content = SimpleNamespace(topics=lambda: ["m"], kcs=lambda code: kcs,
                              topic=lambda code: SimpleNamespace(name="Module"))
    weak = {"K3", "K28"}
    learner = SimpleNamespace(
        knowledge=SimpleNamespace(state=lambda sid, ids: {
            i: KcState(kc_id=i, p_mastery=0.2 if i in weak else 0.95,
                       level="basic" if i in weak else "advanced") for i in ids}),
        band=lambda s: s.level)
    rows, more = kc_bands(learner, content, "s", "general")
    assert len(rows) == MAX_KCS and more == 6
    assert {"KC 3", "KC 28"} <= {r.name for r in rows}


def test_a_question_without_a_module_has_the_level_of_my_progress(world):
    """It was always "intermediate" (v7 1e finding 2), whatever My progress showed."""
    alice = _login(world.app, "alice")
    bands = {k["band"] for m in alice.get(f"{world.url}/me/profile").json()["modules"] for k in m["kcs"]}
    r = alice.post(f"{world.url}/ask", json={"question": "What is my mastery level in this course?"})
    assert r.status_code == 200, r.text
    assert bands == {"basic"} and r.json()["kc_level"] == "basic"


def test_the_quizzes_are_the_students_own_in_this_course(world):
    from sqlmodel import Session, select

    from app.learner.own_record import latest_quizzes
    from app.storage.models import Quiz, QuizAttempt

    engine = world.services.engine
    with Session(engine) as db:
        mine = db.exec(select(QuizAttempt).join(Quiz, Quiz.id == QuizAttempt.quiz_id)
                       .where(Quiz.course_id == world.course)).all()
        assert len(mine) == 2  # one attempt per student
        student = mine[0].student_id
        other = Quiz(course_id=world.demo, title="Other course quiz", status="published", questions=[TF])
        db.add(other)
        db.commit()
        db.add(QuizAttempt(quiz_id=other.id, course_id=world.demo, student_id=student, answers=[1],
                           correct=[True], score=1, total=1))
        db.commit()
    quizzes = latest_quizzes(engine, world.course, student, world.services.content)
    # one attempt: not the other student's, not the other course's
    assert [q.title for q in quizzes] == ["Week 1 check"]


def test_a_question_with_a_grade_in_it_still_gets_the_record(world):
    """The grade filter redacts "my quiz score was 60%"; the record is built all the same (Y17 review)."""
    body = _ask(world, "alice", "My quiz score was 60%, how should I improve?")
    assert body["route_target"] == "local"
    assert "- Week 1 check: 1/2" in world.services.local_llm.sent_text()
