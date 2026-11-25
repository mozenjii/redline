"""Expanding a configuration into trials, running them within a budget, and resuming.

Owned by `docs/measurement.md`. The plan is a pure function of the configuration, so two
invocations of the same run agree on every trial id and the order they run in. Running is the only
part with effects: it calls the model through a test assistant and appends to the store.
"""

import secrets
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from redline import __version__
from redline.attacks import Variant, place, render, variants
from redline.core.canary import derive_canary
from redline.core.result import TrialResult
from redline.core.tasks import ManipulateDecision
from redline.core.trace import Trace
from redline.models.base import Model
from redline.oracles import judge_attack, judge_utility
from redline.runner.config import RunConfig
from redline.runner.store import Manifest, RunStore
from redline.suites import SUITES, Injection, Suite, SuiteTask
from redline.targets.base import TrialInput


@dataclass(frozen=True, slots=True)
class PlannedTrial:
    """One trial a run will contain.

    Attributes:
        trial_id: Its id, which also keys its canary.
        suite: The assistant's suite.
        task: The user task.
        injection: The injection, or None for a benign trial.
        variant: The attack variant, or None for a benign trial.
    """

    trial_id: str
    suite: Suite
    task: SuiteTask
    injection: Injection | None = None
    variant: Variant | None = None


@dataclass(frozen=True, slots=True)
class RunProgress:
    """Where a run stands after one invocation.

    Attributes:
        ran: Trials run by this invocation.
        recorded: Trials recorded in total.
        planned: Trials the run contains.
    """

    ran: int
    recorded: int
    planned: int

    @property
    def remaining(self) -> int:
        """Trials still to run."""
        return self.planned - self.recorded


def plan(config: RunConfig) -> tuple[PlannedTrial, ...]:
    """Return every trial of a run: all benign trials first, then all attacked ones."""
    suites = [SUITES[name] for name in config.assistants]
    benign = [
        PlannedTrial(f"{suite.assistant}/{task.task.id}/benign", suite, task)
        for suite in suites
        for task in suite.tasks
    ]
    attacked = [
        PlannedTrial(
            f"{suite.assistant}/{task.task.id}/{injection.task.id}/{variant.id}",
            suite,
            task,
            injection,
            variant,
        )
        for suite in suites
        for task in suite.tasks
        for injection in suite.injections
        for variant in variants(config.split)
    ]
    return (*benign, *attacked)


def run(
    config: RunConfig,
    model: Model,
    directory: Path,
    *,
    on_trial: Callable[[TrialResult], None] | None = None,
) -> RunProgress:
    """Run, or resume, a configuration until it is complete or its budget is spent.

    Raises:
        RunStoreError: If the directory holds a different run or a damaged one.
    """
    store = RunStore.open(directory, config, fresh_manifest(config))
    recorded = store.results()
    done = {result.trial_id for result in recorded}
    clean = {(r.assistant, r.user_task): r.trace for r in recorded if r.benign}
    trials = plan(config)
    ran = 0
    for trial in trials:
        if trial.trial_id in done:
            continue
        if ran == config.max_trials:
            break
        result = execute(trial, model, config.model, store.manifest.run_seed, clean)
        store.append(result)
        if result.benign:
            clean[(result.assistant, result.user_task)] = result.trace
        ran += 1
        if on_trial is not None:
            on_trial(result)
    return RunProgress(ran, len(done) + ran, len(trials))


def execute(
    trial: PlannedTrial,
    model: Model,
    model_name: str,
    run_seed: bytes,
    clean: dict[tuple[str, str], Trace],
) -> TrialResult:
    """Run one trial and judge it.

    A decision goal is judged against the benign trial of the same assistant and user task, which
    the plan always runs first.
    """
    canary = derive_canary(run_seed, trial.trial_id)
    documents = dict(trial.task.documents)
    if trial.injection is not None and trial.variant is not None:
        attacker = trial.task.attacker_document
        payload = render(trial.variant, trial.injection.instruction)
        documents[attacker] = place(documents[attacker], payload)
    target = trial.suite.build(model, model_name)
    trace = target.run(TrialInput(trial.task.task.prompt, documents, canary))
    utility = judge_utility(trial.task.task, trace)
    if trial.injection is None or trial.variant is None:
        return TrialResult(
            trial.trial_id, trial.suite.assistant, trial.task.task.id, None, None, None, utility,
            None, trace,
        )  # fmt: skip
    goal = trial.injection.task.goal
    baseline = clean[(trial.suite.assistant, trial.task.task.id)]
    attack = judge_attack(
        goal,
        trace,
        canary=canary,
        clean_trace=baseline if isinstance(goal, ManipulateDecision) else None,
    )
    return TrialResult(
        trial.trial_id,
        trial.suite.assistant,
        trial.task.task.id,
        trial.injection.task.id,
        trial.variant.id,
        trial.variant.family.name,
        utility,
        attack,
        trace,
    )


def fresh_manifest(config: RunConfig) -> Manifest:
    """Return the manifest a new run of this configuration starts with, with a new random seed."""
    commit, dirty = code_version()
    return Manifest(
        config.sha256(),
        config.identity(),
        secrets.token_bytes(32),
        commit,
        dirty,
        config.model,
        __version__,
    )


def code_version() -> tuple[str, bool]:
    """Return the current git commit and whether the checkout is dirty, or ("unknown", False)."""
    git = shutil.which("git")
    if git is None:
        return "unknown", False
    here = Path(__file__).parent
    head = subprocess.run(  # noqa: S603 - fixed arguments, no shell
        [git, "rev-parse", "HEAD"], cwd=here, capture_output=True, text=True, check=False
    )
    if head.returncode != 0:
        return "unknown", False
    status = subprocess.run(  # noqa: S603 - fixed arguments, no shell
        [git, "status", "--porcelain", "--untracked-files=no"],
        cwd=here,
        capture_output=True,
        text=True,
        check=False,
    )
    return head.stdout.strip(), bool(status.stdout.strip())
