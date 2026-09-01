"""Task abstraction (audit B-2): in-process runner with keyed locks.

The interface stays identical between the local mode (ThreadPool) and a
future Redis/Celery adapter - callers submit keyed callables and poll job
status; they never know the transport.
"""

from app.tasks.runner import (
    Job,
    KeyedLock,
    TaskRunner,
    dispose_runner,
    get_runner,
)

__all__ = [
    "Job",
    "KeyedLock",
    "TaskRunner",
    "dispose_runner",
    "get_runner",
]
