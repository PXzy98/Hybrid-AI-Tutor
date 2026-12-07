"""Q6: jobs a stopped worker left running are queued again once, when the calling worker is the only live
one and the job may run twice; other jobs fail."""
from datetime import timedelta

from sqlmodel import Session

from app.platform import jobs
from app.storage.models import Job, ProcessStatus, utcnow

ME = "worker-me"


REPLAY = "q6.replayable"


def _running(engine, error: str | None = None, kind: str = REPLAY) -> int:
    with Session(engine) as db:
        job = Job(kind=kind, status="running", started_at=utcnow(), progress=40, error=error)
        db.add(job)
        db.commit()
        return job.id


def _job(engine, job_id: int) -> Job:
    with Session(engine) as db:
        return db.get(Job, job_id)


def _worker(engine, process_id: str, seconds_ago: float) -> None:
    with Session(engine) as db:
        db.add(ProcessStatus(process_id=process_id, kind="worker",
                             last_seen=utcnow() - timedelta(seconds=seconds_ago)))
        db.commit()


def test_a_job_interrupted_by_a_restart_runs_again_once(make_client):
    with make_client() as client:
        services = client.app.state.services
        engine = services.engine
        _worker(engine, "worker-before-the-restart", seconds_ago=120)  # its heartbeat stopped
        _worker(engine, ME, seconds_ago=0)
        cut = _running(engine)
        ran = []
        jobs.handler(REPLAY, replayable=True)(lambda services, job: ran.append(job.id))
        try:
            assert jobs.recover_interrupted(engine, ME, live_seconds=15) == 1
            row = _job(engine, cut)
            assert (row.status, row.started_at, row.progress) == ("queued", None, 0)
            jobs.run_pending(services)
        finally:
            del jobs.HANDLERS[REPLAY]
            jobs.REPLAYABLE.discard(REPLAY)
        assert ran == [cut]
        row = _job(engine, cut)
        assert (row.status, row.error) == ("done", None)


def test_a_job_interrupted_twice_fails(make_client):
    with make_client() as client:
        engine = client.app.state.services.engine
        again = _running(engine, error=jobs.REQUEUED)
        assert jobs.recover_interrupted(engine, ME, live_seconds=15) == 1
        row = _job(engine, again)
        assert row.status == "failed" and row.error == jobs.RESTARTED and row.finished_at is not None


def test_another_live_worker_keeps_its_running_jobs(make_client):
    with make_client() as client:
        engine = client.app.state.services.engine
        _worker(engine, "worker-other", seconds_ago=3)
        theirs = _running(engine)
        assert jobs.recover_interrupted(engine, ME, live_seconds=15) == 0
        assert _job(engine, theirs).status == "running"


def test_a_job_that_may_not_run_twice_fails_instead(make_client):
    """A quiz draft appends its questions: run again after it saved them, it would add them twice."""
    with make_client() as client:
        engine = client.app.state.services.engine
        cut = _running(engine, kind="quiz.draft")
        assert jobs.recover_interrupted(engine, ME, live_seconds=15) == 1
        row = _job(engine, cut)
        assert row.status == "failed" and row.error == jobs.INTERRUPTED and row.finished_at is not None


def test_the_rebuild_and_the_tier1_draft_are_replayable():
    jobs._load_handlers()
    assert {"index.rebuild", "ai_draft.generate"} <= jobs.REPLAYABLE
    assert "quiz.draft" not in jobs.REPLAYABLE


def test_async_jobs_share_one_event_loop_per_worker_thread(make_client):
    """ACC m-16: each async job ran on a new loop (`asyncio.run`); the model clients cached for the previous
    loop were later closed on the next one ("Event loop is closed"). Jobs of one thread now share a loop."""
    import asyncio

    loops: list[int] = []

    @jobs.handler("acc.loop")
    async def _record(services, job):
        loops.append(id(asyncio.get_running_loop()))

    try:
        with make_client() as client:
            services = client.app.state.services
            for _ in range(2):
                jobs.enqueue(services.engine, "acc.loop")
            assert jobs.run_pending(services) == 2
    finally:
        jobs.HANDLERS.pop("acc.loop", None)
    assert len(loops) == 2 and loops[0] == loops[1]
