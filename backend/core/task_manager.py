"""Background task manager for long-running Benchmark & Performance experiments."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import threading
import time
from typing import Any, Callable, Dict, List, Optional
from backend.core.sse_broker import sse_broker


@dataclass
class TaskContext:
    task_id: str
    task_type: str  # "benchmark" | "performance" | "model_pull"
    title: str
    model_name: str
    status: str = "queued"  # queued | running | paused | completed | failed | cancelled
    completed_steps: int = 0
    total_steps: int = 0
    current_step_label: str = ""
    current_tps: Optional[float] = None
    current_ttft_ms: Optional[float] = None
    estimated_remaining_seconds: Optional[float] = None
    is_eta_estimated: bool = True
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).astimezone().isoformat())
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    error_message: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    _resume_event: threading.Event = field(default_factory=threading.Event, repr=False)
    _cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)

    def __post_init__(self) -> None:
        self._resume_event.set()

    def check_control_point(self) -> bool:
        """Called inside worker loops. Blocks while paused; returns False if cancelled."""
        while not self._resume_event.is_set():
            if self._cancel_event.is_set():
                return False
            time.sleep(0.2)
        return not self._cancel_event.is_set()

    @property
    def is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def to_dict(self) -> Dict[str, Any]:
        pct = round(self.completed_steps / self.total_steps * 100, 1) if self.total_steps > 0 else 0.0
        return {
            "task_id": self.task_id,
            "task_type": self.task_type,
            "title": self.title,
            "model_name": self.model_name,
            "status": self.status,
            "completed_steps": self.completed_steps,
            "total_steps": self.total_steps,
            "progress_percent": pct,
            "current_step_label": self.current_step_label,
            "current_tps": self.current_tps,
            "current_ttft_ms": self.current_ttft_ms,
            "estimated_remaining_seconds": self.estimated_remaining_seconds,
            "is_eta_estimated": self.is_eta_estimated,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "error_message": self.error_message,
            "metadata": self.metadata,
        }


class BackgroundTaskManager:
    """Executes benchmark/performance tasks sequentially on a daemon worker so UI navigation never aborts runs."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._tasks: Dict[str, TaskContext] = {}
        self._order: List[str] = []
        self._queue: List[tuple[TaskContext, Callable[[TaskContext], None]]] = []
        self._cond = threading.Condition(self._lock)
        self._worker = threading.Thread(target=self._run_loop, name="atropine-task-worker", daemon=True)
        self._worker.start()

    def submit(
        self,
        task_id: str,
        task_type: str,
        title: str,
        model_name: str,
        total_steps: int,
        fn: Callable[[TaskContext], None],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> TaskContext:
        ctx = TaskContext(
            task_id=task_id,
            task_type=task_type,
            title=title,
            model_name=model_name,
            total_steps=total_steps,
            metadata=metadata or {},
        )
        with self._cond:
            self._tasks[task_id] = ctx
            self._order.append(task_id)
            self._queue.append((ctx, fn))
            self._cond.notify_all()
        self.broadcast(ctx)
        return ctx

    def broadcast(self, ctx: TaskContext) -> None:
        payload = ctx.to_dict()
        sse_broker.publish("tasks", "task_update", payload)
        sse_broker.publish(f"task:{ctx.task_id}", "task_update", payload)

    def get(self, task_id: str) -> Optional[TaskContext]:
        with self._lock:
            return self._tasks.get(task_id)

    def list_tasks(self, limit: int = 30) -> List[Dict[str, Any]]:
        with self._lock:
            ids = list(reversed(self._order))[:limit]
            return [self._tasks[i].to_dict() for i in ids if i in self._tasks]

    def active_task(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            for tid in reversed(self._order):
                t = self._tasks[tid]
                if t.status in ("running", "paused", "queued"):
                    return t.to_dict()
        return None

    def control(self, task_id: str, action: str) -> Optional[TaskContext]:
        with self._cond:
            ctx = self._tasks.get(task_id)
            if not ctx:
                return None
            if action == "pause" and ctx.status == "running":
                ctx._resume_event.clear()
                ctx.status = "paused"
            elif action == "resume" and ctx.status == "paused":
                ctx.status = "running"
                ctx._resume_event.set()
            elif action == "cancel" and ctx.status in ("queued", "running", "paused"):
                ctx._cancel_event.set()
                ctx._resume_event.set()
                if ctx.status == "queued":
                    ctx.status = "cancelled"
                    ctx.finished_at = datetime.now(timezone.utc).astimezone().isoformat()
                    self._queue = [(c, f) for (c, f) in self._queue if c.task_id != task_id]
        self.broadcast(ctx)
        return ctx

    def _run_loop(self) -> None:
        while True:
            with self._cond:
                while not self._queue:
                    self._cond.wait()
                ctx, fn = self._queue.pop(0)
                if ctx.is_cancelled:
                    ctx.status = "cancelled"
                    ctx.finished_at = datetime.now(timezone.utc).astimezone().isoformat()
                    self.broadcast(ctx)
                    continue
                ctx.status = "running"
                ctx.started_at = datetime.now(timezone.utc).astimezone().isoformat()
            self.broadcast(ctx)
            try:
                fn(ctx)
                with self._lock:
                    if ctx.is_cancelled:
                        ctx.status = "cancelled"
                    elif ctx.status not in ("failed", "cancelled"):
                        ctx.status = "completed"
                    ctx.finished_at = datetime.now(timezone.utc).astimezone().isoformat()
            except Exception as exc:
                with self._lock:
                    ctx.status = "cancelled" if ctx.is_cancelled else "failed"
                    ctx.error_message = str(exc)
                    ctx.finished_at = datetime.now(timezone.utc).astimezone().isoformat()
            self.broadcast(ctx)


task_manager = BackgroundTaskManager()
