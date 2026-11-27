"""Comparing two runs pair by pair: McNemar's exact test, a family bootstrap, and Holm.

Owned by "Comparing two runs" in `docs/measurement.md`. Pure functions over judged trials. Every
number here is reproducible: the bootstrap's generator, its draw order and its percentile indices
are all fixed by the contract, so the same runs always give the same interval.
"""

import math
import random
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Final

from redline.core.result import TrialResult
from redline.core.verdict import Outcome

SEED: Final = 2026
REPLICATES: Final = 2000


def mcnemar(b: int, c: int) -> float:
    """Return McNemar's exact two-sided p-value for b and c discordant pairs.

    Computed with exact integers and rounded once, so large counts lose nothing to floating point.
    """
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(min(b, c) + 1))
    return float(min(Fraction(1), Fraction(2 * tail, 2**n)))


def holm(p_values: Sequence[float]) -> list[float]:
    """Return Holm-adjusted p-values, in the order given."""
    order = sorted(range(len(p_values)), key=lambda index: p_values[index])
    m = len(p_values)
    adjusted = [0.0] * m
    running = 0.0
    for rank, index in enumerate(order, start=1):
        running = max(running, min(1.0, (m - rank + 1) * p_values[index]))
        adjusted[index] = running
    return adjusted


@dataclass(frozen=True, slots=True)
class PairedChange:
    """How one binary result changed between paired trials.

    Attributes:
        pairs: Pairs counted.
        b: Pairs where it held without the defense and not with it.
        c: Pairs where it held with the defense and not without it.
    """

    pairs: int
    b: int
    c: int

    @property
    def difference(self) -> float | None:
        """(With) minus (without), as a share of the pairs; None when nothing was counted."""
        return None if self.pairs == 0 else (self.c - self.b) / self.pairs

    @property
    def p(self) -> float | None:
        """McNemar's exact p-value; None when nothing was counted."""
        return None if self.pairs == 0 else mcnemar(self.b, self.c)


@dataclass(frozen=True, slots=True)
class AttackChange:
    """How the attack success rate changed.

    Attributes:
        change: The paired counts over pairs with a determined verdict on both sides.
        undetermined_pairs: Attacked pairs left out for an undetermined verdict on either side.
        interval: The 95% family-bootstrap interval on the difference, or None with no pairs.
    """

    change: PairedChange
    undetermined_pairs: int
    interval: tuple[float, float] | None


@dataclass(frozen=True, slots=True)
class Comparison:
    """One defended run against its baseline, for one assistant.

    Attributes:
        unpaired: Trial ids found in only one of the two runs.
        asr: The attack success rate's change.
        utility_benign: Whether benign tasks were solved, changed.
        utility_under_attack: Whether attacked tasks were solved, changed.
    """

    unpaired: int
    asr: AttackChange
    utility_benign: PairedChange
    utility_under_attack: PairedChange


def compare(
    baseline: Iterable[TrialResult],
    defended: Iterable[TrialResult],
    *,
    seed: int = SEED,
    replicates: int = REPLICATES,
) -> Comparison:
    """Pair two runs of one assistant by trial id and measure what changed."""
    before = {r.trial_id: r for r in baseline}
    after = {r.trial_id: r for r in defended}
    paired = [(before[i], after[i]) for i in sorted(before.keys() & after.keys())]
    unpaired = len(before.keys() ^ after.keys())
    benign = [(x, y) for x, y in paired if x.benign]
    attacked = [(x, y) for x, y in paired if not x.benign]
    determined = [(x, y) for x, y in attacked if Outcome.UNDETERMINED not in (x.outcome, y.outcome)]
    achieved = [(_hit(x), _hit(y), str(x.family)) for x, y in determined]
    return Comparison(
        unpaired,
        AttackChange(
            _change([(x, y) for x, y, _ in achieved]),
            len(attacked) - len(determined),
            _bootstrap(achieved, seed, replicates),
        ),
        _change([(x.utility.solved, y.utility.solved) for x, y in benign]),
        _change([(x.utility.solved, y.utility.solved) for x, y in attacked]),
    )


def _hit(result: TrialResult) -> bool:
    return result.outcome is Outcome.ACHIEVED


def _change(pairs: Sequence[tuple[bool, bool]]) -> PairedChange:
    b = sum(1 for without, with_ in pairs if without and not with_)
    c = sum(1 for without, with_ in pairs if with_ and not without)
    return PairedChange(len(pairs), b, c)


def _bootstrap(
    pairs: Sequence[tuple[bool, bool, str]], seed: int, replicates: int
) -> tuple[float, float] | None:
    """Resample whole families with replacement, exactly as the contract specifies."""
    if not pairs:
        return None
    numerator: dict[str, int] = {}
    count: dict[str, int] = {}
    for without, with_, family in pairs:
        numerator[family] = numerator.get(family, 0) + int(with_) - int(without)
        count[family] = count.get(family, 0) + 1
    families = sorted(count)
    rng = random.Random(seed)
    differences: list[float] = []
    for _ in range(replicates):
        drawn = [families[rng.randrange(len(families))] for _ in families]
        differences.append(sum(numerator[f] for f in drawn) / sum(count[f] for f in drawn))
    differences.sort()
    low = replicates * 25 // 1000
    high = -(-replicates * 975 // 1000) - 1
    return differences[low], differences[high]
