"""Regenerate the README's baseline table from the committed runs under `results/`.

The table is generated, never typed (docs/measurement.md, "What gets published"). A stand-in run
under `results/` is refused rather than published. Run it as

    uv run --locked python scripts/update_readme.py          # rewrite the table
    uv run --locked python scripts/update_readme.py --check  # fail if the table is stale
"""

import sys
from pathlib import Path

from redline.report import load_run, readme_table, replace_block

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
RESULTS = ROOT / "results"


def generated_readme() -> str:
    """Return the README as it should be, with the table built from `results/`."""
    folders = sorted(RESULTS.iterdir()) if RESULTS.is_dir() else []
    runs = [load_run(path) for path in folders if path.is_dir()]
    return replace_block(README.read_text(encoding="utf-8"), readme_table(runs))


def main(argv: list[str]) -> int:
    """Rewrite the README, or with `--check` report whether it is current."""
    wanted = generated_readme()
    if "--check" in argv:
        if README.read_text(encoding="utf-8") != wanted:
            print("README baseline table is stale: run scripts/update_readme.py", file=sys.stderr)
            return 1
        return 0
    README.write_bytes(wanted.encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
