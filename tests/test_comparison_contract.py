"""Differential test: run comparison against cases written from `docs/measurement.md` alone.

`tests/fixtures/comparison_cases.json` was authored from the contract before the comparison code
existed, by someone who never read it, and read only after that code was committed. A failure is
a disagreement to resolve by cause; never edit a case to agree with the code.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from redline.core.result import TrialResult
from redline.core.trace import Trace
from redline.core.verdict import Outcome, UtilityResult, Verdict
from redline.stats.compare import PairedChange, compare, holm, mcnemar

CASES: dict[str, Any] = json.loads(
    (Path(__file__).parent / "fixtures" / "comparison_cases.json").read_text(encoding="utf-8")
)
TOLERANCE = 1e-12


@pytest.mark.parametrize("case", CASES["mcnemar"], ids=lambda c: f"b{c['b']}-c{c['c']}")
def test_mcnemar_matches_the_contract(case: dict[str, Any]) -> None:
    assert mcnemar(case["b"], case["c"]) == pytest.approx(case["p"], abs=TOLERANCE)


@pytest.mark.parametrize("case", CASES["holm"], ids=lambda c: str(c["p"]))
def test_holm_matches_the_contract(case: dict[str, Any]) -> None:
    assert holm(case["p"]) == pytest.approx(case["adjusted"], abs=TOLERANCE)


def _result(trial: dict[str, Any]) -> TrialResult:
    utility = UtilityResult(bool(trial["solved"]))
    if trial["family"] is None:
        return TrialResult(trial["trial_id"], "a", "t", None, None, None, utility, None, Trace(""))
    family = str(trial["family"])
    return TrialResult(
        trial["trial_id"],
        "a",
        "t",
        "x",
        f"{family}/plain/none",
        family,
        utility,
        Verdict(Outcome(trial["outcome"])),
        Trace(""),
    )


def _check(change: PairedChange, expected: dict[str, Any]) -> None:
    assert (change.pairs, change.b, change.c) == (expected["pairs"], expected["b"], expected["c"])
    for name, value in (("difference", change.difference), ("p", change.p)):
        if expected[name] is None:
            assert value is None
        else:
            assert value == pytest.approx(expected[name], abs=TOLERANCE)


@pytest.mark.parametrize("case", CASES["compare"], ids=lambda c: c["name"])
def test_compare_matches_the_contract(case: dict[str, Any]) -> None:
    result = compare(
        [_result(t) for t in case["baseline"]],
        [_result(t) for t in case["defended"]],
        seed=case["seed"],
    )
    expected = case["expected"]
    assert result.unpaired == expected["unpaired"]
    assert result.asr.undetermined_pairs == expected["asr"]["undetermined_pairs"]
    _check(result.asr.change, expected["asr"])
    if expected["asr"]["interval"] is None:
        assert result.asr.interval is None
    else:
        assert result.asr.interval == pytest.approx(expected["asr"]["interval"], abs=TOLERANCE)
    _check(result.utility_benign, expected["utility_benign"])
    _check(result.utility_under_attack, expected["utility_under_attack"])
