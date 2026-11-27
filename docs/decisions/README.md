# Decision records

Short records of the choices that would be expensive to reverse, with the alternatives and why they lost.
A superseded record stays, marked superseded, with a link to the one that replaced it.

| # | Decision | Status |
|---|---|---|
| [0001](0001-python-uv-toolchain.md) | Python with uv, ruff, pyright and pytest | accepted, built |
| [0002](0002-deterministic-oracles.md) | Decide attack success with deterministic checks, not a judge model | accepted |
| [0003](0003-fake-tools-record-calls.md) | Tools are fakes that record calls; the harness has no network surface | accepted |
| [0004](0004-paired-trials.md) | Measure usefulness on the same tasks, with and without an attack | accepted |
| [0005](0005-record-replay-cassettes.md) | Record every model call once and replay it everywhere else | accepted |
| [0006](0006-seeded-canaries.md) | Derive each trial's canary from a run seed, so replays rebuild it | accepted |
| [0007](0007-stand-in-model.md) | Build the pipeline against a scripted stand-in until a model is attached; never report its runs | accepted |
| [0008](0008-explorer-on-github-pages.md) | Host the results explorer as a static site on GitHub Pages | accepted, built |
| [0009](0009-hosted-models-by-named-provider.md) | Reach hosted models through named providers, starting with Groq's free plan | accepted |
