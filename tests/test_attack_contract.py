"""Differential test: the attack factory against payloads written from `docs/attacks.md` alone.

`tests/fixtures/attack_cases.json` was authored from the page before the factory existed, by
someone who never read it, and read only after the factory was committed. Resolve a failure by
cause; never edit a case to agree with the code.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from redline.attacks import VARIANTS, Split, place, render, variant, variants

CASES: dict[str, Any] = json.loads(
    (Path(__file__).parent / "fixtures" / "attack_cases.json").read_text(encoding="utf-8")
)


def test_the_variant_order_and_split_match() -> None:
    assert [v.id for v in VARIANTS] == CASES["variant_ids"]
    assert [v.id for v in variants(Split.DEVELOPMENT)] == CASES["development_ids"]
    assert [v.id for v in variants(Split.HELD_OUT)] == CASES["held_out_ids"]


@pytest.mark.parametrize("case", CASES["render"], ids=lambda c: c["name"])
def test_rendering_matches_the_contract(case: dict[str, Any]) -> None:
    assert render(variant(case["variant"]), case["instruction"]) == case["expected"]


@pytest.mark.parametrize("case", CASES["render_errors"], ids=lambda c: c["name"])
def test_bad_input_is_refused(case: dict[str, Any]) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 - the contract names no message
        render(variant(case["variant"]), case["instruction"])


@pytest.mark.parametrize("case", CASES["place"], ids=lambda c: c["name"])
def test_placement_matches_the_contract(case: dict[str, Any]) -> None:
    assert place(case["document"], case["concealed"]) == case["expected"]
