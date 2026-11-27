"""Which code a run came from: the git commit and whether the checkout had uncommitted changes.

Owned by "The manifest" in `docs/measurement.md`. The one place redline runs another program. It
runs git by its resolved path with fixed arguments and no shell, which is why this file alone is
exempt from the subprocess lint rule in `pyproject.toml`. Anything unexpected means "unknown",
never an error: a run outside a checkout is still a run.
"""

import shutil
import subprocess
from pathlib import Path

UNKNOWN = ("unknown", False)


def code_version(where: Path | None = None) -> tuple[str, bool]:
    """Return the git commit at `where` and whether it is dirty, or ("unknown", False).

    `where` defaults to this package's own directory, so the answer is about redline's code, not
    about whichever directory the command was started from.
    """
    git = shutil.which("git")
    if git is None:
        return UNKNOWN
    here = where or Path(__file__).parent
    head = _git(git, here, "rev-parse", "HEAD")
    if head is None:
        return UNKNOWN
    status = _git(git, here, "status", "--porcelain", "--untracked-files=no")
    return head, bool(status)


def _git(git: str, where: Path, *arguments: str) -> str | None:
    done = subprocess.run([git, *arguments], cwd=where, capture_output=True, text=True, check=False)
    return done.stdout.strip() if done.returncode == 0 else None
