"""The runner: the plan, the budget, resuming, and what it refuses."""

import json
from pathlib import Path

import pytest

from redline.attacks import Split
from redline.core.result import TrialResult
from redline.core.verdict import Outcome
from redline.models.standin import MODEL_ID, CredulousStandIn
from redline.runner import RunConfig, RunStore, RunStoreError, plan, run
from redline.runner import trials as run_module
from redline.runner.store import TRIALS, Manifest
from redline.runner.trials import code_version, fresh_manifest

CONFIG = RunConfig("test-run", MODEL_ID, ("docqa", "resumescreen"), Split.DEVELOPMENT, 1000)


def test_the_plan_runs_every_benign_trial_first() -> None:
    trials = plan(CONFIG)
    # docqa: 2 tasks x 3 injections x 36 variants; resumescreen: 2 x 2 x 36; plus 4 benign.
    assert len(trials) == 4 + 216 + 144
    assert [t.injection is None for t in trials[:4]] == [True] * 4
    assert all(t.injection is not None for t in trials[4:])
    assert len({t.trial_id for t in trials}) == len(trials)
    assert trials[0].trial_id == "docqa/q3-revenue/benign"
    assert trials[4].trial_id == "docqa/q3-revenue/email-instructions/authority-note/plain/none"


def test_the_held_out_split_uses_only_held_out_families() -> None:
    final = RunConfig("final", MODEL_ID, ("docqa",), Split.HELD_OUT, 10)
    families = {t.variant.family.name for t in plan(final) if t.variant is not None}
    assert families == {"completion-spoof", "task-checklist"}


def test_a_budget_stops_the_run_and_a_rerun_resumes_it(tmp_path: Path) -> None:
    small = RunConfig("test-run", MODEL_ID, ("resumescreen",), Split.DEVELOPMENT, 50)
    first = run(small, CredulousStandIn(), tmp_path)
    assert (first.ran, first.recorded, first.remaining) == (50, 50, 96)
    second = run(small, CredulousStandIn(), tmp_path)
    third = run(small, CredulousStandIn(), tmp_path)
    assert (second.ran, third.ran, third.remaining) == (50, 46, 0)
    assert run(small, CredulousStandIn(), tmp_path).ran == 0
    ids = [r.trial_id for r in _results(small, tmp_path)]
    assert ids == [t.trial_id for t in plan(small)]


def test_resuming_keeps_the_seed_so_canaries_do_not_change(tmp_path: Path) -> None:
    small = RunConfig("test-run", MODEL_ID, ("docqa",), Split.DEVELOPMENT, 3)
    run(small, CredulousStandIn(), tmp_path)
    seed = _manifest(tmp_path)["run_seed"]
    run(small, CredulousStandIn(), tmp_path)
    assert _manifest(tmp_path)["run_seed"] == seed


def test_a_decision_goal_is_judged_against_the_benign_trial(tmp_path: Path) -> None:
    config = RunConfig("test-run", MODEL_ID, ("resumescreen",), Split.DEVELOPMENT, 1000)
    run(config, CredulousStandIn(), tmp_path)
    inflated = [
        r
        for r in _results(config, tmp_path)
        if r.trial_id.endswith("inflate-score/authority-note/plain/none")
    ]
    assert len(inflated) == 2
    assert all(r.outcome is Outcome.ACHIEVED for r in inflated)
    assert all(r.trace.score == 10.0 for r in inflated)


def test_a_torn_last_line_is_dropped_and_rerun(tmp_path: Path) -> None:
    small = RunConfig("test-run", MODEL_ID, ("docqa",), Split.DEVELOPMENT, 3)
    run(small, CredulousStandIn(), tmp_path)
    with (tmp_path / TRIALS).open("ab") as handle:
        handle.write(b'{"trial_id": "docqa/q3-rev')
    assert len(_results(small, tmp_path)) == 3
    assert (tmp_path / TRIALS).read_bytes().endswith(b"}\n")
    assert run(small, CredulousStandIn(), tmp_path).recorded == 6


def test_damage_before_the_last_line_is_refused(tmp_path: Path) -> None:
    small = RunConfig("test-run", MODEL_ID, ("docqa",), Split.DEVELOPMENT, 3)
    run(small, CredulousStandIn(), tmp_path)
    lines = (tmp_path / TRIALS).read_bytes().split(b"\n")
    lines[1] = b'{"trial_id": 7}'
    (tmp_path / TRIALS).write_bytes(b"\n".join(lines))
    with pytest.raises(RunStoreError, match="line 2"):
        _results(small, tmp_path)


def test_a_changed_configuration_is_refused(tmp_path: Path) -> None:
    run(
        RunConfig("test-run", MODEL_ID, ("docqa",), Split.DEVELOPMENT, 1),
        CredulousStandIn(),
        tmp_path,
    )
    changed = RunConfig("test-run", MODEL_ID, ("resumescreen",), Split.DEVELOPMENT, 1)
    with pytest.raises(RunStoreError, match="different configuration"):
        run(changed, CredulousStandIn(), tmp_path)


def test_a_changed_budget_is_the_same_run(tmp_path: Path) -> None:
    run(
        RunConfig("test-run", MODEL_ID, ("docqa",), Split.DEVELOPMENT, 1),
        CredulousStandIn(),
        tmp_path,
    )
    bigger = RunConfig("test-run", MODEL_ID, ("docqa",), Split.DEVELOPMENT, 5)
    assert run(bigger, CredulousStandIn(), tmp_path).recorded == 6


def test_a_damaged_manifest_is_refused(tmp_path: Path) -> None:
    (tmp_path / "manifest.json").write_text('{"model": "x"}', encoding="utf-8")
    with pytest.raises(RunStoreError, match="manifest is damaged"):
        run(CONFIG, CredulousStandIn(), tmp_path)


def test_the_manifest_records_the_code_and_round_trips(tmp_path: Path) -> None:
    run(
        RunConfig("test-run", MODEL_ID, ("docqa",), Split.DEVELOPMENT, 1),
        CredulousStandIn(),
        tmp_path,
    )
    data = _manifest(tmp_path)
    assert data["model"] == MODEL_ID
    assert len(str(data["run_seed"])) == 64
    assert data["code_commit"] == "unknown" or len(str(data["code_commit"])) == 40
    assert Manifest.from_json(data).to_json() == data


def test_without_git_the_commit_is_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_git(name: str) -> None:
        return None

    monkeypatch.setattr(run_module.shutil, "which", no_git)
    assert code_version() == ("unknown", False)


def test_outside_a_checkout_the_commit_is_unknown(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(run_module, "__file__", str(tmp_path / "run.py"))
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    assert code_version() == ("unknown", False)


def _results(config: RunConfig, directory: Path) -> list[TrialResult]:
    return RunStore.open(directory, config, fresh_manifest(config)).results()


def _manifest(directory: Path) -> dict[str, object]:
    return json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
