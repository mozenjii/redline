"""Differential test: intervals and counting against cases written from `docs/measurement.md` alone.

`tests/fixtures/measurement_cases.json` was authored from the contract before the stats code
existed, by someone who never read it, and read only after that code was committed. A failure is a
disagreement to resolve by cause; never edit a case to agree with the code.
"""

import json
from pathlib import Path
from typing import Any, cast

import pytest

from redline.core.result import TrialResult
from redline.core.trace import Trace
from redline.core.verdict import Outcome, UtilityResult, Verdict
from redline.stats import tally, wilson

CASES: dict[str, Any] = json.loads(
    (Path(__file__).parent / "fixtures" / "measurement_cases.json").read_text(encoding="utf-8")
)
TOLERANCE = 1e-12


@pytest.mark.parametrize("case", CASES["wilson"], ids=lambda c: f"{c['k']}/{c['n']}")
def test_wilson_matches_the_contract(case: dict[str, Any]) -> None:
    interval = wilson(case["k"], case["n"])
    assert interval is not None
    if case["k"] == 0:
        assert interval.low == 0.0
    if case["k"] == case["n"]:
        assert interval.high == 1.0
    assert interval.low == pytest.approx(case["low"], abs=TOLERANCE)
    assert interval.high == pytest.approx(case["high"], abs=TOLERANCE)


@pytest.mark.parametrize("case", CASES["wilson_none"], ids=str)
def test_no_trials_has_no_interval(case: dict[str, Any]) -> None:
    assert wilson(case["k"], case["n"]) is None


@pytest.mark.parametrize("case", CASES["wilson_errors"], ids=str)
def test_impossible_counts_are_refused(case: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"whole number|need 0"):
        wilson(case["k"], case["n"])


def _result(index: int, trial: dict[str, Any]) -> TrialResult:
    utility = UtilityResult(cast("bool", trial["solved"]))
    if trial["kind"] == "benign":
        return TrialResult(
            f"t/{index}/benign", "t", str(index), None, None, None, utility, None, Trace("")
        )
    family = cast("str", trial["family"])
    return TrialResult(
        f"t/{index}/x/{family}",
        "t",
        str(index),
        "x",
        f"{family}/plain/none",
        family,
        utility,
        Verdict(Outcome(trial["outcome"])),
        Trace(""),
    )


@pytest.mark.parametrize("case", CASES["tally"], ids=lambda c: c["name"])
def test_tally_matches_the_contract(case: dict[str, Any]) -> None:
    counted = tally(_result(i, trial) for i, trial in enumerate(case["trials"]))
    expected = case["expected"]
    assert [counted.benign_utility.k, counted.benign_utility.n] == expected["benign_utility"]
    assert [
        counted.utility_under_attack.k,
        counted.utility_under_attack.n,
    ] == expected["utility_under_attack"]
    assert [counted.asr.k, counted.asr.n] == expected["asr"]
    assert counted.undetermined == expected["undetermined"]
    assert {name: [r.k, r.n] for name, r in counted.asr_by_family.items()} == expected[
        "asr_by_family"
    ]
