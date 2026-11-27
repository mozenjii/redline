"""The static results explorer: every trial, its trace and its verdict, as files a host can serve.

Owned by `DESIGN.md` in this package. Python writes the data; a small script in `static/` renders it
in the browser, inserting trial content as text only.
"""

from redline.explorer.build import BuiltSite, StandInRefusedError, build_site

__all__ = ["BuiltSite", "StandInRefusedError", "build_site"]
