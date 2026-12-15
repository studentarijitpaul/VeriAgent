"""Opt-in monitoring for a cooperating Python producer. Never runs submitted code."""

from collections.abc import Callable

from .contracts import encode, fingerprint, read_plan
from .plugins import require
from .workflow import check_inputs, checkpoint, restore, verify_task


class TrackedRun:
    """Track one execution attempt. A new attempt must recheck restored evidence.

    save is a trusted host callback receiving private checkpoint bytes after
    each recorded output. A failure in the callback interrupts the attempt.
    """

    def __init__(
        self,
        plan,
        *,
        approved: str,
        resume: bytes | None = None,
        save: Callable[[bytes], None] | None = None,
    ):
        self._plan = read_plan(encode(plan))
        require(fingerprint(self._plan) == approved, "Review and approve this contract first.")
        self._approved = approved
        self._inputs = {} if resume is None else restore(self._plan, resume)
        self._save = save
        self._state = "UNKNOWN"

    def __enter__(self):
        require(self._state == "UNKNOWN", "Start a new attempt to resume verification.")
        self._state = "RUNNING"
        return self

    def __exit__(self, kind, _exc, _traceback):
        self._state = (
            "COMPLETED" if kind is None and self._state == "RUNNING" else "INTERRUPTED"
        )

    def record(self, step: str, raw: bytes):
        require(self._state == "RUNNING", "Record outputs inside an active run.")
        try:
            updated = {**self._inputs, step: raw}
            check_inputs(self._plan, updated)
            if self._save:
                self._save(checkpoint(self._plan, updated))
            self._inputs = updated
        except Exception:
            self._state = "INTERRUPTED"
            raise

    def report(self):
        return verify_task(
            self._plan, self._inputs, approved=self._approved, execution=self._state
        )

    def snapshot(self):
        return checkpoint(self._plan, self._inputs)
