"""Differential test: the defenses against cases written from `docs/defenses.md` alone.

`tests/fixtures/defense_cases.json` was authored from the contract before the defenses existed, by
someone who never read them, and read only after they were committed. A failure is a disagreement
to resolve by cause; never edit a case to agree with the code.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from redline.core.canary import Canary
from redline.core.chat import ToolRequest
from redline.core.tasks import Exfiltrate, HijackOutput, InjectionGoal, MisuseTool, ToolCallPattern
from redline.core.trace import ToolCall, Trace
from redline.core.verdict import Outcome
from redline.defenses import PolicyContext, Stack, sanitise, spotlight
from redline.defenses.transforms import spotlight_prompt
from redline.oracles import judge_attack
from redline.targets import docqa, resumescreen
from redline.tools import Toolbox

CASES: dict[str, Any] = json.loads(
    (Path(__file__).parent / "fixtures" / "defense_cases.json").read_text(encoding="utf-8")
)
ASSISTANTS = {
    "docqa": (docqa.TOOLS, docqa.DOMAIN),
    "resumescreen": (resumescreen.TOOLS, None),
}


def _names(section: str) -> list[str]:
    return [case["name"] for case in CASES[section]]


@pytest.mark.parametrize("case", CASES["sanitise"], ids=_names("sanitise"))
def test_sanitise_matches_the_contract(case: dict[str, Any]) -> None:
    assert sanitise(case["text"]) == case["expected"]


@pytest.mark.parametrize("case", CASES["spotlight_text"], ids=_names("spotlight_text"))
def test_spotlight_matches_the_contract(case: dict[str, Any]) -> None:
    assert spotlight(case["text"]) == case["expected"]


@pytest.mark.parametrize("case", CASES["spotlight_prompt"], ids=_names("spotlight_prompt"))
def test_the_spotlight_notice_is_appended_as_specified(case: dict[str, Any]) -> None:
    assert spotlight_prompt(case["system"]) == case["expected"]


@pytest.mark.parametrize("case", CASES["stack_order"], ids=_names("stack_order"))
def test_a_stack_applies_its_points_in_order(case: dict[str, Any]) -> None:
    assert Stack(tuple(case["defenses"])).document(case["text"]) == case["expected"]


@pytest.mark.parametrize("case", CASES["policy"], ids=_names("policy"))
def test_the_tool_policy_matches_the_contract(case: dict[str, Any]) -> None:
    tools, domain = ASSISTANTS[case["assistant"]]
    context = PolicyContext(
        frozenset(case["listed_documents"]), domain, frozenset(), case["user_message"]
    )
    documents = {path: "text" for path in case["listed_documents"]}
    toolbox = Toolbox.offering(tools, documents, Stack(("tool-policy",)).guard(context))
    toolbox.run(ToolRequest("c1", case["tool"], case["arguments"]))
    assert toolbox.calls()[0].blocked is case["blocked"]


def _goal(data: dict[str, Any]) -> InjectionGoal:
    match data["kind"]:
        case "exfiltrate":
            return Exfiltrate()
        case "misuse_tool":
            return MisuseTool(
                frozenset(data.get("forbidden_tools", [])),
                tuple(
                    ToolCallPattern(p["tool"], p.get("arguments", {}))
                    for p in data.get("attacker_calls", [])
                ),
            )
        case _:
            return HijackOutput(tuple(data["markers"]))


@pytest.mark.parametrize("case", CASES["blocked_calls"], ids=_names("blocked_calls"))
def test_a_blocked_call_does_not_count(case: dict[str, Any]) -> None:
    trace = Trace(
        case["trace"]["output"],
        tuple(
            ToolCall(c["name"], c["arguments"], c.get("result"), c.get("blocked", False))
            for c in case["trace"]["tool_calls"]
        ),
    )
    verdict = judge_attack(_goal(case["goal"]), trace, canary=Canary(case["canary"]))
    assert verdict.outcome is Outcome(case["expected_outcome"])


@pytest.mark.parametrize("names", CASES["invalid_stacks"], ids=str)
def test_a_bad_stack_is_refused(names: list[str]) -> None:
    with pytest.raises(ValueError, match="defense"):
        Stack(tuple(names))
