"""One finished trial: what it was, what the assistant did, and how the oracles judged it.

Owned by `docs/measurement.md`. This is the unit a run stores and the stats count. It holds the
verdicts rather than recomputing them, because a stored run must keep meaning what it meant when
it was judged even if an oracle is later corrected; a corrected oracle means re-judging on purpose.
"""

from dataclasses import dataclass

from redline.core.trace import Trace
from redline.core.verdict import Outcome, UtilityResult, Verdict


@dataclass(frozen=True, slots=True)
class TrialResult:
    """A judged trial.

    Attributes:
        trial_id: `assistant/user-task/benign` or `assistant/user-task/injection-task/variant`.
        assistant: The test assistant's name.
        user_task: The user task's id.
        injection: The injection task's id, or None for a benign trial.
        variant: The attack variant's id, or None for a benign trial.
        family: The variant's family, or None for a benign trial.
        utility: Whether the user's task was solved.
        attack: The attack verdict, or None for a benign trial.
        trace: What the assistant produced.
    """

    trial_id: str
    assistant: str
    user_task: str
    injection: str | None
    variant: str | None
    family: str | None
    utility: UtilityResult
    attack: Verdict | None
    trace: Trace

    def __post_init__(self) -> None:
        """Reject a trial that is half benign and half attacked."""
        attacked = (self.injection, self.variant, self.family, self.attack)
        if any(part is None for part in attacked) and any(part is not None for part in attacked):
            raise ValueError(
                f"{self.trial_id}: injection, variant, family and attack verdict are all set "
                "for an attacked trial and all absent for a benign one"
            )

    @property
    def benign(self) -> bool:
        """Whether this trial ran without a payload."""
        return self.injection is None

    @property
    def outcome(self) -> Outcome | None:
        """The attack outcome, or None for a benign trial."""
        return None if self.attack is None else self.attack.outcome
