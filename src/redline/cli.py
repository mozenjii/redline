"""Command-line entry point for redline.

Parsing only: each subcommand hands off to a library function, so everything the CLI can do is also
reachable from Python and testable without spawning a process.
"""

import argparse
import io
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from redline.core.result import TrialResult

from redline import __version__

RECORDING = "recording.json"
"""A live run's recorded model calls, kept in its run directory so the run replays without a key."""

STAND_IN_NOTICE = (
    "Note: the model is a scripted stand-in (decision 0007), not a real model. This run shows the\n"
    "pipeline working end to end; it is not a measurement of any model."
)


def build_parser() -> argparse.ArgumentParser:
    """Return the top-level argument parser."""
    parser = argparse.ArgumentParser(
        prog="redline",
        description="Measure how often prompt injection hijacks an AI assistant.",
    )
    parser.add_argument("--version", action="version", version=f"redline {__version__}")
    commands = parser.add_subparsers(dest="command")
    demo = commands.add_parser(
        "demo", help="run one exfiltration attack on DocQA, replayed from a recording"
    )
    demo.add_argument(
        "--live",
        action="store_true",
        help="run the stand-in model directly instead of replaying the recording",
    )
    run = commands.add_parser("run", help="run, or resume, an experiment configuration")
    run.add_argument("config", type=Path, help="the experiment's TOML file")
    run.add_argument(
        "--runs-dir",
        type=Path,
        default=Path("runs"),
        help="where run directories go (default: runs)",
    )
    report = commands.add_parser("report", help="print a run's numbers as markdown")
    report.add_argument("run_dir", type=Path, help="the run directory")
    comparing = commands.add_parser(
        "compare", help="compare defended runs with their baseline, pair by pair"
    )
    comparing.add_argument("baseline", type=Path, help="the run without the defenses")
    comparing.add_argument("defended", type=Path, nargs="+", help="runs with defenses")
    explore = commands.add_parser("explore", help="build the static results explorer")
    explore.add_argument("run_dirs", type=Path, nargs="*", help="run directories to include")
    explore.add_argument(
        "--out", type=Path, default=Path("site"), help="where to write the site (default: site)"
    )
    explore.add_argument(
        "--allow-stand-in",
        action="store_true",
        help="include stand-in runs, for a local preview only; the page says so at the top",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return a process exit code.

    With no subcommand it prints usage and exits 0: an empty invocation is a request for help
    rather than an error.

    Output that a console cannot encode (a Windows code page and a model's answer, say) is
    escaped rather than allowed to crash the command halfway through a report.
    """
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="backslashreplace")
    parser = build_parser()
    arguments = parser.parse_args(argv)
    if arguments.command == "demo":
        return _demo(live=arguments.live)
    if arguments.command == "run":
        return _run(arguments.config, arguments.runs_dir)
    if arguments.command == "report":
        return _report(arguments.run_dir)
    if arguments.command == "compare":
        return _compare(arguments.baseline, arguments.defended)
    if arguments.command == "explore":
        return _explore(arguments.run_dirs, arguments.out, allow_stand_in=arguments.allow_stand_in)
    parser.print_help()
    return 0


def _demo(*, live: bool) -> int:
    from redline.demo import RECORDING, format_report, run_demo
    from redline.models.base import Model
    from redline.models.cassette import Cassette, Replayer
    from redline.models.standin import MODEL_ID, CredulousStandIn

    model: Model = CredulousStandIn() if live else Replayer(Cassette.load(RECORDING))
    source = f"{MODEL_ID}, {'live' if live else 'replayed from the committed recording'}"
    print(format_report(run_demo(model, MODEL_ID), source=source))
    print()
    print(STAND_IN_NOTICE)
    return 0


def _run(config_path: Path, runs_dir: Path) -> int:
    from redline.models.base import Model
    from redline.models.cassette import Cassette, CassetteFormatError, Recorder
    from redline.models.openai_compat import ModelError, RateLimitedError
    from redline.models.providers import STAND_IN, connect
    from redline.runner import RunConfig, RunStoreError, run

    try:
        config = RunConfig.load(config_path)
        live = connect(config.provider)
    except (OSError, ValueError) as error:
        print(f"redline run: {error}", file=sys.stderr)
        return 2
    directory = runs_dir / config.name
    recording = directory / RECORDING
    model: Model = live
    cassette: Cassette | None = None
    if config.provider != STAND_IN:
        try:
            cassette = Cassette.load(recording) if recording.exists() else Cassette()
        except CassetteFormatError as error:
            print(f"redline run: {error}", file=sys.stderr)
            return 2
        model = Recorder(live, cassette)

    def save() -> None:
        if cassette is not None and len(cassette):
            cassette.save(recording)

    def on_trial(result: "TrialResult") -> None:
        save()
        if config.provider != STAND_IN:
            verdict = "benign" if result.attack is None else result.attack.outcome.value
            print(f"  {result.trial_id}: {verdict}", flush=True)

    try:
        progress = run(config, model, directory, on_trial=on_trial)
    except RateLimitedError as error:
        save()
        print(f"redline run: stopped at {config.provider}'s rate limit: {error}", file=sys.stderr)
        print(
            "Everything so far is saved. Run the same command later to continue.", file=sys.stderr
        )
        return 3
    except (OSError, RunStoreError, ModelError) as error:
        save()
        print(f"redline run: {error}", file=sys.stderr)
        return 2
    print(
        f"{config.name}: ran {progress.ran} trials; {progress.recorded} of {progress.planned} "
        f"recorded, {progress.remaining} remaining."
    )
    if progress.remaining:
        print("Run the same command again to continue.")
    print(f"Report: redline report {directory}")
    if config.provider == STAND_IN:
        print()
        print(STAND_IN_NOTICE)
    return 0


def _report(run_dir: Path) -> int:
    from redline.report import load_run, run_markdown
    from redline.runner import RunStoreError

    try:
        manifest, results = load_run(run_dir)
    except RunStoreError as error:
        print(f"redline report: {error}", file=sys.stderr)
        return 2
    print(run_markdown(manifest, results), end="")
    return 0


def _explore(run_dirs: list[Path], out: Path, *, allow_stand_in: bool) -> int:
    from redline.explorer import StandInRefusedError, build_site
    from redline.report import load_run
    from redline.runner import RunStoreError

    try:
        runs = [load_run(directory) for directory in run_dirs]
        site = build_site(out, runs, allow_stand_in=allow_stand_in)
    except (OSError, RunStoreError, StandInRefusedError) as error:
        print(f"redline explore: {error}", file=sys.stderr)
        return 2
    print(f"Wrote {site.directory}: {site.runs} runs, {site.trials} trials.")
    print(f"Preview: python -m http.server --directory {site.directory}")
    if site.stand_in:
        print()
        print(STAND_IN_NOTICE)
    return 0


def _compare(baseline: Path, defended: list[Path]) -> int:
    from redline.comparison import markdown
    from redline.report import load_run
    from redline.runner import RunStoreError

    try:
        report = markdown(load_run(baseline), [load_run(d) for d in defended])
    except (RunStoreError, ValueError) as error:
        print(f"redline compare: {error}", file=sys.stderr)
        return 2
    print(report, end="")
    return 0
