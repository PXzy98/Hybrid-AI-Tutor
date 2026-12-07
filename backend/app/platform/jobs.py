"""Background jobs (api-v2.md 3.4 `GET /courses/{course_id}/jobs/{job_id}`; task Z12).

A job is a row in `job`. The api enqueues it; the worker (`app.worker`) claims queued jobs one at a time
(`FOR UPDATE SKIP LOCKED`, so several workers never take the same job) and runs the handler registered for
its `kind`. A handler gets the services and the job; it may report progress. An exception marks the job
failed with a short English message (the exception type and its first line, never course or student text
beyond what the handler put in it).

Handlers register with `@handler("<kind>")` in their own module, listed in HANDLER_MODULES. A handler that
may run twice without harm (`replayable=True`) is run again after a worker restart cut it (Q6).
"""
import asyncio
import inspect
import logging
import threading
from collections.abc import Callable
from datetime import timedelta

from sqlalchemy import bindparam, text
from sqlmodel import Session, select

from app.storage.models import Job, ProcessStatus, utcnow

log = logging.getLogger("app.jobs")

HANDLERS: dict[str, Callable] = {}
_LOOPS = threading.local()


def _run_async(coro) -> None:
    """Run an async handler on one event loop per thread, kept between jobs. A new loop per job
    (`asyncio.run`) left the model clients of the previous job behind; when the garbage collector closed them,
    their `aclose` ran on the next job's loop against connections of a closed one and logged "Task exception
    was never retrieved ... Event loop is closed" (ACC m-16). The clients are cached per loop, so they now
    stay valid from job to job."""
    loop = getattr(_LOOPS, "loop", None)
    if loop is None or loop.is_closed():
        loop = _LOOPS.loop = asyncio.new_event_loop()
    loop.run_until_complete(coro)
# kinds whose handler may run a second time after a restart cut it, for example after it saved its result
# but before the job was marked done: a rebuild reads the files as they are, a draft saves only while it is
# still generating. Others (a quiz draft appends questions) fail instead and the instructor starts them again.
REPLAYABLE: set[str] = set()
# imported before a job runs, so their handlers are known
HANDLER_MODULES = ("app.instructor_ai.draft_jobs", "app.instructor_ai.eval", "app.instructor_ai.quiz_drafts",
                   "app.rag.index_jobs")
STALE_AFTER = timedelta(hours=6)  # a running job without an end after this is failed (a worker was stopped)
REQUEUED = "requeued: the worker restarted while it ran"  # marks the one second chance of an interrupted job
RESTARTED = "interrupted twice by a worker restart"
INTERRUPTED = "interrupted by a worker restart; start it again"


def handler(kind: str, *, replayable: bool = False):
    def register(fn: Callable) -> Callable:
        HANDLERS[kind] = fn
        if replayable:
            REPLAYABLE.add(kind)
        return fn

    return register


def enqueue(engine, kind: str, *, course_id: int | None = None, ref_id: int | None = None,
            created_by: int | None = None) -> Job:
    with Session(engine, expire_on_commit=False) as db:
        job = Job(kind=kind, course_id=course_id, ref_id=ref_id, created_by=created_by)
        db.add(job)
        db.commit()
        return job


def get(engine, job_id: int, course_id: int) -> Job | None:
    with Session(engine) as db:
        job = db.get(Job, job_id)
        return job if job is not None and job.course_id == course_id else None


def set_progress(engine, job_id: int, percent: int) -> None:
    with Session(engine) as db:
        job = db.get(Job, job_id)
        if job is not None:
            job.progress = max(0, min(100, int(percent)))
            db.add(job)
            db.commit()


def _claim(engine) -> int | None:
    with Session(engine) as db:
        row = db.exec(text(
            "UPDATE job SET status = 'running', started_at = now() WHERE id = ("
            " SELECT id FROM job WHERE status = 'queued' ORDER BY id FOR UPDATE SKIP LOCKED LIMIT 1)"
            " RETURNING id")).first()
        db.commit()
        return row[0] if row else None


def _finish(engine, job_id: int, error: str | None) -> None:
    with Session(engine) as db:
        job = db.get(Job, job_id)
        job.status, job.error, job.finished_at = ("failed" if error else "done"), error, utcnow()
        if not error:
            job.progress = 100
        db.add(job)
        db.commit()


def _message(e: Exception) -> str:
    from app.llm.base import LLMError

    first = (str(e).splitlines() or [""])[0]
    if isinstance(e, LLMError) or getattr(e, "for_instructor", False):  # written for the instructor
        return first[:300]
    return f"{type(e).__name__}: {first}"[:300]


def _load_handlers() -> None:
    import importlib

    for name in HANDLER_MODULES:
        importlib.import_module(name)


def run_one(services) -> bool:
    """Claim and run one queued job. Returns False when there was none."""
    _load_handlers()
    job_id = _claim(services.engine)
    if job_id is None:
        return False
    with Session(services.engine, expire_on_commit=False) as db:
        job = db.get(Job, job_id)
    fn = HANDLERS.get(job.kind)
    try:
        if fn is None:
            raise LookupError(f"no handler for job kind {job.kind!r}")
        result = fn(services, job)
        if inspect.isawaitable(result):
            _run_async(result)
        _finish(services.engine, job_id, None)
    except Exception as e:  # noqa: BLE001 - a failed job is reported, the worker keeps running
        log.warning("job %s (%s) failed: %s", job_id, job.kind, type(e).__name__)
        _finish(services.engine, job_id, _message(e))
    return True


def run_pending(services, limit: int = 1000) -> int:
    """Run queued jobs until none is left (tests, scripts). Returns how many ran."""
    n = 0
    while n < limit and run_one(services):
        n += 1
    return n


def recover_interrupted(engine, process_id: str, live_seconds: float) -> int:
    """Jobs left `running` by a worker that stopped (a restart, a crash), found as soon as the calling worker,
    idle between jobs, is the only live one: no other worker's heartbeat is newer than `live_seconds`. A job
    of a replayable kind is queued again once; a job interrupted a second time fails, as it may be what stops
    the worker; a job of another kind fails at once, since it may have saved part of its result. With several
    live workers a running job may be theirs, so only `fail_stale` applies (Q6: a rebuild cut by a restart
    showed "Rebuilding" for six hours). Returns how many jobs changed."""
    _load_handlers()
    since = utcnow() - timedelta(seconds=live_seconds)
    with Session(engine) as db:
        other = db.exec(select(ProcessStatus.process_id).where(
            ProcessStatus.kind == "worker", ProcessStatus.process_id != process_id,
            ProcessStatus.last_seen >= since)).first()
        if other is not None:
            return 0
        failed = db.exec(text("UPDATE job SET status = 'failed', error = :e, finished_at = now()"
                              " WHERE status = 'running' AND error = :r RETURNING id")
                         .bindparams(e=RESTARTED, r=REQUEUED)).all()
        queued = db.exec(text("UPDATE job SET status = 'queued', started_at = NULL, progress = 0, error = :r"
                              " WHERE status = 'running' AND kind IN :kinds RETURNING id")
                         .bindparams(bindparam("kinds", expanding=True))
                         .bindparams(r=REQUEUED, kinds=sorted(REPLAYABLE))).all()
        failed += db.exec(text("UPDATE job SET status = 'failed', error = :e, finished_at = now()"
                               " WHERE status = 'running' RETURNING id").bindparams(e=INTERRUPTED)).all()
        db.commit()
    if failed or queued:
        log.warning("jobs left running by a stopped worker: %d queued again, %d failed",
                    len(queued), len(failed))
    return len(failed) + len(queued)


def fail_stale(engine) -> int:
    """Running jobs that never ended (their worker was stopped) become failed. Returns how many."""
    with Session(engine) as db:
        rows = db.exec(text("UPDATE job SET status = 'failed', error = 'interrupted: the worker stopped',"
                            " finished_at = now() WHERE status = 'running' AND started_at < :t RETURNING id")
                       .bindparams(t=utcnow() - STALE_AFTER)).all()
        db.commit()
        return len(rows)
