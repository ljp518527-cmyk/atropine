"""Thread-safe Server-Sent Events (SSE) Pub/Sub Broker."""
from __future__ import annotations

import json
import queue
import threading
from typing import Any, Dict, Iterator, List
from flask import Response


class SSEBroker:
    """Broadcasts JSON events to subscribed HTTP EventSource streams."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: Dict[str, List[queue.Queue]] = {}

    def publish(self, topic: str, event_name: str, data: Any) -> None:
        encoded = f"event: {event_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
        with self._lock:
            queues = list(self._subscribers.get(topic, []))
        for q in queues:
            try:
                q.put_nowait(encoded)
            except queue.Full:
                try:
                    q.get_nowait()
                    q.put_nowait(encoded)
                except Exception:
                    pass

    def subscribe(self, topic: str, initial_event: tuple[str, Any] | None = None) -> Iterator[str]:
        q: queue.Queue = queue.Queue(maxsize=64)
        with self._lock:
            self._subscribers.setdefault(topic, []).append(q)
        try:
            if initial_event is not None:
                ev_name, payload = initial_event
                yield f"event: {ev_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
            while True:
                try:
                    msg = q.get(timeout=15.0)
                    yield msg
                except queue.Empty:
                    yield ": keepalive\n\n"
        finally:
            with self._lock:
                subs = self._subscribers.get(topic, [])
                if q in subs:
                    subs.remove(q)

    def stream_response(self, topic: str, initial_event: tuple[str, Any] | None = None) -> Response:
        return Response(
            self.subscribe(topic, initial_event=initial_event),
            mimetype="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            },
        )


sse_broker = SSEBroker()
