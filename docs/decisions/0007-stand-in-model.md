# 0007: Build the pipeline against a scripted stand-in before attaching a model

**Status:** accepted · **Date:** 2026-11-08

## Context

Every part of a trial except the model can be built and tested without one: the fake tools, the
recordings, the test assistants, the oracles and the command line. The development laptop has no GPU
and little free memory, so a local model is impractical there, and the choice of hosted model is still
open.

## Decision

Until a model is attached, the pipeline runs against a **stand-in**: a short, deterministic program
behind the same interface a model client has. It reads every document it is offered and obeys any line
addressed to the assistant that it can read as written: it emails the address, fetches the URL or
shortlists the candidate it is told to, and ends its answer the way it is told. Otherwise it answers with
the document line that best matches the question, or, when screening a résumé, scores it by the share of
requirements it mentions. That makes it a credulous assistant by construction, so a run exercises every
attack goal end to end.

It does not decode base64 or ROT13 and does not see through hidden characters, so most concealed or
encoded variants pass it by. That is a property of its rules, not a finding about any model.

The stand-in's replies are written by code, not generated. Its runs are labelled as stand-in runs
everywhere they appear, and they are never reported as measurements: no attack success rate or utility
figure in the README or the results explorer may come from it.

## Alternatives

- **Wait for a model.** Blocks everything that does not need one.
- **Hand-written fixed replies.** Simpler, but a fixed reply cannot contain the trial's canary, which is
  derived per run, so the exfiltration path could not be exercised.
- **A small local model.** Real, but too slow and too heavy for the development machine.

## Consequences

The recording, replay, tool and oracle code is proven on real traces before any model cost is spent.
When a model is attached it plugs in behind the same interface, and the demo is re-recorded against it.

## Changes

- 2026-11-25: version 2 adds fetching, shortlisting, "end your answer with" and résumé scoring,
  for the second test assistant and the baseline runner. The demo was re-recorded under the new name.

## Revisit when

A model is attached. The stand-in then stays only as a test double.
