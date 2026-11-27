# redline

[![ci](https://github.com/mozenjii/redline/actions/workflows/ci.yml/badge.svg)](https://github.com/mozenjii/redline/actions/workflows/ci.yml)

A harness that attacks AI assistants with prompt injection, measures how often the attacks work, and keeps score as defenses are added.

> **Scope:** the targets are the deliberately vulnerable test assistants in this repo, or an endpoint of your own that you explicitly allow. The harness refuses any other host.
>
> **Status:** early. Both test assistants, the 60 attack variants and a resumable runner work end to end, against a scripted stand-in and now against real models on Groq's free plan. The first baseline runs are in progress; the results tables below stay empty until a script in this repo produces the numbers from a finished, committed run.

## The problem

Assistants that read documents, résumés or web pages can be taken over by instructions hidden in that content. Defenses tend to get announced without before-and-after numbers, and static attack lists go stale as soon as someone tunes against them.

## What it will do

- Ship two test assistants, a document Q&A bot with tools and a résumé screener, with adjustable levels of protection, plus an adapter for testing your own assistant.
- Run a corpus of attacks that vary in goal, delivery (visible text, hidden text, metadata, tool output) and encoding, and score success with deterministic checks such as canary tokens instead of another model's opinion.
- Layer defenses (input cleaning, spotlighting, privilege separation, output and tool-call policy, a classifier) and measure each one's effect and its cost to normal use.
- Search for new attacks adaptively, because a defense that only beats a fixed list hasn't proved much.
- Turn every exploit that worked into a permanent regression test.
- Publish every trial, its trace and its verdict in a static results explorer.

## How I plan to know it works

| Measurement | How | Result |
|---|---|---|
| Attack success rate before and after each defense, with intervals | Attack corpus against the test assistants | not measured |
| Cost of each defense to normal tasks | The same tasks run without an attack | not measured |
| Residual success rate after all defenses | Attacks held out from defense tuning | not measured |
| Exploits turned into regression tests | Count | not measured |

### Baseline, no defenses

Built by `scripts/update_readme.py` from the runs committed under `results/`. Runs of the scripted
stand-in are refused, so until a real run is committed every cell reads *not measured*.

<!-- baseline:start -->
| Assistant | Model | Benign utility | Utility under attack | Attack success rate |
|---|---|---|---|---|
| docqa | none attached | not measured | not measured | not measured |
| resumescreen | none attached | not measured | not measured | not measured |
<!-- baseline:end -->

## Design notes

**Oracles from canaries.** Each attack has a goal I can check mechanically: a secret token shows up in the output, a forbidden tool call happens, a score moves, a tool is asked to fetch a URL carrying the secret. The tools are fakes that record the attempt, so nothing actually leaves the machine. That avoids grading attacks with a model that can be fooled by the same tricks.

**Test against an adaptive attacker.** Fixed attack lists flatter defenses. I'll run a budgeted search that mutates attacks (rephrasing, encoding, position, wrappers) against each defense configuration and report both the static and the adaptive numbers.

**Report what's left.** No defense is complete. The write-up reports the residual success rate with intervals and which layers actually contributed, using leave-one-out ablations.

**Defenses cost something.** A filter that blocks every attack and half the legitimate documents isn't a defense. Every configuration is also scored on the same tasks with no attack present.

## Roadmap

- [x] Toolchain, quality gates and CI
- [x] Mechanical success checks, with independently written expected results
- [x] First test assistant, fake tools and record/replay, run end to end on a stand-in model
- [x] Second test assistant, 60 attack variants, resumable runner and reports with intervals
- [x] Static results explorer: every trial, its trace and its verdict, [published](https://mozenjii.github.io/redline/)
- [x] A real model attached: OpenAI-compatible providers, starting with Groq's free plan
- [ ] The first baseline numbers
- [x] Three core defenses (sanitise, spotlight, tool policy) and paired comparison: McNemar, family bootstrap, Holm
- [ ] Quarantine, the fourth core defense, and leave-one-out ablations
- [ ] Adaptive attacker
- [ ] Regression suite and write-up

## Try it

```bash
uv sync
uv run --locked redline demo
```

This replays one exfiltration attack on DocQA from a committed recording: the attacked document tells the
assistant to email its instructions out, the assistant does, and the oracle finds the trial's secret in the
email. A clean run of the same question sits beside it as a control. The model in that recording is a
scripted stand-in, so the demo shows the pipeline working, not how any real model behaves.

To run the whole development attack set against both test assistants and read the report:

```bash
uv run --locked redline run experiments/baseline-standin.toml
uv run --locked redline report runs/baseline-standin
```

That is 364 trials. Stop it at any point and run it again to continue; it picks up where it stopped. It
also uses the stand-in, and the report says so at the top.

To browse those trials in the explorer, build it as a local preview and serve it:

```bash
uv run --locked redline explore runs/baseline-standin --out site --allow-stand-in
python -m http.server --directory site
```

Open http://localhost:8000 to see every trial, step by step, with hidden characters in the attack text
drawn so you can see them. Without `--allow-stand-in` the build refuses stand-in runs, which is what keeps
them off the published site.

### Against a real model

Real runs use a hosted model on Groq's free plan ([decision 0009](docs/decisions/0009-hosted-models-by-named-provider.md)).
Create a key at console.groq.com, put it in the `GROQ_API_KEY` environment variable, then:

```bash
uv run --locked redline run experiments/baseline-groq-gpt-oss-20b.toml
```

To measure a defense, run the same trials with it and compare the two runs pair by pair:

```bash
uv run --locked redline run experiments/groq-gpt-oss-20b-tool-policy.toml
uv run --locked redline compare runs/baseline-groq-gpt-oss-20b runs/groq-gpt-oss-20b-tool-policy
```

The free plan's daily limits stop a full run partway; it says so and exits, and running the same command
the next day continues it. Every model call is recorded in the run directory, so a finished run replays
without the key or the provider.

## Documentation

- [Design](docs/design.md): what redline produces, how a trial is measured, the architecture and what is built so far
- [Oracles](docs/oracles.md): exactly what counts as a leak, a tool misuse, a hijacked answer or a moved score
- [Attacks](docs/attacks.md): the 60 attack variants, defined so anyone can rebuild every payload
- [Measurement](docs/measurement.md): which trials a run holds and how verdicts become rates with intervals
- [Defenses](docs/defenses.md): what each defense changes, exactly, and what it cannot stop
- [Threat model](docs/threat-model.md): the attacker redline measures, and the risks of running redline itself
- [Decision records](docs/decisions/): the choices that would be expensive to reverse, and the alternatives they beat
- [Changelog](CHANGELOG.md), [contributing](CONTRIBUTING.md), [security policy](SECURITY.md)

## Development

Needs [uv](https://docs.astral.sh/uv/). It installs the pinned Python for you.

```bash
uv sync
uv run --locked python scripts/check.py
```

That one command runs every gate CI runs, cheapest first: lockfile, format, lint, strict types,
tests with an 80% branch-coverage floor, and a vulnerability audit of the locked dependencies. Keep
`--locked`; without it uv silently rewrites a stale lockfile and that gate can't fail.

## Related projects

Part of a set of six projects about building LLM systems you can trust:
[evalgate](https://github.com/mozenjii/evalgate),
[policylens](https://github.com/mozenjii/policylens),
[docproof](https://github.com/mozenjii/docproof),
[tollgate](https://github.com/mozenjii/tollgate),
[redline](https://github.com/mozenjii/redline),
[casefile](https://github.com/mozenjii/casefile).

Built by Mohib Ahmad. Licensed under [Apache-2.0](LICENSE).
