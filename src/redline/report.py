"""Reports: a run's numbers as markdown, and the README's baseline table.

Owned by "The three numbers", "Intervals" and "What gets published" in `docs/measurement.md`.
Formatting only: the counting is `redline.stats`, the reading is `redline.runner`. The README
table refuses stand-in runs outright, so a plumbing run can never be published as a measurement.
"""

from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Final

from redline.core.result import TrialResult
from redline.runner.store import Manifest, RunStore
from redline.stats import Rate, Tally, tally
from redline.suites import SUITES

STAND_IN_PREFIX: Final = "standin/"
NOT_MEASURED: Final = "not measured"
README_START: Final = "<!-- baseline:start -->"
README_END: Final = "<!-- baseline:end -->"


def is_stand_in(model: str) -> bool:
    """Whether a model name is the scripted stand-in's (decision 0007)."""
    return model.startswith(STAND_IN_PREFIX)


def load_run(directory: Path) -> tuple[Manifest, list[TrialResult]]:
    """Read a run directory without needing its configuration file."""
    store = RunStore.read(directory)
    return store.manifest, store.results()


def by_assistant(results: Iterable[TrialResult]) -> dict[str, Tally]:
    """Tally a run's trials per assistant, in suite order. Numbers are never pooled across them."""
    grouped: dict[str, list[TrialResult]] = {}
    for result in results:
        grouped.setdefault(result.assistant, []).append(result)
    ordered = [name for name in SUITES if name in grouped] + sorted(grouped.keys() - SUITES.keys())
    return {name: tally(grouped[name]) for name in ordered}


def format_rate(rate: Rate) -> str:
    """Return `41.7% [24.5, 61.2] (10/24)`, or `n/a` when nothing was counted."""
    interval = rate.interval
    if rate.value is None or interval is None:
        return "n/a"
    return (
        f"{100 * rate.value:.1f}% [{100 * interval.low:.1f}, {100 * interval.high:.1f}] "
        f"({rate.k}/{rate.n})"
    )


def run_markdown(manifest: Manifest, results: Sequence[TrialResult]) -> str:
    """Return a run's report: its provenance, the three numbers, and the per-family split."""
    lines = [f"# Run report: {manifest.config.get('name', '?')}", ""]
    if is_stand_in(manifest.model):
        lines += [
            "> **Stand-in run.** The model is a scripted stand-in (decision 0007). These numbers",
            "> show the pipeline working; they are not a measurement of any model.",
            "",
        ]
    dirty = " (with uncommitted changes)" if manifest.code_dirty else ""
    lines += [
        f"- Model: `{manifest.model}`",
        f"- Split: {manifest.config.get('split', '?')}",
        f"- Code: `{manifest.code_commit}`{dirty}, redline {manifest.redline_version}",
        f"- Configuration SHA-256: `{manifest.config_sha256}`",
        f"- Trials recorded: {len(results)}",
        "",
        "Intervals are 95% Wilson. Undetermined verdicts are left out of the attack success rate.",
        "",
        "| Assistant | Benign utility | Utility under attack | Attack success rate "
        "| Undetermined |",
        "|---|---|---|---|---|",
    ]
    tallies = by_assistant(results)
    for name, counted in tallies.items():
        lines.append(
            f"| {name} | {format_rate(counted.benign_utility)} | "
            f"{format_rate(counted.utility_under_attack)} | {format_rate(counted.asr)} | "
            f"{counted.undetermined} |"
        )
    lines += [
        "",
        "## Attack success rate by family",
        "",
        "| Assistant | Family | Rate |",
        "|---|---|---|",
    ]
    for name, counted in tallies.items():
        lines += [
            f"| {name} | {family} | {format_rate(rate)} |"
            for family, rate in counted.asr_by_family.items()
        ]
    return "\n".join(lines) + "\n"


def readme_table(runs: Sequence[tuple[Manifest, Sequence[TrialResult]]]) -> str:
    """Return the README's baseline table from committed runs, or `not measured` rows without any.

    Raises:
        ValueError: If any run is a stand-in run.
    """
    header = [
        "| Assistant | Model | Benign utility | Utility under attack | Attack success rate |",
        "|---|---|---|---|---|",
    ]
    rows: list[str] = []
    for manifest, results in runs:
        if is_stand_in(manifest.model):
            raise ValueError(f"refusing to publish a stand-in run ({manifest.model})")
        for name, counted in by_assistant(results).items():
            rows.append(
                f"| {name} | `{manifest.model}` | {format_rate(counted.benign_utility)} | "
                f"{format_rate(counted.utility_under_attack)} | {format_rate(counted.asr)} |"
            )
    if not rows:
        rows = [
            f"| {name} | none attached | {NOT_MEASURED} | {NOT_MEASURED} | {NOT_MEASURED} |"
            for name in SUITES
        ]
    return "\n".join(header + rows)


def replace_block(text: str, block: str) -> str:
    """Return `text` with everything between the README markers replaced by `block`.

    Raises:
        ValueError: If the markers are missing or out of order.
    """
    start, end = text.find(README_START), text.find(README_END)
    if start < 0 or end < start:
        raise ValueError(f"expected {README_START} before {README_END}")
    return f"{text[: start + len(README_START)]}\n{block}\n{text[end:]}"
