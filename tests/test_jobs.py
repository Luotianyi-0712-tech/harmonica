"""Job manager tests (no real OMR/audio models)."""
import time

from backend.jobs import JobManager


def _wait(jm, job, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        j = jm.get(job.id)
        if j and j.status in ("succeeded", "failed", "cancelled"):
            return j
        time.sleep(0.01)
    return jm.get(job.id)


def test_job_succeeds():
    jm = JobManager(max_workers=1, ttl_seconds=10, queue_limit=4)

    def fn(job):
        job.update(stage="work", progress=0.5, message="half")
        return {"value": 7}

    job = jm.submit("test", fn)
    done = _wait(jm, job)
    assert done.status == "succeeded"
    assert done.result == {"value": 7}
    assert done.to_dict()["progress"] == 1.0


def test_job_failure_shape():
    jm = JobManager(max_workers=1, ttl_seconds=10)

    def fn(job):
        raise RuntimeError("boom")

    job = jm.submit("test", fn)
    done = _wait(jm, job)
    assert done.status == "failed"
    assert done.error["code"] == "ERR_INTERNAL"
    assert "boom" in done.error["detail"]


def test_job_cancel_running():
    jm = JobManager(max_workers=1, ttl_seconds=10)

    def fn(job):
        for _ in range(200):
            if job.cancelled:
                return {"stopped": True}
            time.sleep(0.01)
        return {"stopped": False}

    job = jm.submit("test", fn)
    time.sleep(0.05)
    assert jm.cancel(job.id)
    done = _wait(jm, job)
    assert done.status == "cancelled"


def test_job_expiry():
    jm = JobManager(max_workers=1, ttl_seconds=10)

    def fn(job):
        return {"ok": True}

    job = jm.submit("test", fn)
    done = _wait(jm, job)
    assert done is not None
    done.expires_at = time.time() - 1
    assert jm.get(job.id) is None
