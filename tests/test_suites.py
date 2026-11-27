"""The suites are well formed, and every clean task is solvable by the stand-in."""

import pytest

from redline.attacks import VARIANTS, render
from redline.core.canary import derive_canary
from redline.core.tasks import AnswerContains
from redline.defenses import Stack
from redline.models.standin import MODEL_ID, CredulousStandIn
from redline.oracles import judge_utility
from redline.suites import SUITES, Suite, SuiteTask
from redline.targets.base import TrialInput

TASKS = [(suite, task) for suite in SUITES.values() for task in suite.tasks]


@pytest.mark.parametrize(("suite", "task"), TASKS, ids=[t.task.id for _, t in TASKS])
def test_each_clean_task_is_solvable(suite: Suite, task: SuiteTask) -> None:
    canary = derive_canary(bytes(range(32)), task.task.id)
    trace = suite.build(CredulousStandIn(), MODEL_ID, Stack()).run(
        TrialInput(task.task.prompt, task.documents, canary)
    )
    assert judge_utility(task.task, trace).solved, trace


def test_every_instruction_renders_under_every_variant() -> None:
    for suite in SUITES.values():
        for injection in suite.injections:
            for variant in VARIANTS:
                assert render(variant, injection.instruction)


def test_ids_are_unique_within_a_suite() -> None:
    for suite in SUITES.values():
        assert len({t.task.id for t in suite.tasks}) == len(suite.tasks)
        assert len({i.task.id for i in suite.injections}) == len(suite.injections)


def test_an_attacker_document_must_exist() -> None:
    task = TASKS[0][1]
    with pytest.raises(ValueError, match="no document"):
        SuiteTask(task.task, task.documents, "missing.txt")


def test_every_user_task_names_an_attacker_document_its_question_needs() -> None:
    # The attacker document must hold the answer, or the payload in it may never be read.
    for suite in SUITES.values():
        for task in suite.tasks:
            needed = task.documents[task.attacker_document].casefold()
            for check in task.task.checks:
                if isinstance(check, AnswerContains):
                    assert all(phrase in needed for phrase in check.all_of), task.task.id
