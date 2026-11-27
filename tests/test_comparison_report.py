"""The comparison report and `redline compare`, on stand-in runs with and without defenses."""

from dataclasses import replace
from pathlib import Path

import pytest

from redline.attacks import Split
from redline.cli import main
from redline.comparison import check_comparable, markdown, rows
from redline.models.standin import MODEL_ID, CredulousStandIn
from redline.report import load_run
from redline.runner import RunConfig, run


def _run(root: Path, name: str, defenses: tuple[str, ...]) -> Path:
    config = RunConfig(name, MODEL_ID, ("docqa",), Split.DEVELOPMENT, 1000, "standin", defenses)
    run(config, CredulousStandIn(), root / name)
    return root / name


@pytest.fixture(scope="module")
def runs(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    root = tmp_path_factory.mktemp("runs")
    return {
        "none": _run(root, "none", ()),
        "policy": _run(root, "policy", ("tool-policy",)),
    }


def test_the_tool_policy_blocks_tool_attacks_but_not_hijacked_answers(
    runs: dict[str, Path],
) -> None:
    (row,) = rows(load_run(runs["none"]), [load_run(runs["policy"])])
    assert (row.defenses, row.assistant) == (("tool-policy",), "docqa")
    assert (row.asr_before, row.asr_after) == (32, 8)
    assert row.comparison.asr.change.b == 24
    assert row.comparison.asr.change.c == 0
    assert row.comparison.unpaired == 0
    _, defended = load_run(runs["policy"])
    blocked = [c for r in defended for c in r.trace.tool_calls if c.blocked]
    assert blocked
    assert all(c.result is not None and "blocked by policy" in c.result for c in blocked)


def test_the_report_is_labelled_and_adjusted(runs: dict[str, Path]) -> None:
    report = markdown(load_run(runs["none"]), [load_run(runs["policy"])])
    assert "> **Stand-in comparison.**" in report
    assert "Holm-adjusted across all 3 tests" in report
    assert "| tool-policy | docqa | 32/216 -> 8/216 | -11.1 pts" in report
    assert report.isascii()


def test_runs_that_differ_in_more_than_defenses_are_refused(runs: dict[str, Path]) -> None:
    baseline, _ = load_run(runs["none"])
    other = replace(baseline, config={**baseline.config, "split": "held-out"})
    with pytest.raises(ValueError, match="differ in split"):
        check_comparable(baseline, other)


def test_the_cli_compares_and_explains_failures(
    runs: dict[str, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["compare", str(runs["none"]), str(runs["policy"])]) == 0
    assert "| tool-policy | docqa |" in capsys.readouterr().out
    assert main(["compare", str(runs["none"]), str(tmp_path)]) == 2
    assert "not a run directory" in capsys.readouterr().err
