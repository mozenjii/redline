# 0008: Host the results explorer as a static site on GitHub Pages

**Status:** proposed · **Date:** 2026-11-27

## Context

The explorer is the part of redline most people will see first: a link they can click before they read
any code. It shows every trial, its trace and its verdict, built from runs committed to the repository.
It has no server-side logic, no accounts and nothing to write, so it only needs something that serves
files.

## Decision

Build the explorer with `redline explore` in a GitHub Actions workflow and publish the output to GitHub
Pages. The build reads only the runs committed under `results/` and refuses stand-in runs, so the public
site can show measured runs or none, never plumbing runs.

The page sets a Content Security Policy that allows scripts, styles and data from its own origin only,
and its script inserts trial content as text only, because that content was written by an attacker or a
model. A test fails if the script ever gains a way to turn data into markup.

## Alternatives

- **Netlify, Cloudflare Pages or Vercel.** Equally capable for static files and offer response headers
  (a real CSP header instead of a meta tag), but add an account and a second place for configuration.
- **A small server.** Would allow search and filtering on the server, but adds something to run, patch
  and attack, for data that fits comfortably in the browser.
- **Commit the built site to a branch.** Works, but puts generated files in history and makes the build
  something a person runs rather than CI.

## Consequences

The site is free, has no server to attack, and is rebuilt from the repository, so it can never drift from
the committed runs. GitHub Pages cannot set response headers, so the CSP is a meta tag, which cannot
express `frame-ancestors`; the explorer has nothing to click-jack, so that is accepted. Pages has a 1 GB
site limit, far above what the runs need.

## Revisit when

The runs outgrow what a browser should download in one go, or the playground needs a server anyway.
