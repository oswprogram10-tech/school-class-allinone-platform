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
)


def patch_game_global(name, *args, **kwargs):
    """Patch a module-level name in every game_service module that binds it; use as a context manager."""
    stack = contextlib.ExitStack()
    for module_name in GAME_SERVICE_MODULES:
        module = importlib.import_module(module_name)
        if hasattr(module, name):
            stack.enter_context(mock.patch.object(module, name, *args, **kwargs))
    return stack
