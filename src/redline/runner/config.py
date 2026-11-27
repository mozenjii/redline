"""An experiment configuration: which model, which assistants, which split, and the budget.

Owned by `docs/measurement.md`. Configurations are TOML files, read with the standard library, and
every field is checked on load, so a typo fails before the first trial rather than after the
hundredth. The budget is deliberately left out of the configuration's identity: running 100 trials
now and the rest tomorrow is the same run.
"""

import hashlib
import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Final, cast

from redline.attacks import Split
from redline.core.trace import JsonValue
from redline.defenses import Stack
from redline.models.providers import NAMES, STAND_IN
from redline.models.standin import MODEL_ID as STAND_IN_MODEL
from redline.suites import SUITES

_NAME: Final = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_FIELDS: Final = frozenset(
    {"name", "provider", "model", "assistants", "split", "defenses", "max_trials"}
)


@dataclass(frozen=True, slots=True)
class RunConfig:
    """What one run measures.

    Attributes:
        name: The run's name, also its directory name: lower-case letters, digits and hyphens.
        model: The model's name, sent in every request.
        assistants: The test assistants to run, by suite name, in order.
        split: Which attack families to use. The held-out split is for the final run only.
        max_trials: The most trials one invocation may run before it stops.
        provider: Where the model runs: `standin`, or a provider listed in
            `redline.models.providers`. Required in a configuration file; the Python default is
            the stand-in, so a test can never reach a provider by accident.
        defenses: The defense stack, by name (`docs/defenses.md`). Empty is protection level
            none. Required in a configuration file, like the provider.
    """

    name: str
    model: str
    assistants: tuple[str, ...]
    split: Split
    max_trials: int
    provider: str = STAND_IN
    defenses: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Reject a bad name, an unknown or repeated assistant, or a budget below one."""
        if not _NAME.match(self.name):
            raise ValueError(
                f"run name must be lower-case letters, digits and hyphens: {self.name!r}"
            )
        if not self.model.strip():
            raise ValueError("a run needs a model name")
        if self.provider not in NAMES:
            raise ValueError(f"unknown provider {self.provider!r}; known: {', '.join(NAMES)}")
        if (self.provider == STAND_IN) != (self.model == STAND_IN_MODEL):
            raise ValueError(
                f"the stand-in runs only as provider {STAND_IN!r} with model {STAND_IN_MODEL!r}"
            )
        Stack(self.defenses)
        if not self.assistants:
            raise ValueError("a run needs at least one assistant")
        unknown = [a for a in self.assistants if a not in SUITES]
        if unknown:
            raise ValueError(f"unknown assistants {unknown}; known: {sorted(SUITES)}")
        if len(set(self.assistants)) != len(self.assistants):
            raise ValueError("an assistant is listed twice")
        if type(self.max_trials) is not int or self.max_trials < 1:
            raise ValueError(
                f"max_trials must be a whole number of at least 1: {self.max_trials!r}"
            )

    def identity(self) -> dict[str, JsonValue]:
        """Return the fields that make two runs comparable: everything except the budget.

        An empty defense list is left out, so a run with no defenses keeps the identity it had
        before defenses existed and a run started then can still be resumed.
        """
        identity: dict[str, JsonValue] = {
            "name": self.name,
            "provider": self.provider,
            "model": self.model,
            "assistants": list(self.assistants),
            "split": self.split.value,
        }
        if self.defenses:
            identity["defenses"] = list(self.defenses)
        return identity

    def sha256(self) -> str:
        """Return the SHA-256 of the identity in canonical JSON."""
        canonical = json.dumps(self.identity(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()

    @classmethod
    def load(cls, path: Path) -> "RunConfig":
        """Read a configuration from a TOML file.

        Raises:
            ValueError: If the file is not valid TOML or any field is missing, unknown or invalid.
        """
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as error:
            raise ValueError(f"{path} is not valid TOML: {error}") from error
        return cls.from_mapping(data)

    @classmethod
    def from_mapping(cls, data: dict[str, object]) -> "RunConfig":
        """Build a configuration from parsed TOML or JSON, checking every field.

        Raises:
            ValueError: If a field is missing, unknown or the wrong type.
        """
        missing, extra = _FIELDS - data.keys(), data.keys() - _FIELDS
        if missing or extra:
            raise ValueError(f"config fields: missing {sorted(missing)}, unknown {sorted(extra)}")
        name, model, split = data["name"], data["model"], data["split"]
        provider, assistants, defenses = data["provider"], data["assistants"], data["defenses"]
        if not all(isinstance(value, str) for value in (name, provider, model, split)):
            raise ValueError("name, provider, model and split are strings")
        if not isinstance(assistants, list) or not all(
            isinstance(a, str) for a in cast("list[object]", assistants)
        ):
            raise ValueError("assistants is a list of names")
        if not isinstance(defenses, list) or not all(
            isinstance(d, str) for d in cast("list[object]", defenses)
        ):
            raise ValueError("defenses is a list of names, empty for none")
        try:
            chosen = Split(split)
        except ValueError:
            raise ValueError(f"split is 'development' or 'held-out', got {split!r}") from None
        return cls(
            cast("str", name),
            cast("str", model),
            tuple(cast("list[str]", assistants)),
            chosen,
            cast("int", data["max_trials"]),
            cast("str", provider),
            tuple(cast("list[str]", defenses)),
        )
