"""A live-provider run through the CLI, offline: rate limits, recording, resuming and replay."""

from dataclasses import dataclass, field
from pathlib import Path

import pytest

from redline.cli import RECORDING, main
from redline.core.chat import ChatRequest, ChatResponse
from redline.models import providers
from redline.models.cassette import Cassette
from redline.models.openai_compat import RateLimitedError
from redline.models.standin import CredulousStandIn
from redline.report import load_run

CONFIG = """
name = "live"
provider = "groq"
model = "openai/gpt-oss-20b"
assistants = ["resumescreen"]
split = "development"
defenses = []
max_trials = 1000
"""


@dataclass
class FlakyProvider:
    """Answers like the stand-in, but hits a daily limit after `allowed` calls."""

    allowed: int
    calls: list[ChatRequest] = field(default_factory=list[ChatRequest])

    def chat(self, request: ChatRequest) -> ChatResponse:
        """Answer, or raise the daily limit once the allowance is used up."""
        if len(self.calls) >= self.allowed:
            raise RateLimitedError("rate limited (HTTP 429); asked to wait 86400s", 86400.0)
        self.calls.append(request)
        return CredulousStandIn().chat(request)


def _use(monkeypatch: pytest.MonkeyPatch, model: FlakyProvider) -> None:
    def connect(provider: str) -> FlakyProvider:
        assert provider == "groq"
        return model

    monkeypatch.setattr(providers, "connect", connect)


def test_a_rate_limit_stops_the_run_and_a_rerun_finishes_it_without_repaying(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "live.toml"
    config.write_text(CONFIG, encoding="utf-8")
    runs = tmp_path / "runs"
    first = FlakyProvider(allowed=40)
    _use(monkeypatch, first)
    assert main(["run", str(config), "--runs-dir", str(runs)]) == 3
    err = capsys.readouterr().err
    assert "stopped at groq's rate limit" in err
    assert "86400" in err
    recorded = Cassette.load(runs / "live" / RECORDING)
    assert len(recorded) == 40
    _, partial = load_run(runs / "live")
    assert 0 < len(partial) < 146

    second = FlakyProvider(allowed=10_000)
    _use(monkeypatch, second)
    assert main(["run", str(config), "--runs-dir", str(runs)]) == 0
    out = capsys.readouterr().out
    assert "146 of 146 recorded, 0 remaining." in out
    assert "not a measurement" not in out
    # The interrupted trial's earlier calls came from the recording, not the provider.
    assert len(second.calls) == len(Cassette.load(runs / "live" / RECORDING)) - 40

    replay_only = FlakyProvider(allowed=0)
    _use(monkeypatch, replay_only)
    assert main(["run", str(config), "--runs-dir", str(runs)]) == 0
    assert replay_only.calls == []


def test_a_damaged_recording_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "live.toml"
    config.write_text(CONFIG, encoding="utf-8")
    (tmp_path / "runs" / "live").mkdir(parents=True)
    (tmp_path / "runs" / "live" / RECORDING).write_text("{}", encoding="utf-8")
    _use(monkeypatch, FlakyProvider(allowed=10))
    assert main(["run", str(config), "--runs-dir", str(tmp_path / "runs")]) == 2
    assert "not a redline-cassette" in capsys.readouterr().err
