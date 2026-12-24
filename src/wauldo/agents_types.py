"""Typed response models for the Wauldo Agents + Tasks API.

These dataclasses mirror the JSON shapes returned by the server. The
SDK's :class:`AgentsClient` returns instances of these classes so callers
get IDE completion and type checking instead of raw ``Dict[str, Any]``.

Unknown fields on the wire are preserved in :attr:`_extra` so additions
on the server side don't break old SDK versions at parse time — the SDK
keeps working, new fields just aren't typed yet.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .task_errors import TaskErrorInfo
from .task_verification import (  # noqa: F401  (re-exported)
    ContractAttestation,
    HonestySignals,
    RaceCandidate,
    RaceResult,
    TaskClaim,
    TaskVerification,
)

# ── Enums (string values matching the server wire format) ────────────────


class Verdict(str):
    """Verification verdict returned on completed tasks.

    Values match the ``verdict`` field of the API's task verification.
    String subclass so comparisons with raw strings keep working.
    """

    SAFE = "SAFE"
    UNCERTAIN = "UNCERTAIN"
    PARTIAL = "PARTIAL"
    BLOCK = "BLOCK"
    CONFLICT = "CONFLICT"
    UNVERIFIED = "UNVERIFIED"
    #: The answer states nothing that can be checked: empty, only greetings,
    #: opinions or code, or a statement that the sources do not cover the question.
    INSUFFICIENT_CLAIMS = "INSUFFICIENT_CLAIMS"


class TaskStatus(str):
    """Task lifecycle status."""

    QUEUED = "queued"
    RUNNING = "running"
    PAUSED_FOR_APPROVAL = "paused_for_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


# ── Agents ───────────────────────────────────────────────────────────────


@dataclass
class Agent:
    """Deployed-agent record (``GET /v1/agents/:id``)."""

    id: str
    tenant_id: str
    name: str
    description: str
    wauldo_toml: str
    model_provider: str
    model_name: str
    created_at: int
    updated_at: int
    preset: Optional[str] = None
    #: The inline workflow given when the agent was created, as a JSON string.
    #: Once the agent has revisions, the active one is what runs.
    custom_preset_json: Optional[str] = None
    #: Highest revision number given so far; 0: the agent has no revision.
    head_rev: int = 0
    #: The revision the agent runs; 0 when it has none.
    active_rev: int = 0
    _extra: Dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Agent":
        known = {f.name for f in cls.__dataclass_fields__.values()} - {"_extra"}
        extra = {k: v for k, v in d.items() if k not in known}
        return cls(
            id=d["id"],
            tenant_id=d["tenant_id"],
            name=d["name"],
            description=d.get("description", ""),
            wauldo_toml=d["wauldo_toml"],
            model_provider=d.get("model_provider", ""),
            model_name=d.get("model_name", ""),
            created_at=d.get("created_at", 0),
            updated_at=d.get("updated_at", 0),
            preset=d.get("preset"),
            custom_preset_json=d.get("custom_preset_json"),
            head_rev=d.get("head_rev", 0),
            active_rev=d.get("active_rev", 0),
            _extra=extra,
        )


@dataclass
class AgentPagination:
    total: int
    limit: int
    offset: int


@dataclass
class AgentList:
    agents: List[Agent]
    pagination: AgentPagination

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "AgentList":
        return cls(
            agents=[Agent.from_dict(a) for a in d.get("agents", [])],
            pagination=AgentPagination(**d.get("pagination", {"total": 0, "limit": 0, "offset": 0})),
        )


@dataclass
class AgentRunResponse:
    """Return shape of ``POST /v1/agents/:id/runs``.

    ``task`` is filled only when the run was requested with ``wait_sec``:
    the task as it stood when the server answered — settled, with its
    result and verification, if the run finished within the wait.

    ``share_id`` and ``share_url`` are set when the run was requested with
    ``auto_share=True`` and a public link could be registered.
    """

    task_id: str
    agent_id: str
    status: str
    created_at: int
    task: Optional["Task"] = None
    share_id: Optional[str] = None
    share_url: Optional[str] = None

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "AgentRunResponse":
        task_raw = d.get("task")
        return cls(
            task_id=d["task_id"],
            agent_id=d.get("agent_id", ""),
            status=d.get("status", "queued"),
            created_at=d.get("created_at", 0),
            task=Task.from_dict(task_raw) if isinstance(task_raw, dict) else None,
            share_id=d.get("share_id"),
            share_url=d.get("share_url"),
        )


# ── Revisions ────────────────────────────────────────────────────────────


@dataclass
class AgentRevision:
    """Immutable snapshot of an agent's ``AgentContractV2`` payload.

    Each revision is content-addressed via ``sha256`` and identified by a
    monotone ``rev`` integer. Mirrors AWS ECS task-definition revisions.
    """

    rev: int
    sha256: str
    contract_json: str
    created_at: int
    message: Optional[str] = None
    created_by: Optional[str] = None

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "AgentRevision":
        return cls(
            rev=int(d["rev"]),
            sha256=d["sha256"],
            contract_json=d["contract_json"],
            created_at=int(d.get("created_at", 0)),
            message=d.get("message"),
            created_by=d.get("created_by"),
        )


@dataclass
class CreateRevisionResponse:
    rev: int
    sha256: str
    active_rev: int

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "CreateRevisionResponse":
        return cls(
            rev=int(d["rev"]),
            sha256=d["sha256"],
            active_rev=int(d.get("active_rev", 0)),
        )


@dataclass
class ShareResponse:
    """Result of publishing or fetching a public share link for a task.

    ``expires_at`` is epoch milliseconds: a share expires 30 days after it
    is published (``None`` would mean no expiry; no plan has that today).
    Once elapsed, the public ``GET /v1/runs/<share_id>`` returns 404. The shared
    run stays available for as long as its link is valid: until
    ``expires_at``, :meth:`AgentsClient.unshare_task`, or the task's deletion.
    """

    share_id: str
    url: str
    expires_at: Optional[int] = None

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "ShareResponse":
        exp = d.get("expires_at")
        return cls(
            share_id=d["share_id"],
            url=d["url"],
            expires_at=int(exp) if exp is not None else None,
        )


@dataclass
class HitlResponse:
    """Result of :meth:`AgentsClient.pause_task`, ``approve_task`` or
    ``reject_task``: the task's status before and after the transition."""

    task_id: str
    previous_status: str
    new_status: str

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "HitlResponse":
        return cls(
            task_id=d["task_id"],
            previous_status=TaskStatus(d.get("previous_status", "")),
            new_status=TaskStatus(d.get("new_status", "")),
        )


@dataclass
class ListRevisionsResponse:
    revisions: List[AgentRevision]
    active_rev: int
    head_rev: int
    count: int

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "ListRevisionsResponse":
        return cls(
            revisions=[AgentRevision.from_dict(r) for r in d.get("revisions", [])],
            active_rev=int(d.get("active_rev", 0)),
            head_rev=int(d.get("head_rev", 0)),
            count=int(d.get("count", 0)),
        )


# ── Tasks ────────────────────────────────────────────────────────────────


@dataclass
class TaskDecision:
    """A human decision taken on a task (:meth:`AgentsClient.pause_task`,
    ``approve_task``, ``reject_task``), with the reviewer's note if one was
    sent."""

    #: ``"pause"``, ``"approve"`` or ``"reject"``.
    action: str
    #: When the decision was applied (Unix seconds).
    at: int
    reason: Optional[str] = None

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "TaskDecision":
        return cls(action=d.get("action", ""), at=d.get("at", 0), reason=d.get("reason"))


@dataclass
class Task:
    """Full task record (``GET /v1/tasks/:id``)."""

    task_id: str
    tenant_id: str
    status: str
    prompt: str
    created_at: int
    updated_at: int
    preset: Optional[str] = None
    result: Optional[str] = None
    error: Optional[str] = None
    partial_result: Optional[str] = None
    verification: Optional[TaskVerification] = None
    journal: Optional[Dict[str, Any]] = None
    #: True when the run's stream withheld its output (injection detected):
    #: the stream's terminal event carries a marker in place of ``result``.
    output_withheld: bool = False
    #: Human decisions taken on the task, oldest first (empty when none).
    #: Only the 20 most recent are kept: past that, the oldest is dropped.
    decisions: List[TaskDecision] = field(default_factory=list)
    #: Id and public URL of the run's share, when it was published
    #: (``auto_share`` or :meth:`AgentsClient.share_task`).
    share_id: Optional[str] = None
    share_url: Optional[str] = None
    #: Outcome of a fact-check race, for runs that raced several models.
    race_result: Optional[RaceResult] = None
    _extra: Dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def is_done(self) -> bool:
        return self.status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED)

    @property
    def is_settled(self) -> bool:
        """Nothing will change until you act: done, or paused for approval."""
        return self.is_done or self.status == TaskStatus.PAUSED_FOR_APPROVAL

    @property
    def error_info(self) -> Optional[TaskErrorInfo]:
        """:attr:`error` split into its stable code and its message
        (:class:`TaskErrorInfo`); ``None`` when the task has no error."""
        return TaskErrorInfo.parse(self.error)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Task":
        known = {f.name for f in cls.__dataclass_fields__.values()} - {"_extra"}
        extra = {k: v for k, v in d.items() if k not in known}
        verif_raw = d.get("verification")
        race_raw = d.get("race_result")
        return cls(
            task_id=d.get("task_id", d.get("id", "")),
            tenant_id=d.get("tenant_id", ""),
            status=d.get("status", ""),
            prompt=d.get("prompt", ""),
            created_at=d.get("created_at", 0),
            updated_at=d.get("updated_at", 0),
            preset=d.get("preset"),
            result=d.get("result"),
            error=d.get("error"),
            partial_result=d.get("partial_result"),
            verification=TaskVerification.from_dict(verif_raw) if isinstance(verif_raw, dict) else None,
            journal=d.get("journal"),
            output_withheld=bool(d.get("output_withheld", False)),
            decisions=[
                TaskDecision.from_dict(x) for x in d.get("decisions") or [] if isinstance(x, dict)
            ],
            share_id=d.get("share_id"),
            share_url=d.get("share_url"),
            race_result=RaceResult.from_dict(race_raw) if isinstance(race_raw, dict) else None,
            _extra=extra,
        )


# ── SSE streaming ────────────────────────────────────────────────────────


#: State names of the stream's last event, one per terminal status.
TERMINAL_STATE_NAMES = frozenset({"TASK_COMPLETED", "TASK_FAILED", "TASK_CANCELLED"})
#: ``condition`` of the stream's last event: ``"terminal"`` when the run ends
#: on the stream, ``"Already finished"`` when it was over at subscription.
TERMINAL_CONDITIONS = frozenset({"terminal", "Already finished"})
#: ``state_name`` of the notice the server sends when the stream fell behind
#: the run. Not a workflow state and not terminal: the run goes on and the
#: terminal event still comes. ``validation_notes`` says how many transitions
#: were skipped; the ones after it are withheld (their ``condition`` says so)
#: up to the terminal event, and the task record (``get_task``) holds the
#: full run.
STREAM_LAGGED = "STREAM_LAGGED"


@dataclass
class StateTransition:
    """Single event yielded by ``GET /v1/tasks/:id/stream``.

    Each SSE ``data:`` line is a JSON-serialised StateTransition emitted
    when a workflow state completes. Iterate :meth:`AgentsClient.stream_task`
    to consume them in real time.
    """

    state_name: str
    condition: str
    raw_output: str
    timestamp: int
    success: bool
    retry_count: int
    duration_ms: int
    prompt_tokens: int
    completion_tokens: int
    repair_count: int
    cache_hit: bool
    to_state: Optional[str] = None
    validation_notes: List[str] = field(default_factory=list)
    #: The model that answered this state; ``None`` when no model was called.
    model: Optional[str] = None
    #: Temperature and seed the model was called with, when they were set.
    temperature: Optional[float] = None
    seed: Optional[int] = None
    #: The tool calls of this state, in order: each a dict with ``tool``,
    #: ``args``, ``success``, ``duration_ms``, ``args_truncated`` and, on a
    #: failure, ``error``. Empty when the state called no tool.
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)
    _extra: Dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def is_terminal(self) -> bool:
        """True for the stream's last event (``TASK_COMPLETED``, ``TASK_FAILED``,
        ``TASK_CANCELLED``): the run is over and :meth:`terminal_payload` holds
        its result, so there is nothing left to fetch. Exact names, not a
        prefix, and a terminal ``condition``: a workflow state may be called
        anything, ``TASK_COMPLETED`` included.
        """
        return (
            self.to_state is None
            and self.state_name in TERMINAL_STATE_NAMES
            and self.condition in TERMINAL_CONDITIONS
        )

    def terminal_payload(self) -> Optional[Dict[str, Any]]:
        """The terminal event's content: ``task_id``, ``status``, ``result``,
        ``error`` and ``verification`` (the same fields as ``GET /v1/tasks/:id``).
        ``None`` on an ordinary transition, or when the server withheld it.
        """
        if not self.is_terminal or not self.raw_output:
            return None
        try:
            payload = json.loads(self.raw_output)
        except json.JSONDecodeError:
            return None
        if not isinstance(payload, dict) or "task_id" not in payload or "status" not in payload:
            return None
        return payload

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "StateTransition":
        known = {f.name for f in cls.__dataclass_fields__.values()} - {"_extra"}
        extra = {k: v for k, v in d.items() if k not in known}
        return cls(
            state_name=d.get("state_name", ""),
            condition=d.get("condition", ""),
            raw_output=d.get("raw_output", ""),
            timestamp=int(d.get("timestamp", 0)),
            success=bool(d.get("success", False)),
            retry_count=int(d.get("retry_count", 0)),
            duration_ms=int(d.get("duration_ms", 0)),
            prompt_tokens=int(d.get("prompt_tokens", 0)),
            completion_tokens=int(d.get("completion_tokens", 0)),
            repair_count=int(d.get("repair_count", 0)),
            cache_hit=bool(d.get("cache_hit", False)),
            to_state=d.get("to_state"),
            validation_notes=list(d.get("validation_notes", [])),
            model=d.get("model"),
            temperature=d.get("temperature"),
            seed=d.get("seed"),
            tool_calls=list(d.get("tool_calls", [])),
            _extra=extra,
        )
