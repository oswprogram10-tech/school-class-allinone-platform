"""Patch helper for module-level names of the split game service.

GameService methods live in several modules (cloud/game_service.py and its split mixin modules).
Each reads module-level names from its own module globals, so a test that replaces such a name
has to replace it in every game service module that binds it.
"""
import contextlib
import importlib
from unittest import mock

GAME_SERVICE_MODULES = (
    "cloud.game_service",
    "cloud.game_service_shared",
    "cloud.game_service_status",
    "cloud.game_service_report",
    "cloud.game_service_rooms",
    "cloud.game_service_sdk",
    "cloud.game_service_packages",
    "cloud.game_service_shares",
    "cloud.game_service_submissions",
    "cloud.game_service_installs",
)


class _GameGlobalPatch:
    """One mock.patch per game service module that binds the name, started and stopped together."""

    def __init__(self, name, *args, **kwargs):
        self._patchers = []
        for module_name in GAME_SERVICE_MODULES:
            module = importlib.import_module(module_name)
            if hasattr(module, name):
                self._patchers.append(mock.patch(module_name + "." + name, *args, **kwargs))
        if not self._patchers:
            raise AttributeError("no game service module binds %r" % (name,))
        self._stack = None

    def start(self):
        """Apply every patch; returns the value patched into cloud.game_service (like mock's start)."""
        stack = contextlib.ExitStack()
        try:
            values = [stack.enter_context(patcher) for patcher in self._patchers]
        except BaseException:
            stack.close()
            raise
        self._stack = stack
        return values[0] if values else None

    def stop(self):
        """Undo the patches if they are applied; calling it again does nothing."""
        stack, self._stack = self._stack, None
        if stack is not None:
            stack.close()

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc_info):
        self.stop()
        return False


def patch_game_global(name, *args, **kwargs):
    """Patch a module-level name in every game_service module that binds it.

    Use as a context manager, or call ``start()`` and ``stop()`` like a mock patcher.
    """
    return _GameGlobalPatch(name, *args, **kwargs)
