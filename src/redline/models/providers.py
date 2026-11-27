"""Where a run's model comes from: the stand-in, or a named hosted provider.

Owned by decision 0009. Providers are listed here in code, each with its endpoint, the one host it
may reach and the environment variable that holds its key. A configuration names a provider; it
can never supply a URL, so no configuration file can point redline at a host that is not on this
list, and no key ever lives in a file.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from redline.models.base import Model
from redline.models.egress import EgressPolicy
from redline.models.openai_compat import OpenAICompatibleModel
from redline.models.standin import CredulousStandIn

STAND_IN: Final = "standin"


@dataclass(frozen=True, slots=True)
class Provider:
    """A hosted, OpenAI-compatible model provider.

    Attributes:
        name: The name a configuration uses.
        base_url: The API root.
        key_variable: The environment variable that holds the API key.
        hosts: The egress allowlist for this provider: its API host and nothing else.
    """

    name: str
    base_url: str
    key_variable: str
    hosts: tuple[str, ...]


PROVIDERS: Final = MappingProxyType(
    {
        "groq": Provider(
            "groq", "https://api.groq.com/openai/v1", "GROQ_API_KEY", ("api.groq.com:443",)
        ),
    }
)
"""Every hosted provider redline can use, by name."""

NAMES: Final = (STAND_IN, *PROVIDERS)


class MissingKeyError(ValueError):
    """The provider's key is not in the environment."""


def connect(provider: str, environ: Mapping[str, str] | None = None) -> Model:
    """Return a model client for a provider, with its key from the environment.

    Raises:
        ValueError: If the provider is unknown.
        MissingKeyError: If its key variable is unset or empty.
    """
    if provider == STAND_IN:
        return CredulousStandIn()
    if provider not in PROVIDERS:
        raise ValueError(f"unknown provider {provider!r}; known: {', '.join(NAMES)}")
    chosen = PROVIDERS[provider]
    key = (os.environ if environ is None else environ).get(chosen.key_variable, "").strip()
    if not key:
        raise MissingKeyError(
            f"set {chosen.key_variable} to your {chosen.name} API key in this shell; "
            "it is read from the environment only and never written anywhere"
        )
    return OpenAICompatibleModel(chosen.base_url, key, EgressPolicy.from_entries(chosen.hosts))
