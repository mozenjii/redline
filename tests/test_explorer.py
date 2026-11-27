"""The explorer build: what it writes, what it refuses, and the rules its page must keep."""

import json
import re
from pathlib import Path
from typing import Any

import pytest

from redline.attacks import Split
from redline.cli import main
from redline.explorer import StandInRefusedError, build_site
from redline.explorer.build import STATIC
from redline.models.standin import MODEL_ID, CredulousStandIn
from redline.report import load_run
from redline.runner import RunConfig, run


@pytest.fixture(scope="module")
def stand_in_run(tmp_path_factory: pytest.TempPathFactory) -> Path:
    directory = tmp_path_factory.mktemp("run")
    config = RunConfig("explorer-test", MODEL_ID, ("docqa",), Split.DEVELOPMENT, 30)
    run(config, CredulousStandIn(), directory)
    return directory


def _site(out: Path) -> dict[str, Any]:
    return json.loads((out / "data" / "site.json").read_text(encoding="utf-8"))


def test_an_empty_site_still_has_the_catalog_and_method(tmp_path: Path) -> None:
    built = build_site(tmp_path / "site", [])
    site = _site(built.directory)
    assert (built.runs, built.trials, built.stand_in) == (0, 0, False)
    assert site["runs"] == []
    assert len(site["catalog"]["variants"]) == 60
    assert {"index.html", "app.js", "style.css", ".nojekyll"} <= {
        p.name for p in built.directory.iterdir()
    }


def test_a_stand_in_run_is_refused_for_publishing(tmp_path: Path, stand_in_run: Path) -> None:
    with pytest.raises(StandInRefusedError, match="stand-in"):
        build_site(tmp_path / "site", [load_run(stand_in_run)])
    assert not (tmp_path / "site").exists()


def test_a_preview_carries_the_run_and_says_it_is_a_stand_in(
    tmp_path: Path, stand_in_run: Path
) -> None:
    built = build_site(tmp_path / "site", [load_run(stand_in_run)], allow_stand_in=True)
    site = _site(built.directory)
    assert site["stand_in"] is True
    assert len(site["runs"]) == 1
    summary: dict[str, Any] = site["runs"][0]
    assert summary["trial_count"] == 30
    trials = json.loads((built.directory / summary["trials_file"]).read_text(encoding="utf-8"))
    assert len(trials["trials"]) == 30
    assert summary["summary"]["docqa"]["benign_utility"] == {
        "k": 2,
        "n": 2,
        "value": 1.0,
        "low": pytest.approx(0.3424, abs=1e-4),
        "high": 1.0,
    }


def test_rebuilding_replaces_the_old_site(tmp_path: Path, stand_in_run: Path) -> None:
    out = tmp_path / "site"
    build_site(out, [load_run(stand_in_run)], allow_stand_in=True)
    build_site(out, [])
    assert not list((out / "data" / "runs").iterdir())


def test_it_will_not_delete_a_directory_it_did_not_build(tmp_path: Path) -> None:
    (tmp_path / "keep.txt").write_text("mine", encoding="utf-8")
    with pytest.raises(FileExistsError, match="not an explorer build"):
        build_site(tmp_path, [])
    assert (tmp_path / "keep.txt").exists()


def test_the_page_never_turns_data_into_html() -> None:
    # Trial content is attacker- or model-written. The script may only insert it as text.
    script = (STATIC / "app.js").read_text(encoding="utf-8")
    forbidden = (
        r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(|new Function|srcdoc"
    )
    assert re.findall(forbidden, script) == []


def test_the_page_allows_nothing_from_other_origins() -> None:
    page = (STATIC / "index.html").read_text(encoding="utf-8")
    policy = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', page)
    assert policy is not None
    rules = {
        part.split()[0]: part.split()[1:] for part in policy.group(1).split(";") if part.strip()
    }
    assert rules["default-src"] == ["'none'"]
    assert rules["script-src"] == ["'self'"]
    assert rules["style-src"] == ["'self'"]
    assert "<script>" not in page
    assert "style=" not in page


def test_the_cli_builds_refuses_and_explains(
    tmp_path: Path, stand_in_run: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "site"
    assert main(["explore", str(stand_in_run), "--out", str(out)]) == 2
    assert "refusing" in capsys.readouterr().err
    assert main(["explore", str(stand_in_run), "--out", str(out), "--allow-stand-in"]) == 0
    assert "not a measurement" in capsys.readouterr().out
    assert main(["explore", "--out", str(out)]) == 0
    assert "0 runs, 0 trials" in capsys.readouterr().out
