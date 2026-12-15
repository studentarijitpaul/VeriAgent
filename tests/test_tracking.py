import pytest

from veriagent.contracts import compile_prompt, fingerprint
from veriagent.plugins import Invalid
from veriagent.tracking import TrackedRun

PLAN = compile_prompt('Include "v2"\nExpect /status = 200')
KEY = fingerprint(PLAN)


def test_live_failure_checkpoint_and_recovery():
    saved = []
    run = TrackedRun(PLAN, approved=KEY, save=saved.append)
    with pytest.raises(TimeoutError), run:
        run.record("text", b"v2")
        assert run.report()["execution_status"] == "RUNNING"
        raise TimeoutError
    assert run.report()["execution_status"] == "INTERRUPTED"
    assert run.report()["missing_steps"] == ["json"]
    assert saved == [run.snapshot()]
    with TrackedRun(PLAN, approved=KEY, resume=saved[-1]) as retry:
        retry.record("json", b'{"status":200}')
        assert retry.report()["verdict"] == "INCONCLUSIVE"
    assert retry.report()["verdict"] == "PASS"
    with pytest.raises(Invalid):
        retry.record("json", b"{}")


def test_checkpoint_failure_cannot_pass():
    def unavailable(_snapshot):
        raise OSError("No space")

    with TrackedRun(PLAN, approved=KEY, save=unavailable) as run, pytest.raises(OSError):
        run.record("text", b"v2")
    assert run.report()["execution_status"] == "INTERRUPTED"
    assert run.report()["passed_steps"] == 0


def test_error_after_all_outputs():
    job = TrackedRun(PLAN, approved=KEY)
    with pytest.raises(RuntimeError), job:
        job.record("text", b"v2")
        job.record("json", b'{"status":200}')
        raise RuntimeError
    assert job.report()["verdict"] == "INCONCLUSIVE"
    assert job.report()["execution_status"] == "INTERRUPTED"
