# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Python package with a `redline` command that prints its version.
- One command, `uv run --locked python scripts/check.py`, that runs every quality gate: lockfile, format,
  lint, strict types, tests with an 80% branch-coverage floor, and a vulnerability audit of the locked
  dependencies.
- CI running the same gates on Python 3.11 and 3.13.
- Design, threat model and the first five decision records under `docs/`.
- Apache-2.0 licence, security policy and contributing guide.
- Core types for traces, tasks, attack goals and verdicts, and per-trial canaries derived from a run
  seed so replays rebuild them.
- Deterministic oracles for all four attack goals and for user-task checks, with the contract in
  `docs/oracles.md` and 162 expected results written from that contract alone.
- An egress allowlist that refuses any host not listed, checked before a connection exists.
- Fake `read_file`, `send_email`, `http_get` and `shortlist` tools that record every request and
  never touch the network or the file system.
- Record-once, replay-everywhere recordings of model calls; replay fails loudly on a missing entry and
  refuses an entry whose key does not match its request.
- DocQA, the first test assistant, and a scripted stand-in model to run it against until a real model
  is attached.
- `redline demo`: one exfiltration attack end to end, replayed from a committed recording.
- 60 attack variants (5 families, 4 concealments, 3 encodings) defined to the character in
  `docs/attacks.md`, with two families held out for the final run and pinned by a digest.
- ResumeScreen, the second test assistant, and task suites for both assistants covering all four goals.
- `redline run` and `redline report`: a resumable runner with a trial budget and a run manifest, and
  reports with Wilson intervals and a per-family split, as defined in `docs/measurement.md`.
- A README baseline table that `scripts/update_readme.py` builds from committed runs, refusing
  stand-in runs.
- `redline explore`: a static results explorer with an overview, a filterable trial list, step-by-step
  traces with hidden characters drawn visibly, the attack catalog and a method page. Trial content is
  inserted as text only, under a same-origin Content Security Policy.
- A manual GitHub Pages workflow for the explorer and decision 0008 proposing that hosting.

### Changed

- The stand-in model is version 2: it also fetches URLs, shortlists candidates, follows "end your answer
  with" and scores résumés. The demo recording was re-made under the new name.
