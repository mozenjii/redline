"""Turning verdicts into rates with honest intervals.

Owned by `docs/measurement.md`. Pure functions over counts and trial results; reading and writing
runs belongs to the runner, and formatting belongs to the report.
"""

from redline.stats.intervals import Z_95, Interval, wilson
from redline.stats.tally import Rate, Tally, tally

__all__ = ["Z_95", "Interval", "Rate", "Tally", "tally", "wilson"]
