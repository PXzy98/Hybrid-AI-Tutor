"""Q6: jobs a stopped worker left running are queued again once, when the calling worker is the only live
one."""
from datetime import timedelta

from sqlmodel import Session

from app.platform import jobs
from app.storage.models import Job, ProcessStatus, utcnow

ME = "worker-me"


def _running(engine, error: str | None = None) -> int:
    with Session(engine) as db:
        job = Job(kind="q6.test", status="running", started_at=utcnow(), progress=40, error=error)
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
        assert jobs.recover_interrupted(engine, ME, live_seconds=15) == 1
        row = _job(engine, cut)
        assert (row.status, row.started_at, row.progress) == ("queued", None, 0)
        ran = []
        jobs.HANDLERS["q6.test"] = lambda services, job: ran.append(job.id)
        try:
            jobs.run_pending(services)
        finally:
            del jobs.HANDLERS["q6.test"]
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
