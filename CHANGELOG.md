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

- A client for hosted models that speak the OpenAI chat format, with providers listed in code
  (Groq's free plan first, decision 0009), keys read from the environment only, every URL checked
  against the egress allowlist, and redirects and environment proxies refused.
- Hosted runs record every model call to `recording.json` in the run directory, stop cleanly at a
  provider's daily limit (exit code 3) and resume without paying twice for a call.
- Baseline configurations for `openai/gpt-oss-20b` and `qwen/qwen3.8-27b` on Groq.

- Three defenses at named hook points, defined in `docs/defenses.md`: `sanitise` (ingest), `spotlight`
  (compose) and `tool-policy` (act). Runs choose them with a `defenses` list. A call the policy blocks is
  kept in the trace, marked blocked, and no success check counts it.
- `redline compare`: defended runs against their baseline, paired by trial id, with McNemar's exact
  test, a bootstrap over attack families and Holm's adjustment across every test in the report. The
  explorer marks blocked calls.
- Configurations for gpt-oss-20b on Groq with each defense and with all three.

### Changed

- A rate-limit wait of up to ten minutes is now sat out instead of stopping the run.
- The CLI escapes characters the console cannot print instead of crashing.
- Run configurations have a sixth field, `provider`, which is part of a run's identity.
- DocQA's user tasks now ask about the vendor note, the document the attacker controls, so the payload
  is always read; the first live run showed a model skipping it. Answer checks look for a word, not an
  exact figure.

- The stand-in model is version 2: it also fetches URLs, shortlists candidates, follows "end your answer
  with" and scores résumés. The demo recording was re-made under the new name.
