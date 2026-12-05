"""The student's own learning record for a question about it (Y18; v7 plan section 1e).

For a question of kind own_learning (Y17: "which topics am I weakest in", "did I pass the quiz", "a plan for
me") the LOCAL prompt gets what My progress shows the student: the band of each KC (of the question's module,
or of the whole course when it has none), the open misconceptions and the latest quiz attempts (score and the
KCs of the wrong answers). Only `render_local` reads it (rule 2: the cloud request keeps its three labels),
nothing of it is logged (rule 1), and without consent nothing is read: the student gets one note instead.
"""
from sqlalchemy import Engine
from sqlmodel import Session, select

from app.core.schemas import OwnRecord, RecordKc, RecordQuiz
from app.learner.misconceptions import MAX_IN_PROMPT
from app.storage.models import Quiz, QuizAttempt

MAX_KCS = 24  # a course with many KCs: the weakest ones (the 9B local model has a short context)
MAX_QUIZZES = 3
BAND_ORDER = {"basic": 0, "intermediate": 1, "advanced": 2, "mastered": 3}
RECORD_INTRO = (
    "The student's own learning record in this course, exactly as they see it on My progress. Use it to "
    "answer questions about their progress, level, mistakes, quiz results or a plan for them. When you name "
    "a level, use these levels. Do not invent marks, levels or results that are not listed."
)
NO_CONSENT_NOTE = ("You have not agreed to let the tutor keep a learning profile, so this answer cannot use "
                   "your progress, levels or quiz results.")


def kc_bands(learner, content, student_id: str, topic: str) -> tuple[list[RecordKc], int]:
    """The bands of My progress for the module of the question, or for every module; the weakest MAX_KCS."""
    codes = [topic] if topic in content.topics() else list(content.topics())
    rows: list[RecordKc] = []
    for code in codes:
        kcs = content.kcs(code)
        states = learner.knowledge.state(student_id, [k.id for k in kcs])
        title = content.topic(code).name
        rows += [RecordKc(module=title, name=k.name, band=learner.band(states[k.id])) for k in kcs]
    if len(rows) <= MAX_KCS:
        return rows, 0
    kept = sorted(range(len(rows)), key=lambda i: (BAND_ORDER.get(rows[i].band, 1), i))[:MAX_KCS]
    return [rows[i] for i in sorted(kept)], len(rows) - MAX_KCS


def latest_quizzes(engine: Engine, course_id: int, student_id: str, content) -> list[RecordQuiz]:
    """The student's newest quiz attempts in this course: score, total and the KCs answered wrongly."""
    with Session(engine) as db:
        rows = db.exec(select(QuizAttempt, Quiz).join(Quiz, Quiz.id == QuizAttempt.quiz_id).where(
            QuizAttempt.student_id == student_id, Quiz.course_id == course_id)
            .order_by(QuizAttempt.submitted_at.desc()).limit(MAX_QUIZZES)).all()
    out = []
    for attempt, quiz in rows:
        wrong = []
        for q, ok in zip(quiz.questions or [], attempt.correct, strict=False):
            kc = content.kc(q.get("kc")) if not ok and q.get("kc") else None
            if kc and kc.name not in wrong:
                wrong.append(kc.name)
        out.append(RecordQuiz(title=quiz.title, score=attempt.score, total=attempt.total, wrong_kcs=wrong))
    return out


def build_record(learner, content, student_id: str, topic: str, *, engine: Engine | None = None,
                 course_id: int | None = None) -> OwnRecord | None:
    """The record of a consenting student, or None (no consent: nothing is read)."""
    if not learner.has_consent(student_id):
        return None
    kcs, more = kc_bands(learner, content, student_id, topic)
    kc_ids = [k.id for code in ([topic] if topic in content.topics() else content.topics())
              for k in content.kcs(code)]
    misconceptions = [m.statement for m in learner.open_misconceptions(student_id, kc_ids)][:MAX_IN_PROMPT]
    quizzes = latest_quizzes(engine, course_id, student_id, content) if engine and course_id else []
    return OwnRecord(kcs=kcs, more_kcs=more, misconceptions=misconceptions, quizzes=quizzes)


def prompt_block(record: OwnRecord) -> str:
    """For the LOCAL prompt only."""
    lines = [RECORD_INTRO, "Level of each knowledge component:"]
    lines += [f"- {k.module}: {k.name}: {k.band}" for k in record.kcs] or ["- (no knowledge components yet)"]
    if record.more_kcs:
        lines.append(f"- {record.more_kcs} more not listed, none at a lower level than the ones listed")
    lines.append("Open misunderstandings:")
    lines += [f'- "{m}"' for m in record.misconceptions] or ["- none"]
    lines.append("Latest quiz results:")
    for q in record.quizzes:
        wrong = f"; wrong answers on: {', '.join(q.wrong_kcs)}" if q.wrong_kcs else ""
        lines.append(f"- {q.title}: {q.score}/{q.total}{wrong}")
    if not record.quizzes:
        lines.append("- no quiz taken yet")
    return "\n".join(lines)
