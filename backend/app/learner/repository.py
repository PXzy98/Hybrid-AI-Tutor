"""All database access of the learner model.

One repository serves one course: knowledge state, module levels, evidence and misconceptions are keyed by
the pseudonymous student_id and the course (course-structure.md 4.1). Preferences and consent are global.
"""
from datetime import datetime

from sqlalchemy import Engine, delete, update
from sqlmodel import Session, col, select

from app.core.schemas import Evidence, KcState, Preferences
from app.storage.models import (
    CatalogMisconception,
    Consent,
    EvidenceLog,
    LearnerKcState,
    LearnerMisconception,
    LearnerPreference,
    LearnerTopicLevel,
    RequestLog,
    utcnow,
)

# one student's data in one course; preferences and consent are global and not part of it
COURSE_TABLES = (LearnerKcState, LearnerTopicLevel, EvidenceLog, LearnerMisconception)


class LearnerRepository:
    def __init__(self, engine: Engine, course_id: int | None = None) -> None:
        self.engine = engine
        self.course_id = course_id  # None: the YAML seed without a course row (offline simulations)

    def _mine(self, table, student_id: str):
        """The student's rows of `table` in this repository's course."""
        if self.course_id is None:
            return (table.student_id == student_id, col(table.course_id).is_(None))
        return (table.student_id == student_id, table.course_id == self.course_id)

    def _db(self) -> Session:
        return Session(self.engine, expire_on_commit=False)

    def _catalog_has(self, db: Session, code: str) -> bool:
        """The course's catalog still has misconception `code`. The row is locked (FOR SHARE) until the
        caller's commit, so an instructor's delete (which locks it FOR UPDATE and refuses while records refer
        to it) either sees the record this transaction writes or has already removed the row: a request that
        started before the delete never leaves a record of a deleted misconception. Without a course row
        (the YAML seed of offline simulations) there is no catalog to check."""
        if self.course_id is None:
            return True
        return db.exec(select(CatalogMisconception.id)
                       .where(CatalogMisconception.course_id == self.course_id,
                              CatalogMisconception.code == code)
                       .with_for_update(read=True)).first() is not None

    # ------------------------------------------------------------------ KC state
    def states(self, student_id: str, kc_ids: list[str]) -> dict[str, KcState]:
        """Stored states for the given KCs (KCs never observed are simply missing)."""
        with self._db() as db:
            rows = db.exec(select(LearnerKcState).where(*self._mine(LearnerKcState, student_id),
                                                        col(LearnerKcState.kc_id).in_(kc_ids))).all()
        return {r.kc_id: KcState(kc_id=r.kc_id, p_mastery=r.p_mastery, level=r.level, n_obs=r.n_obs,
                                 last_seen=r.last_seen) for r in rows}

    def save_state(self, student_id: str, state: KcState) -> None:
        with self._db() as db:
            row = db.exec(select(LearnerKcState).where(*self._mine(LearnerKcState, student_id),
                                                       LearnerKcState.kc_id == state.kc_id)).first()
            row = row or LearnerKcState(student_id=student_id, course_id=self.course_id, kc_id=state.kc_id,
                                        p_mastery=0, level="basic")
            row.p_mastery, row.level, row.n_obs, row.last_seen = (state.p_mastery, state.level, state.n_obs,
                                                                  state.last_seen)
            db.add(row)
            db.commit()

    # ------------------------------------------------------------------- evidence
    def log_evidence(self, student_id: str, ev: Evidence, weight: float = 1.0) -> datetime:
        row = EvidenceLog(student_id=student_id, course_id=self.course_id, kc_id=ev.kc_id, kind=ev.kind,
                          source=ev.source, item_id=ev.item_id, correct=ev.correct, signal=ev.signal,
                          misconception_id=ev.misconception_id, weight=weight)
        with self._db() as db:
            if row.misconception_id and not self._catalog_has(db, row.misconception_id):
                row.misconception_id = None  # deleted meanwhile: the evidence still counts for its KC
            db.add(row)
            db.commit()
        return row.created_at

    def evidence(self, student_id: str, kc_id: str | None = None) -> list[EvidenceLog]:
        """Evidence rows, oldest first."""
        stmt = select(EvidenceLog).where(*self._mine(EvidenceLog, student_id))
        if kc_id:
            stmt = stmt.where(EvidenceLog.kc_id == kc_id)
        with self._db() as db:
            return list(db.exec(stmt.order_by(col(EvidenceLog.id))).all())

    def answered_items(self, student_id: str) -> dict[str, datetime]:
        """item_id -> when it was last answered (UTC)."""
        out: dict[str, datetime] = {}
        for row in self.evidence(student_id):
            if row.item_id:
                out[row.item_id] = row.created_at
        return out

    # ---------------------------------------------------------------- topic level
    def topic_level(self, student_id: str, topic: str) -> str | None:
        with self._db() as db:
            row = db.exec(select(LearnerTopicLevel).where(*self._mine(LearnerTopicLevel, student_id),
                                                          LearnerTopicLevel.topic == topic)).first()
        return row.level if row else None

    def save_topic_level(self, student_id: str, topic: str, level: str) -> None:
        with self._db() as db:
            row = db.exec(select(LearnerTopicLevel).where(*self._mine(LearnerTopicLevel, student_id),
                                                          LearnerTopicLevel.topic == topic)).first()
            row = row or LearnerTopicLevel(student_id=student_id, course_id=self.course_id, topic=topic,
                                           level=level)
            row.level, row.updated_at = level, utcnow()
            db.add(row)
            db.commit()

    # ---------------------------------------------------------------- preferences
    def preference_row(self, student_id: str) -> LearnerPreference | None:
        with self._db() as db:
            stmt = select(LearnerPreference).where(LearnerPreference.student_id == student_id)
            return db.exec(stmt).first()

    def save_preferences(self, student_id: str, prefs: Preferences, implicit: dict, *,
                         changed: bool = True) -> None:
        """`changed`: the student chose or a preference changed. Only then does `updated_at` move, so a write
        of the implicit counters alone does not make older preferences look new (visibility window)."""
        with self._db() as db:
            row = db.exec(select(LearnerPreference).where(LearnerPreference.student_id == student_id)).first()
            row = row or LearnerPreference(student_id=student_id)
            row.sequencing, row.detail, row.source = prefs.sequencing, prefs.detail, prefs.source
            row.implicit = dict(implicit)
            if changed:
                row.updated_at = utcnow()
            db.add(row)
            db.commit()

    def instruction(self, student_id: str) -> str:
        """The student's own answer instruction (V15), or ""."""
        row = self.preference_row(student_id)
        return (row.instruction or "") if row is not None else ""

    def save_instruction(self, student_id: str, text: str) -> None:
        with self._db() as db:
            row = db.exec(select(LearnerPreference).where(LearnerPreference.student_id == student_id)).first()
            row = row or LearnerPreference(student_id=student_id)
            row.instruction = text  # not a preference change of the visibility window: updated_at stays
            db.add(row)
            db.commit()

    # ------------------------------------------------------------- misconceptions
    def misconceptions(self, student_id: str, statuses: tuple[str, ...] | None = None
                       ) -> list[LearnerMisconception]:
        """Tracked misconceptions, most recently updated first."""
        stmt = select(LearnerMisconception).where(*self._mine(LearnerMisconception, student_id))
        if statuses:
            stmt = stmt.where(col(LearnerMisconception.status).in_(statuses))
        with self._db() as db:
            rows = db.exec(stmt).all()
        return sorted(rows, key=lambda r: (r.updated_at, r.id), reverse=True)

    def misconception(self, student_id: str, misconception_id: str) -> LearnerMisconception | None:
        with self._db() as db:
            return db.exec(select(LearnerMisconception).where(
                *self._mine(LearnerMisconception, student_id),
                LearnerMisconception.misconception_id == misconception_id)).first()

    def save_misconception(self, row: LearnerMisconception) -> bool:
        """Store the student's record of a misconception; False (nothing stored) when the instructor deleted
        the misconception after the request had read the course content."""
        row.course_id, row.updated_at = self.course_id, utcnow()
        with self._db() as db:
            if not self._catalog_has(db, row.misconception_id):
                return False
            db.add(row)
            db.commit()
        return True

    # -------------------------------------------------------------------- consent
    def consent(self, student_id: str) -> bool | None:
        with self._db() as db:
            row = db.exec(select(Consent).where(Consent.student_id == student_id)).first()
        return row.given if row else None

    def set_consent(self, student_id: str, given: bool) -> None:
        with self._db() as db:
            row = db.exec(select(Consent).where(Consent.student_id == student_id)).first()
            row = row or Consent(student_id=student_id, given=given)
            row.given, row.updated_at = given, utcnow()
            db.add(row)
            db.commit()

    # ---------------------------------------------------------------------- reset
    def delete_course_data(self, student_id: str) -> None:
        """Forget what the student learned in this course; preferences and consent stay (4.4)."""
        with self._db() as db:
            for table in COURSE_TABLES:
                db.exec(delete(table).where(*self._mine(table, student_id)))
            db.commit()

    def reset(self, student_id: str) -> None:
        """API v1 "reset my profile": this course's data and the preferences; consent, the account and the
        student's own answer instruction (V15, not a learned preference) stay."""
        self.delete_course_data(student_id)
        with self._db() as db:
            row = db.exec(select(LearnerPreference).where(LearnerPreference.student_id == student_id)).first()
            if row is not None:
                for name in ("sequencing", "detail", "source"):
                    setattr(row, name, LearnerPreference.model_fields[name].default)
                row.implicit, row.updated_at = {}, utcnow()
                db.add(row)
                db.commit()

    def forget(self, student_id: str) -> None:
        """Consent withdrawn (it is global): the learning data of every course and the preferences."""
        with self._db() as db:
            for table in (*COURSE_TABLES, LearnerPreference):
                db.exec(delete(table).where(table.student_id == student_id))
            # the KC codes kept with the student's questions for the class insights (V22) need consent too
            db.exec(update(RequestLog).where(RequestLog.student_id == student_id).values(kc_ids=[]))
            db.commit()
