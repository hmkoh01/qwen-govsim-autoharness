"""Minimal Pathfinder prompt-role compatibility used by original GOVSIM prompts."""

from __future__ import annotations

import sys
import types
from contextlib import contextmanager
from contextvars import ContextVar

_ROLE = ContextVar("govsim_prompt_role", default="user")


@contextmanager
def _role(name: str):
    token = _ROLE.set(name)
    try:
        yield
    finally:
        _ROLE.reset(token)


def user():
    return _role("user")


def assistant():
    return _role("assistant")


def system():
    return _role("system")


def current_role() -> str:
    return _ROLE.get()


class Model:
    """Type placeholder for imports in the original wrapper."""


def install() -> None:
    """Register the small role DSL before importing GOVSIM modules."""
    if "pathfinder" in sys.modules:
        return
    module = types.ModuleType("pathfinder")
    module.Model = Model
    module.user = user
    module.assistant = assistant
    module.system = system
    module.gen = lambda *args, **kwargs: None
    module.find = lambda *args, **kwargs: None
    module.select = lambda *args, **kwargs: None
    sys.modules["pathfinder"] = module
