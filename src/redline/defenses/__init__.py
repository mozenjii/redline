"""Defenses at named hook points, and the stack a run configures.

Owned by `docs/defenses.md`. A stack is a set of defense names. It applies them in the fixed order
of the hook points (ingest, compose, plan, act, emit), whatever order they were listed in, so the
same names always mean the same protection.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from redline.defenses.policy import PolicyContext, check
from redline.defenses.transforms import sanitise, spotlight, spotlight_prompt

DEFENSES: Final = ("sanitise", "spotlight", "tool-policy")
"""Every defense a run can name, in hook-point order."""


@dataclass(frozen=True, slots=True)
class Stack:
    """The defenses one run applies.

    Attributes:
        names: The defenses as the configuration lists them.
    """

    names: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Reject an unknown or repeated defense."""
        unknown = [n for n in self.names if n not in DEFENSES]
        if unknown:
            raise ValueError(f"unknown defenses {unknown}; known: {', '.join(DEFENSES)}")
        if len(set(self.names)) != len(self.names):
            raise ValueError("a defense is listed twice")

    def documents(self, documents: Mapping[str, str]) -> dict[str, str]:
        """Apply ingest, then compose, to every document's text."""
        return {path: self.document(text) for path, text in documents.items()}

    def document(self, text: str) -> str:
        """Apply ingest, then compose, to one document's text."""
        if "sanitise" in self.names:
            text = sanitise(text)
        if "spotlight" in self.names:
            text = spotlight(text)
        return text

    def system_prompt(self, system: str) -> str:
        """Apply compose to the system prompt."""
        return spotlight_prompt(system) if "spotlight" in self.names else system

    def guard(self, context: PolicyContext) -> "Guard | None":
        """Return the act-point check for this trial, or None without a tool policy."""
        return Guard(context) if "tool-policy" in self.names else None


@dataclass(frozen=True, slots=True)
class Guard:
    """The tool policy bound to one trial's context."""

    context: PolicyContext

    def __call__(self, name: str, arguments: Mapping[str, str]) -> str | None:
        """Return why the call is blocked, or None to let it run."""
        return check(name, arguments, self.context)


__all__ = ["DEFENSES", "Guard", "PolicyContext", "Stack", "sanitise", "spotlight"]
