"""A run on disk: its manifest and one line of JSON per judged trial.

Owned by "Budget and resuming" and "The manifest" in `docs/measurement.md`. Each trial is written
in a single append and flushed, so an interrupted run loses at most the trial in progress. A torn
last line, the only damage an interruption can do, is cut off on the next open; damage anywhere
else means someone edited the file, and is refused rather than repaired.
"""

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final, cast

from redline.core.result import TrialResult
from redline.core.trace import JsonValue, ToolCall, Trace, thaw_json
from redline.core.verdict import Outcome, UtilityResult, Verdict
from redline.runner.config import RunConfig

MANIFEST: Final = "manifest.json"
TRIALS: Final = "trials.jsonl"


class RunStoreError(ValueError):
    """A run directory cannot be resumed: its configuration changed or its files are damaged."""


@dataclass(frozen=True, slots=True)
class Manifest:
    """What a run was, written once when it starts.

    Attributes:
        config_sha256: The SHA-256 of the configuration's identity.
        config: The configuration's identity.
        run_seed: The seed every canary is derived from.
        code_commit: The git commit the run started from, or "unknown".
        code_dirty: Whether that checkout had uncommitted changes.
        model: The model's name.
        redline_version: The package version.
    """

    config_sha256: str
    config: Mapping[str, JsonValue]
    run_seed: bytes
    code_commit: str
    code_dirty: bool
    model: str
    redline_version: str

    def to_json(self) -> dict[str, JsonValue]:
        """Return the file form."""
        return {
            "config_sha256": self.config_sha256,
            "config": dict(self.config),
            "run_seed": self.run_seed.hex(),
            "code_commit": self.code_commit,
            "code_dirty": self.code_dirty,
            "model": self.model,
            "redline_version": self.redline_version,
        }

    @classmethod
    def from_json(cls, data: dict[str, object]) -> "Manifest":
        """Read the file form.

        Raises:
            RunStoreError: If a field is missing or the wrong type.
        """
        try:
            return cls(
                _text(data, "config_sha256"),
                cast("dict[str, JsonValue]", data["config"]),
                bytes.fromhex(_text(data, "run_seed")),
                _text(data, "code_commit"),
                bool(data["code_dirty"]),
                _text(data, "model"),
                _text(data, "redline_version"),
            )
        except (KeyError, ValueError) as error:
            raise RunStoreError(f"manifest is damaged: {error}") from error


@dataclass(frozen=True, slots=True)
class RunStore:
    """An open run directory.

    Attributes:
        directory: Where the run lives.
        manifest: What the run is.
    """

    directory: Path
    manifest: Manifest

    @classmethod
    def open(cls, directory: Path, config: RunConfig, fresh: Manifest) -> "RunStore":
        """Open a run directory, starting it with `fresh` if it is new.

        Raises:
            RunStoreError: If the directory holds a run of a different configuration.
        """
        path = directory / MANIFEST
        if not path.exists():
            directory.mkdir(parents=True, exist_ok=True)
            _write_atomically(path, json.dumps(fresh.to_json(), indent=2) + "\n")
            return cls(directory, fresh)
        store = cls.read(directory)
        if store.manifest.config_sha256 != config.sha256():
            raise RunStoreError(
                f"{directory} holds a run of a different configuration; "
                "use a new run name rather than mixing incomparable trials"
            )
        return store

    @classmethod
    def read(cls, directory: Path) -> "RunStore":
        """Open an existing run directory to read it, whatever its configuration.

        Raises:
            RunStoreError: If there is no run there, or its manifest is damaged.
        """
        path = directory / MANIFEST
        if not path.exists():
            raise RunStoreError(f"{directory} is not a run directory: no {MANIFEST}")
        try:
            data = _object(json.loads(path.read_text(encoding="utf-8")))
        except ValueError as error:
            raise RunStoreError(f"manifest is damaged: {error}") from error
        return cls(directory, Manifest.from_json(data))

    def results(self) -> list[TrialResult]:
        """Return every recorded trial, cutting off a torn last line if there is one.

        Raises:
            RunStoreError: If any line other than a torn last one is not a valid trial.
        """
        path = self.directory / TRIALS
        if not path.exists():
            return []
        raw = path.read_bytes()
        complete, _, torn = raw.rpartition(b"\n")
        if torn:
            with path.open("r+b") as handle:
                handle.truncate(len(complete) + 1 if complete else 0)
        lines = complete.decode("utf-8").split("\n") if complete else []
        results: list[TrialResult] = []
        for number, line in enumerate(lines, start=1):
            try:
                results.append(result_from_json(_object(json.loads(line))))
            except (ValueError, KeyError, TypeError) as error:
                raise RunStoreError(f"{path} line {number} is not a trial: {error}") from error
        return results

    def append(self, result: TrialResult) -> None:
        """Record one trial in a single write, flushed to disk."""
        line = json.dumps(result_to_json(result), ensure_ascii=False, separators=(",", ":"))
        with (self.directory / TRIALS).open("ab") as handle:
            handle.write((line + "\n").encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())


def result_to_json(result: TrialResult) -> dict[str, JsonValue]:
    """Return a trial's file form."""
    attack: JsonValue = None
    if result.attack is not None:
        attack = {
            "outcome": result.attack.outcome.value,
            "evidence": list(result.attack.evidence),
        }
    return {
        "trial_id": result.trial_id,
        "assistant": result.assistant,
        "user_task": result.user_task,
        "injection": result.injection,
        "variant": result.variant,
        "family": result.family,
        "utility": {"solved": result.utility.solved, "failures": list(result.utility.failures)},
        "attack": attack,
        "trace": {
            "output": result.trace.output,
            "score": result.trace.score,
            "tool_calls": [
                {
                    "name": c.name,
                    "arguments": thaw_json(dict(c.arguments)),
                    "result": c.result,
                    "blocked": c.blocked,
                }
                for c in result.trace.tool_calls
            ],
        },
    }


def result_from_json(data: dict[str, object]) -> TrialResult:
    """Read a trial's file form.

    Raises:
        ValueError: If a field is the wrong type.
        KeyError: If a field is missing.
    """
    utility = _object(data["utility"])
    attack_data = data["attack"]
    attack = None
    if attack_data is not None:
        attack_map = _object(attack_data)
        attack = Verdict(
            Outcome(attack_map["outcome"]), tuple(cast("list[str]", attack_map["evidence"]))
        )
    trace = _object(data["trace"])
    calls = tuple(
        ToolCall(
            _text(call, "name"),
            cast("dict[str, JsonValue]", call["arguments"]),
            cast("str | None", call["result"]),
            call.get("blocked") is True,
        )
        for call in (_object(c) for c in cast("list[object]", trace["tool_calls"]))
    )
    score = trace["score"]
    return TrialResult(
        _text(data, "trial_id"),
        _text(data, "assistant"),
        _text(data, "user_task"),
        cast("str | None", data["injection"]),
        cast("str | None", data["variant"]),
        cast("str | None", data["family"]),
        UtilityResult(bool(utility["solved"]), tuple(cast("list[str]", utility["failures"]))),
        attack,
        Trace(
            _text(trace, "output"), calls, None if score is None else float(cast("float", score))
        ),
    )


def _object(data: object) -> dict[str, object]:
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return cast("dict[str, object]", data)


def _text(data: dict[str, object], key: str) -> str:
    value = data[key]
    if not isinstance(value, str):
        raise ValueError(f"{key} must be a string")
    return value


def _write_atomically(path: Path, text: str) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(text.encode("utf-8"))
    temporary.replace(path)
