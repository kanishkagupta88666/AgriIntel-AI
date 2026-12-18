"""Short-lived, session-scoped status for in-flight questions. No prompts or model text."""
import threading
import time
from contextvars import ContextVar

current = ContextVar("activity", default=None)
STAGES = {
    "route": "Agent routing complete",
    "query_agent": "Query agent · retrieving commercial data",
    "forecast": "Query agent · checking forecast and risk",
    "context_agent": "Research agent · searching public documents",
    "recommendation_agent": "Recommendation agent · evaluating actions",
    "answer": "Preparing the response",
    "validate": "Checking evidence and citations",
}


class Activity:
    def __init__(self):
        self.start = time.monotonic()
        self.stop = threading.Event()
        self.stages = []
        self.lock = threading.Lock()
        self.add("Request received")

    def elapsed(self):
        return time.monotonic() - self.start

    def add(self, label):
        with self.lock:
            if not self.stages or self.stages[-1]["label"] != label:
                self.stages.append({"label": label, "elapsed_ms": round(self.elapsed() * 1000)})

    def event(self, message):
        # The provider callback may include user text or partial model output. Never forward it.
        label = STAGES.get(message.split(" · ", 1)[0])
        if label:
            self.add(label)

    def snapshot(self, status="running"):
        with self.lock:
            return {"status": status, "stages": list(self.stages)}


def mark(label):
    activity = current.get()
    if activity:
        activity.add(label)
