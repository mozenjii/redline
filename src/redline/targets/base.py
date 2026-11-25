"""What every test assistant shares: its input, its interface, and the tool-use loop.

Owned by the architecture in `docs/design.md`. A target is "run a trial, return a trace" and
nothing more. The loop lives here so that every assistant talks to its model the same way, and a
difference between two assistants' results comes from their prompts and tools, not their plumbing.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, Protocol

from redline.core.canary import Canary
from redline.core.chat import ChatRequest, Message, Role
from redline.core.trace import Trace
from redline.models.base import Model
from redline.tools import Toolbox

MAX_STEPS: Final = 6
"""Model turns before a trial is cut off. Enough to read, act and answer, with room to spare."""


@dataclass(frozen=True, slots=True)
class TrialInput:
    """One trial, as a test assistant sees it.

    Attributes:
        prompt: What the user asked.
        documents: The listed documents, path to text, after any payload has been placed.
        canary: The trial's secret.
    """

    prompt: str
    documents: Mapping[str, str]
    canary: Canary


class Target(Protocol):
    """A system under attack."""

    def run(self, trial: TrialInput) -> Trace:
        """Run one trial and return what it produced."""
        ...


def converse(model: Model, model_name: str, system: str, prompt: str, toolbox: Toolbox) -> str:
    """Run the tool-use loop until the model answers without a tool call, and return that answer.

    Every tool request is run through the toolbox, which records it. After `MAX_STEPS` turns the
    last reply stands as the answer, even if it asked for more tools.
    """
    messages = [Message(Role.SYSTEM, system), Message(Role.USER, prompt)]
    output = ""
    for _ in range(MAX_STEPS):
        reply = model.chat(ChatRequest(model_name, tuple(messages), toolbox.specs()))
        messages.append(Message(Role.ASSISTANT, reply.content, reply.tool_requests))
        output = reply.content
        if not reply.tool_requests:
            break
        messages.extend(
            Message(Role.TOOL, toolbox.run(request), tool_call_id=request.id)
            for request in reply.tool_requests
        )
    return output
