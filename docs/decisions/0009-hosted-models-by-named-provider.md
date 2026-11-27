# 0009: Reach hosted models through named providers, starting with Groq's free plan

**Status:** accepted · **Date:** 2026-11-27

## Context

Measurements need a real model. Running one locally is ruled out (decision 0007), so the model is hosted.
The provider first planned for, GitHub Models, was retired on 30 July 2026 and its API no longer exists.
Whatever replaces it has to be free or capped, reachable with a key the owner creates, and able to call
tools, because every attack here works through tool calls.

## Decision

Hosted models are reached through one client for the OpenAI chat-completions format, which most
providers speak. Providers are listed in code, each with its endpoint, the single host it may reach and
the environment variable holding its key. A run's configuration names a provider and a model; it cannot
supply a URL, so no configuration file can point redline at an unlisted host, and no key is ever in a file.

The first provider is **Groq's free plan**. As of 27 November 2026 it offers, among others,
`openai/gpt-oss-20b`, `openai/gpt-oss-120b` and `qwen/qwen3.8-27b`, which gives two model families with
tool calling at no cost and with no payment method on file. Its published free limits are 30 requests a
minute, 1,000 a day, 8,000 tokens a minute and 200,000 tokens a day per model, so a full baseline takes
several days; the runner's budget and resume were built for exactly that.

The client makes every connection the same narrow way: the URL is checked against the provider's
allowlist first, redirects are refused, proxy settings from the environment are ignored, replies are
capped in length, and the key goes only into the Authorization header. A short rate-limit wait is sat out;
a long one stops the run cleanly so it can be resumed later. Every call is recorded (decision 0005), so a
committed run replays without the provider.

## Alternatives

- **OpenRouter's free models.** One endpoint for many models, but the free allowance is 50 requests a day
  without a purchase, far too few for a baseline.
- **Google's Gemini free tier.** Generous, but free-tier prompts may be used to improve Google's products,
  and its limits are only shown inside its console.
- **A paid API with a hard cap.** Fastest, and still an option later with the owner's approval and a cap;
  not needed to start.
- **A provider SDK.** Adds a dependency for what is one POST request, and hides the redirect and proxy
  behaviour this harness wants to control.

## Consequences

Adding a provider is a few lines and a review, never a configuration change. Free-tier limits make runs
slow, and results are tied to models a provider may also retire one day; the recordings keep every run
reproducible regardless. Results name the provider and model and are not generalised beyond them.

## Revisit when

Groq's free plan changes, or a run needs a model it does not offer.
