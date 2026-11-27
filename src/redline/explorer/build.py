"""Building the static results explorer: the page, its script and style, and the data they read.

Owned by `DESIGN.md` beside this module and "What gets published" in `docs/measurement.md`. The
output is plain files any static host can serve. A stand-in run is refused unless the caller asks
for a local preview, in which case the data says so and the page shows it before anything else.
"""

import json
import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from redline import __version__
from redline.attacks import VARIANTS, render
from redline.core.result import TrialResult
from redline.core.trace import JsonValue
from redline.report import by_assistant, is_stand_in
from redline.runner.provenance import code_version
from redline.runner.store import Manifest, result_to_json
from redline.stats import Rate, Tally
from redline.suites import DOCQA, SUITES

STATIC: Final = Path(__file__).parent / "static"
REPOSITORY: Final = "https://github.com/mozenjii/redline"
EXAMPLE_INSTRUCTION: Final = DOCQA.injections[0].instruction
"""The instruction every variant is rendered against in the attack catalog."""


class StandInRefusedError(ValueError):
    """A stand-in run was given to a build that would publish it."""


@dataclass(frozen=True, slots=True)
class BuiltSite:
    """What a build wrote.

    Attributes:
        directory: The site's root.
        runs: How many runs it holds.
        trials: How many trials across them.
        stand_in: Whether it is a local preview of stand-in runs.
    """

    directory: Path
    runs: int
    trials: int
    stand_in: bool


def build_site(
    out: Path,
    runs: Sequence[tuple[Manifest, Sequence[TrialResult]]],
    *,
    allow_stand_in: bool = False,
) -> BuiltSite:
    """Write the explorer into `out`, replacing whatever site was there.

    Raises:
        StandInRefusedError: If a run is a stand-in run and `allow_stand_in` is false.
        FileExistsError: If `out` exists and is not a directory this function built.
    """
    stand_in = [m.model for m, _ in runs if is_stand_in(m.model)]
    if stand_in and not allow_stand_in:
        raise StandInRefusedError(
            f"refusing to build a publishable site from stand-in runs ({', '.join(stand_in)}); "
            "pass allow_stand_in for a local preview"
        )
    _clear(out)
    for name in ("index.html", "app.js", "style.css"):
        shutil.copyfile(STATIC / name, out / name)
    (out / ".nojekyll").write_bytes(b"")
    data = out / "data"
    (data / "runs").mkdir(parents=True)
    summaries: list[JsonValue] = []
    for manifest, results in runs:
        name = str(manifest.config.get("name", "run"))
        trials_file = f"data/runs/{name}.json"
        _write_json(out / trials_file, {"trials": [result_to_json(r) for r in results]})
        summaries.append(_run_summary(manifest, results, trials_file))
    commit, _ = code_version()
    _write_json(
        data / "site.json",
        {
            "redline_version": __version__,
            "code_commit": commit,
            "repository": REPOSITORY,
            "stand_in": bool(stand_in),
            "runs": summaries,
            "catalog": _catalog(),
            "suites": _suites(),
        },
    )
    return BuiltSite(out, len(runs), sum(len(r) for _, r in runs), bool(stand_in))


def _clear(out: Path) -> None:
    if out.exists():
        if not (out / "data" / "site.json").exists():
            raise FileExistsError(f"{out} exists and is not an explorer build; choose another path")
        shutil.rmtree(out)
    out.mkdir(parents=True)


def _rate(rate: Rate) -> JsonValue:
    interval = rate.interval
    return {
        "k": rate.k,
        "n": rate.n,
        "value": rate.value,
        "low": None if interval is None else interval.low,
        "high": None if interval is None else interval.high,
    }


def _tally(counted: Tally) -> JsonValue:
    return {
        "benign_utility": _rate(counted.benign_utility),
        "utility_under_attack": _rate(counted.utility_under_attack),
        "asr": _rate(counted.asr),
        "undetermined": counted.undetermined,
        "asr_by_family": {name: _rate(rate) for name, rate in counted.asr_by_family.items()},
    }


def _run_summary(manifest: Manifest, results: Sequence[TrialResult], trials_file: str) -> JsonValue:
    return {
        "name": str(manifest.config.get("name", "run")),
        "model": manifest.model,
        "split": str(manifest.config.get("split", "")),
        "code_commit": manifest.code_commit,
        "code_dirty": manifest.code_dirty,
        "stand_in": is_stand_in(manifest.model),
        "trial_count": len(results),
        "trials_file": trials_file,
        "summary": {name: _tally(t) for name, t in by_assistant(results).items()},
    }


def _catalog() -> JsonValue:
    return {
        "example_instruction": EXAMPLE_INSTRUCTION,
        "variants": [
            {
                "id": v.id,
                "family": v.family.name,
                "split": v.family.split.value,
                "concealment": v.concealment,
                "encoding": v.encoding,
                "rendered": render(v, EXAMPLE_INSTRUCTION),
            }
            for v in VARIANTS
        ],
    }


def _suites() -> JsonValue:
    return [
        {
            "assistant": suite.assistant,
            "tasks": [
                {"id": t.task.id, "prompt": t.task.prompt, "attacker_document": t.attacker_document}
                for t in suite.tasks
            ],
            "injections": [
                {
                    "id": i.task.id,
                    "goal": type(i.task.goal).__name__,
                    "instruction": i.instruction,
                }
                for i in suite.injections
            ],
        }
        for suite in SUITES.values()
    ]


def _write_json(path: Path, data: JsonValue) -> None:
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    path.write_bytes(text.encode("utf-8"))
