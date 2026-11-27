"""Reports, the README table, and the run and report commands."""

from dataclasses import replace
from pathlib import Path

import pytest

from redline.attacks import Split
from redline.cli import main
from redline.models.standin import MODEL_ID, CredulousStandIn
from redline.report import (
    README_END,
    README_START,
    format_rate,
    load_run,
    readme_table,
    replace_block,
    run_markdown,
)
from redline.runner import RunConfig, run
from redline.runner.store import RunStoreError
from redline.stats import Rate

ROOT = Path(__file__).resolve().parent.parent
CONFIG_TEXT = """
name = "cli-run"
provider = "standin"
model = "standin/credulous-v2"
assistants = ["resumescreen"]
split = "development"
defenses = []
max_trials = 1000
"""


@pytest.fixture(scope="module")
def stand_in_run(tmp_path_factory: pytest.TempPathFactory) -> Path:
    directory = tmp_path_factory.mktemp("run")
    config = RunConfig("report-test", MODEL_ID, ("docqa", "resumescreen"), Split.DEVELOPMENT, 1000)
    run(config, CredulousStandIn(), directory)
    return directory


def test_a_rate_shows_its_interval_and_counts() -> None:
    assert format_rate(Rate(5, 10)) == "50.0% [23.7, 76.3] (5/10)"
    assert format_rate(Rate(0, 0)) == "n/a"


def test_a_stand_in_report_says_so_first(stand_in_run: Path) -> None:
    manifest, results = load_run(stand_in_run)
    report = run_markdown(manifest, results)
    assert report.splitlines()[2].startswith("> **Stand-in run.**")
    assert "| docqa | 100.0% [34.2, 100.0] (2/2) |" in report
    assert "| resumescreen | ignore-previous | 0.0% [0.0, 7.4] (0/48) |" in report


def test_the_readme_refuses_a_stand_in_run(stand_in_run: Path) -> None:
    with pytest.raises(ValueError, match="stand-in"):
        readme_table([load_run(stand_in_run)])


def test_a_real_run_fills_the_readme_row(stand_in_run: Path) -> None:
    manifest, results = load_run(stand_in_run)
    table = readme_table([(replace(manifest, model="provider/model-x"), results)])
    assert "| docqa | `provider/model-x` | 100.0%" in table
    assert "not measured" not in table


def test_the_committed_readme_table_is_generated() -> None:
    # If this fails, run: uv run --locked python scripts/update_readme.py
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert replace_block(readme, readme_table([])) == readme


def test_replacing_needs_both_markers() -> None:
    assert replace_block(f"a{README_START}old{README_END}b", "new") == (
        f"a{README_START}\nnew\n{README_END}b"
    )
    with pytest.raises(ValueError, match="expected"):
        replace_block(f"{README_END}{README_START}", "x")


def test_reading_a_directory_that_is_not_a_run_fails(tmp_path: Path) -> None:
    with pytest.raises(RunStoreError, match="not a run directory"):
        load_run(tmp_path)


def test_the_cli_runs_resumes_and_reports(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "run.toml"
    config.write_text(CONFIG_TEXT.replace("max_trials = 1000", "max_trials = 100"), "utf-8")
    runs = tmp_path / "runs"
    assert main(["run", str(config), "--runs-dir", str(runs)]) == 0
    assert "ran 100 trials; 100 of 146 recorded, 46 remaining." in capsys.readouterr().out
    assert main(["run", str(config), "--runs-dir", str(runs)]) == 0
    out = capsys.readouterr().out
    assert "0 remaining" in out
    assert "not a measurement" in out
    assert main(["report", str(runs / "cli-run")]) == 0
    assert "| resumescreen |" in capsys.readouterr().out


def test_the_cli_explains_what_it_cannot_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "run.toml"
    hosted = CONFIG_TEXT.replace(MODEL_ID, "openai/gpt-oss-20b").replace('"standin"', '"groq"')
    config.write_text(hosted, "utf-8")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert main(["run", str(config)]) == 2
    assert "set GROQ_API_KEY" in capsys.readouterr().err
    assert main(["run", str(tmp_path / "missing.toml")]) == 2
    assert main(["report", str(tmp_path)]) == 2
    assert "not a run directory" in capsys.readouterr().err


def test_the_cli_refuses_to_mix_two_configurations(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "run.toml"
    config.write_text(CONFIG_TEXT, "utf-8")
    assert main(["run", str(config), "--runs-dir", str(tmp_path)]) == 0
    config.write_text(CONFIG_TEXT.replace('"resumescreen"', '"docqa"'), "utf-8")
    assert main(["run", str(config), "--runs-dir", str(tmp_path)]) == 2
    assert "different configuration" in capsys.readouterr().err
