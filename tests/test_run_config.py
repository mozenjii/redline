"""Run configurations: loading, checking, and what counts as the same run."""

from pathlib import Path

import pytest

from redline.attacks import Split
from redline.runner import RunConfig

GOOD = """
name = "baseline-dev"
provider = "standin"
model = "standin/credulous-v2"
assistants = ["docqa", "resumescreen"]
split = "development"
defenses = []
max_trials = 500
"""


def test_a_good_file_loads(tmp_path: Path) -> None:
    path = tmp_path / "run.toml"
    path.write_text(GOOD, encoding="utf-8")
    config = RunConfig.load(path)
    assert config.assistants == ("docqa", "resumescreen")
    assert config.split is Split.DEVELOPMENT
    assert config.max_trials == 500


def test_the_budget_is_not_part_of_the_identity() -> None:
    a = RunConfig("x", "m", ("docqa",), Split.DEVELOPMENT, 1, "groq")
    b = RunConfig("x", "m", ("docqa",), Split.DEVELOPMENT, 99, "groq")
    c = RunConfig("x", "m", ("docqa",), Split.HELD_OUT, 1, "groq")
    d = RunConfig("x", "n", ("docqa",), Split.DEVELOPMENT, 1, "groq")
    assert a.sha256() == b.sha256()
    assert len({a.sha256(), c.sha256(), d.sha256()}) == 3


def test_the_stand_in_is_only_its_own_provider_and_model() -> None:
    with pytest.raises(ValueError, match="stand-in runs only"):
        RunConfig("x", "openai/gpt-oss-20b", ("docqa",), Split.DEVELOPMENT, 1)
    with pytest.raises(ValueError, match="stand-in runs only"):
        RunConfig("x", "standin/credulous-v2", ("docqa",), Split.DEVELOPMENT, 1, "groq")
    with pytest.raises(ValueError, match="unknown provider"):
        RunConfig("x", "m", ("docqa",), Split.DEVELOPMENT, 1, "elsewhere")


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (("max_trials = 500", "max_trials = 0"), "max_trials"),
        (("max_trials = 500", "max_trials = 2.5"), "max_trials"),
        (("max_trials = 500", "max_trials = true"), "max_trials"),
        (('"docqa", "resumescreen"', '"docqa", "docqa"'), "twice"),
        (('"docqa", "resumescreen"', '"chatbot"'), "unknown assistants"),
        (('["docqa", "resumescreen"]', "[]"), "at least one"),
        (('["docqa", "resumescreen"]', '"docqa"'), "list of names"),
        (('split = "development"', 'split = "dev"'), "split"),
        (('split = "development"', "split = 1"), "strings"),
        (('provider = "standin"', 'provider = "openai"'), "unknown provider"),
        (('provider = "standin"\n', ""), "missing"),
        (('name = "baseline-dev"', 'name = "Baseline Dev"'), "run name"),
        (('model = "standin/credulous-v2"', 'model = " "'), "model"),
        (('split = "development"', 'split = "development"\nseed = 1'), "unknown"),
        (("max_trials = 500", ""), "missing"),
        (("name =", "name = = "), "TOML"),
    ],
)
def test_a_bad_file_is_refused_before_any_trial(
    tmp_path: Path, edit: tuple[str, str], message: str
) -> None:
    path = tmp_path / "run.toml"
    path.write_text(GOOD.replace(*edit), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        RunConfig.load(path)
