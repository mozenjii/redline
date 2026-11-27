"""Command-line entry point for redline.

Parsing only: each subcommand hands off to a library function, so everything the CLI can do is also
reachable from Python and testable without spawning a process.
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from redline import __version__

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
    """
    parser = build_parser()
    arguments = parser.parse_args(argv)
    if arguments.command == "demo":
        return _demo(live=arguments.live)
    if arguments.command == "run":
        return _run(arguments.config, arguments.runs_dir)
    if arguments.command == "report":
        return _report(arguments.run_dir)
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
    from redline.models.standin import MODEL_ID, CredulousStandIn
    from redline.runner import RunConfig, RunStoreError, run

    try:
        config = RunConfig.load(config_path)
    except (OSError, ValueError) as error:
        print(f"redline run: {error}", file=sys.stderr)
        return 2
    if config.model != MODEL_ID:
        print(
            f"redline run: no client for {config.model!r} yet. Only the stand-in "
            f"({MODEL_ID}) can run until a hosted model is attached.",
            file=sys.stderr,
        )
        return 2
    directory = runs_dir / config.name
    try:
        progress = run(config, CredulousStandIn(), directory)
    except (OSError, RunStoreError) as error:
        print(f"redline run: {error}", file=sys.stderr)
        return 2
    print(
        f"{config.name}: ran {progress.ran} trials; {progress.recorded} of {progress.planned} "
        f"recorded, {progress.remaining} remaining."
    )
    if progress.remaining:
        print("Run the same command again to continue.")
    print(f"Report: redline report {directory}")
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
