"""Freeze ``_now`` in every split backup module; each module binds its own ``_now`` name."""
import contextlib
from unittest import mock

# Modules that bind ``_now`` at module level, apart from its definition in ``cloud.backup_shared``.
# tests/test_backup_split.py checks this list against the sources; add a line per new module.
BACKUP_NOW_MODULES = (
    "cloud.backup_service",
    "cloud.backup_retention",
    "cloud.backup_run_engine",
    "cloud.backup_due_runs",
    "cloud.backup_restore",
    "cloud.backup_rehearsal",
)


def patch_backup_now(**kwargs):
    """Patch ``_now`` in every backup module that binds it; use as a context manager."""
    stack = contextlib.ExitStack()
    for name in BACKUP_NOW_MODULES:
        stack.enter_context(mock.patch(name + "._now", **kwargs))
    return stack
