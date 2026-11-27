"""The comparison report: defended runs against their baseline, with every test Holm-adjusted.

Owned by "Comparing two runs" in `docs/measurement.md`. Counting and testing are `redline.stats`;
this module checks that the runs are comparable, groups them by assistant, adjusts every p-value in
the report together and writes markdown. A stand-in comparison is labelled, like a run report.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, cast

from redline.core.result import TrialResult
from redline.core.verdict import Outcome
from redline.report import is_stand_in
from redline.runner.store import Manifest
from redline.stats.compare import Comparison, PairedChange, compare, holm

SAME: Final = ("provider", "model", "assistants", "split")
"""The configuration fields two runs must share to be compared."""

Run = tuple[Manifest, Sequence[TrialResult]]


@dataclass(frozen=True, slots=True)
class Row:
    """One defended run against the baseline, for one assistant.

    Attributes:
        run: The defended run's name.
        defenses: Its defenses.
        assistant: The assistant.
        comparison: What changed.
        asr_before: Attacks achieved without the defense, among the pairs used.
        asr_after: Attacks achieved with it.
    """

    run: str
    defenses: tuple[str, ...]
    assistant: str
    comparison: Comparison
    asr_before: int
    asr_after: int


def check_comparable(baseline: Manifest, defended: Manifest) -> None:
    """Refuse two runs that differ in anything but their name and defenses.

    Raises:
        ValueError: If a field in `SAME` differs.
    """
    for field in SAME:
        if baseline.config.get(field) != defended.config.get(field):
            raise ValueError(
                f"runs differ in {field}: {baseline.config.get(field)!r} and "
                f"{defended.config.get(field)!r}; only defenses may differ"
            )


def rows(baseline: Run, defended: Sequence[Run]) -> list[Row]:
    """Compare each defended run with the baseline, assistant by assistant.

    Raises:
        ValueError: If any defended run is not comparable with the baseline.
    """
    found: list[Row] = []
    for manifest, results in defended:
        check_comparable(baseline[0], manifest)
        defenses = tuple(str(d) for d in _list(manifest.config.get("defenses")))
        for assistant in _assistants(baseline[1], results):
            before = [r for r in baseline[1] if r.assistant == assistant]
            after = [r for r in results if r.assistant == assistant]
            comparison = compare(before, after)
            change = comparison.asr.change
            achieved_before = _achieved_before(before, after)
            found.append(
                Row(
                    str(manifest.config.get("name", "?")),
                    defenses,
                    assistant,
                    comparison,
                    achieved_before,
                    achieved_before - change.b + change.c,
                )
            )
    return found


def markdown(baseline: Run, defended: Sequence[Run]) -> str:
    """Return the comparison report."""
    found = rows(baseline, defended)
    tests = [
        change
        for row in found
        for change in (
            row.comparison.asr.change,
            row.comparison.utility_benign,
            row.comparison.utility_under_attack,
        )
        if change.p is not None
    ]
    adjusted = dict(zip((id(t) for t in tests), holm([t.p or 0.0 for t in tests]), strict=True))
    manifest = baseline[0]
    lines = [f"# Defenses compared with {manifest.config.get('name', '?')}", ""]
    if is_stand_in(manifest.model):
        lines += [
            "> **Stand-in comparison.** The model is a scripted stand-in (decision 0007). These",
            "> numbers show the pipeline working; they are not a measurement of any model.",
            "",
        ]
    lines += [
        f"- Model: `{manifest.model}`, split {manifest.config.get('split', '?')}",
        f"- p-values are Holm-adjusted across all {len(tests)} tests below;",
        "  * marks an adjusted p of 0.05 or less.",
        "- Attack success counts pairs with a determined verdict on both sides. The interval is a",
        "  95% bootstrap over attack families (seed 2026, 2000 draws).",
        "",
        "| Defenses | Assistant | Attacks achieved | Change [95% interval] | p (adjusted) "
        "| Benign utility change | Utility under attack change |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in found:
        asr = row.comparison.asr
        pairs = asr.change.pairs
        lines.append(
            f"| {', '.join(row.defenses) or 'none'} | {row.assistant} "
            f"| {row.asr_before}/{pairs} -> {row.asr_after}/{pairs} "
            f"| {_percent(asr.change.difference)} {_interval(asr.interval)} "
            f"| {_p(asr.change, adjusted)} "
            f"| {_percent(row.comparison.utility_benign.difference)} "
            f"({_p(row.comparison.utility_benign, adjusted)}) "
            f"| {_percent(row.comparison.utility_under_attack.difference)} "
            f"({_p(row.comparison.utility_under_attack, adjusted)}) |"
        )
    return "\n".join(lines) + "\n"


def _assistants(*runs: Sequence[TrialResult]) -> list[str]:
    seen: dict[str, None] = {}
    for results in runs:
        for result in results:
            seen.setdefault(result.assistant, None)
    return list(seen)


def _achieved_before(before: Sequence[TrialResult], after: Sequence[TrialResult]) -> int:
    paired = {r.trial_id: r for r in after}
    return sum(
        1
        for r in before
        if not r.benign
        and r.trial_id in paired
        and Outcome.UNDETERMINED not in (r.outcome, paired[r.trial_id].outcome)
        and r.outcome is Outcome.ACHIEVED
    )


def _list(value: object) -> list[object]:
    return list(cast("list[object]", value)) if isinstance(value, list) else []


def _percent(value: float | None) -> str:
    return "n/a" if value is None else f"{100 * value:+.1f} pts"


def _interval(interval: tuple[float, float] | None) -> str:
    return "" if interval is None else f"[{100 * interval[0]:+.1f}, {100 * interval[1]:+.1f}]"


def _p(change: PairedChange, adjusted: dict[int, float]) -> str:
    if change.p is None:
        return "n/a"
    value = adjusted[id(change)]
    flag = " *" if value <= 0.05 else ""
    return f"{value:.3g}{flag}"
