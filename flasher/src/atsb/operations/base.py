"""Operation model: prepare() runs every check and changes nothing; run() executes the plan.

prepared -> running -> one final outcome:
  verified     everything was written, and the stagebox confirmed every block
  needs_check  the firmware was written and confirmed, but only a restart can prove it works
  failed       no component was completed
  cancelled    stopped before any change
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable

from ..core.errors import ManagerError

log = logging.getLogger(__name__)


class Outcome(str, Enum):
    VERIFIED = "verified"
    NEEDS_CHECK = "needs_check"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @property
    def word(self) -> str:
        """For the log and the command line. "verified" would promise too much: the stagebox confirmed every block, and only a
        backend that can read the memory looks at it again."""
        return "written" if self in (Outcome.VERIFIED, Outcome.NEEDS_CHECK) else self.value


@dataclass(frozen=True)
class Check:
    title: str
    status: str            # ok | warning | blocked
    detail: str = ""


@dataclass(frozen=True)
class Acknowledgement:
    id: str
    text: str


@dataclass
class Plan:
    title: str
    checks: list[Check] = field(default_factory=list)
    summary: list[tuple[str, str]] = field(default_factory=list)
    acknowledgements: list[Acknowledgement] = field(default_factory=list)
    error: ManagerError | None = None      # first blocking problem

    @property
    def ready(self) -> bool:
        return self.error is None

    def ok(self, title: str, detail: str = "") -> None:
        self.checks.append(Check(title, "ok", detail))

    def warn(self, title: str, detail: str) -> None:
        self.checks.append(Check(title, "warning", detail))

    def block(self, title: str, error: ManagerError) -> None:
        self.checks.append(Check(title, "blocked", error.title))
        self.error = self.error or error


@dataclass(frozen=True)
class Event:
    stage: str             # short description of the current operation
    done: int = 0
    total: int = 0         # 0: not measurable
    critical: bool = False # must not be interrupted


@dataclass
class Component:
    name: str
    outcome: Outcome
    detail: str
    error: ManagerError | None = None


@dataclass
class Result:
    operation: str
    outcome: Outcome
    headline: str
    components: list[Component]
    next_steps: list[str] = field(default_factory=list)
    device_key: str | None = None      # set when a start-up confirmation is expected
    retry: str | None = None           # id of the operation to try again

    def as_dict(self) -> dict:
        return {"operation": self.operation, "outcome": self.outcome.value, "headline": self.headline,
                "components": [{"name": c.name, "outcome": c.outcome.value, "detail": c.detail,
                                "error": c.error.as_dict() if c.error else None} for c in self.components],
                "next_steps": self.next_steps, "retry": self.retry}


def failure(result: Result | None, error: ManagerError | None) -> ManagerError | None:
    """Why a run did not complete, None if everything was written. Its `modified` says whether the write began. `error`: what
    run() raised instead of a result."""
    error = error or next((c.error for c in result.components if c.error), None)
    if error is None and result.outcome not in (Outcome.VERIFIED, Outcome.NEEDS_CHECK):     # a success is said, never assumed
        return ManagerError("INTERNAL", f"{result.operation}: {result.outcome.value} without an error")
    return error


class Job:
    """What an operation receives while it runs."""

    def __init__(self, notify: Callable[[Event], None] = lambda e: None):
        self._notify = notify
        self._cancel = threading.Event()
        self._critical = False
        self._guard = threading.Lock()

    def cancel(self) -> bool:
        """Ask to stop. Refused once a critical step has started."""
        with self._guard:
            if self._critical:
                return False
            self._cancel.set()
            return True

    def step(self, stage: str, done: int = 0, total: int = 0, critical: bool = False) -> None:
        with self._guard:
            if critical and not self._critical:
                if self._cancel.is_set():
                    raise ManagerError("CANCELLED")
                log.info("critical step: %s", stage)
            elif not critical and self._cancel.is_set():
                raise ManagerError("CANCELLED")
            self._critical = critical
        if done == 0:
            log.info("step: %s", stage)
        self._notify(Event(stage, done, total, critical))


class Operation:
    id = ""
    title = ""
    updates_controller = False       # after prepare(): the original controller firmware is written too

    def __init__(self, services):
        self.s = services
        self.phase = "new"
        self.plan: Plan | None = None

    def prepare(self) -> Plan:
        if self.phase == "running":
            raise ManagerError("OPERATION_IN_PROGRESS")
        log.info("=== %s: checks", self.id)
        plan = Plan(self.title)
        self._prepare(plan)
        for c in plan.checks:
            log.info("check [%s] %s: %s", c.status, c.title, c.detail)
        if plan.error:
            log.warning("blocked: %s", plan.error)
        self.plan, self.phase = plan, "prepared"
        return plan

    def run(self, job: Job | None = None, acknowledged: set[str] = frozenset()) -> Result:
        if self.phase != "prepared":
            raise ManagerError("INTERNAL", f"run() in phase {self.phase}", modified="Nothing was modified.")
        if self.plan.error:
            raise self.plan.error
        if not self.s.terms_accepted:               # here, so that no page and no command can leave it out
            raise ManagerError("TERMS_NOT_ACCEPTED")
        missing = {a.id for a in self.plan.acknowledgements} - set(acknowledged)
        if missing:
            raise ManagerError("ACKNOWLEDGEMENT_MISSING", ", ".join(sorted(missing)))
        self.phase = "running"
        log.info("=== %s: start", self.id)
        try:
            with self.s.lock(), self.s.keep_awake():
                result = self._run(job or Job())
        except ManagerError as e:
            result = self._refused(e)
        finally:
            self.phase = "done"
        log.info("=== %s: %s (%s)", self.id, result.outcome.word, result.headline)
        for c in result.components:
            log.info("component %s: %s %s %s", c.name, c.outcome.word, c.detail, c.error or "")
        return result

    def _refused(self, e: ManagerError) -> Result:
        outcome = Outcome.CANCELLED if e.code == "CANCELLED" else Outcome.FAILED
        return Result(self.id, outcome, e.title, [Component(self.title, outcome, e.what, e)], [e.next_steps])

    def _prepare(self, plan: Plan) -> None:
        raise NotImplementedError

    def _run(self, job: Job) -> Result:
        raise NotImplementedError
