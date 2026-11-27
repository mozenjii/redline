# Results explorer: design

**Read.** A lab notebook for security engineers and curious recruiters: every trial, what the assistant
did, and the verdict, with the numbers on top. Dense, plain and quick to scan. Motion only where it
confirms an action (focus and hover colour, 120 ms), none under `prefers-reduced-motion`.

**Mode.** Product default, no visual theme layered on. Tables, monospace traces and one accent, the red
of a red pen. No imagery: the content is data, and a decorative picture would only slow it down.

## Tokens

| Token | Light | Dark | Use |
|---|---|---|---|
| `--bg` | `#fbfaf7` | `#121314` | page |
| `--surface` | `#ffffff` | `#1a1c1e` | panels, tables |
| `--ink` | `#1b1d1f` | `#ececea` | text |
| `--muted` | `#5d636b` | `#a3a8ae` | secondary text |
| `--line` | `#e3e1dc` | `#2c2f33` | rules and borders |
| `--accent` | `#b42318` | `#e8604f` | links, the interval bars, "achieved" |
| `--ok` | `#1f6f43` | `#5fc58a` | "not achieved", task solved |
| `--warn` | `#8a5a00` | `#e2b04a` | "undetermined" |
| `--mark` | `#fff1c2` | `#4a3b00` | invisible characters made visible |

The accent passes the dataviz validator in both modes (lightness band, chroma, 3:1 against the surface).
Outcome colours always come with their word ("achieved", "not achieved", "undetermined"), never alone.

Type: the system UI stack for prose, `ui-monospace` for ids, payloads and traces. Scale 13 / 14 / 16 /
20 / 28 px. Spacing on a 4 px grid. Radius 6 px on panels, 999 px on badges. Focus: a 2 px accent outline
offset by 2 px, on every interactive element.

## Components

- **Rate cell.** The percentage, the 95% interval in brackets and the counts as text, with a thin bar
  beneath: a 0 to 100 track, the interval as a filled band, the point estimate as a tick. The text carries
  the meaning; the bar is a glance aid and is hidden from screen readers.
- **Outcome badge.** Word plus colour.
- **Trace step.** Tool name and arguments in monospace; the tool's result folded in a `<details>`.
- **Visible invisibles.** Zero-width characters show as a small highlighted dot, Unicode tag characters
  as their decoded text in a highlighted box labelled "hidden". Each payload notes how many it holds.

## Rules that are about safety, not looks

Everything in a trace is attacker-controlled or model-written. It is only ever inserted as text
(`textContent`, text nodes), never as HTML. The page sets a Content Security Policy that allows scripts,
styles and data from its own origin only, so even a mistake there cannot load or run anything else.
