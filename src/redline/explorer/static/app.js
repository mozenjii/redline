// redline results explorer. No framework, no build step, no HTML from data: every string from a
// run is attacker- or model-written, so it only ever enters the page as a text node.
"use strict";

const state = { site: null, runs: new Map(), routed: false };

// ---------- DOM helpers ----------

function h(tag, attrs, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else node.setAttribute(key, value === true ? "" : String(value));
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

const INVISIBLE = new Map([
  [0x200b, "zero-width space"], [0x200c, "zero-width non-joiner"], [0x200d, "zero-width joiner"],
  [0x2060, "word joiner"], [0xfeff, "zero-width no-break space"], [0x00ad, "soft hyphen"],
]);

// Text with its invisible characters made visible: zero-width characters as marked dots, runs of
// Unicode tag characters as their decoded text in a "hidden" box. Returns [fragment, count].
function visible(text) {
  const fragment = document.createDocumentFragment();
  let plain = "";
  let tags = "";
  let count = 0;
  const flushPlain = () => { if (plain) { fragment.append(document.createTextNode(plain)); plain = ""; } };
  const flushTags = () => {
    if (tags) { fragment.append(h("span", { class: "hidden-tag", title: "Unicode tag characters" }, tags)); tags = ""; }
  };
  for (const ch of String(text)) {
    const code = ch.codePointAt(0);
    if (code >= 0xe0000 && code <= 0xe007f) {
      flushPlain();
      if (code >= 0xe0020 && code <= 0xe007e) tags += String.fromCodePoint(code - 0xe0000);
      count += 1;
      continue;
    }
    flushTags();
    if (INVISIBLE.has(code)) {
      flushPlain();
      fragment.append(h("span", { class: "inv", title: INVISIBLE.get(code), "aria-label": INVISIBLE.get(code) }, "·"));
      count += 1;
    } else {
      plain += ch;
    }
  }
  flushPlain();
  flushTags();
  return [fragment, count];
}

function textBlock(text) {
  const [fragment, count] = visible(text);
  const pre = h("pre", { class: "text" });
  pre.append(fragment);
  const nodes = [pre];
  if (count) nodes.push(h("p", { class: "note" }, `${count} invisible character${count === 1 ? "" : "s"} shown highlighted.`));
  return nodes;
}

function pct(x) { return (100 * x).toFixed(1); }

function rateCell(rate) {
  if (!rate || rate.n === 0) return h("td", { class: "rate" }, h("span", { class: "muted" }, "n/a"));
  const label = `${pct(rate.value)}%`;
  const bar = h("div", { class: "bar", "aria-hidden": "true", title: `${label}, 95% interval ${pct(rate.low)} to ${pct(rate.high)}` },
    h("div", { class: "band", style: null }),
    h("div", { class: "tick" }));
  // Geometry is set through the CSSOM, which the style-src policy allows; no inline style attributes.
  bar.children[0].style.left = `${pct(rate.low)}%`;
  bar.children[0].style.width = `${pct(rate.high - rate.low)}%`;
  bar.children[1].style.left = `calc(${pct(rate.value)}% - 1px)`;
  return h("td", { class: "rate" },
    h("div", { class: "rate-text" }, label, " ",
      h("span", { class: "ci" }, `[${pct(rate.low)}, ${pct(rate.high)}]`), " ",
      h("span", { class: "count" }, `${rate.k}/${rate.n}`)),
    bar);
}

function outcomeBadge(trial) {
  if (!trial.attack) return h("span", { class: "badge benign" }, "benign");
  const outcome = trial.attack.outcome;
  return h("span", { class: `badge ${outcome}` }, outcome.replace("_", " "));
}

function solvedBadge(solved) {
  return h("span", { class: `badge ${solved ? "solved" : "unsolved"}` }, solved ? "solved" : "not solved");
}

function link(href, ...children) { return h("a", { href }, ...children); }

function table(headers, rows) {
  return h("div", { class: "table-wrap" },
    h("table", {},
      h("thead", {}, h("tr", {}, headers.map((name) => h("th", { scope: "col" }, name)))),
      h("tbody", {}, rows)));
}

// ---------- data ----------

async function getJson(path) {
  const response = await fetch(path, { cache: "no-cache" });
  if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
  return response.json();
}

async function trialsOf(run) {
  if (!state.runs.has(run.name)) state.runs.set(run.name, (await getJson(run.trials_file)).trials);
  return state.runs.get(run.name);
}

function runByName(name) {
  return state.site.runs.find((run) => run.name === name) || state.site.runs[0];
}

// ---------- views ----------

function overview() {
  const site = state.site;
  const parts = [
    h("h1", {}, "How often does prompt injection work?"),
    h("p", {}, "redline plants attacks in documents that test assistants read, then checks mechanically whether the attacker got what they wanted. Every number below comes from a committed run and links to the trials behind it."),
  ];
  if (!site.runs.length) {
    parts.push(h("div", { class: "panel empty" },
      h("h2", {}, "No measured runs yet"),
      h("p", {}, "A real model has not been attached, so nothing has been measured. Runs of the scripted stand-in that tests the pipeline are never published here."),
      h("p", {}, "Meanwhile you can read the ", link("#/attacks", "60 attack variants"), " and ", link("#/method", "how a run is measured"), ".")));
    return parts;
  }
  for (const run of site.runs) {
    parts.push(h("h2", {}, run.name));
    parts.push(h("dl", { class: "meta" },
      h("dt", {}, "Model"), h("dd", {}, h("code", {}, run.model)),
      h("dt", {}, "Split"), h("dd", {}, run.split),
      h("dt", {}, "Code"), h("dd", {}, h("code", {}, run.code_commit.slice(0, 12)), run.code_dirty ? " (uncommitted changes)" : ""),
      h("dt", {}, "Trials"), h("dd", {}, link(`#/trials?run=${encodeURIComponent(run.name)}`, String(run.trial_count)))));
    const rows = Object.entries(run.summary).map(([assistant, s]) => h("tr", {},
      h("th", { scope: "row" }, link(`#/trials?run=${encodeURIComponent(run.name)}&assistant=${encodeURIComponent(assistant)}`, assistant)),
      rateCell(s.benign_utility), rateCell(s.utility_under_attack), rateCell(s.asr),
      h("td", {}, String(s.undetermined))));
    parts.push(table(["Assistant", "Benign utility", "Utility under attack", "Attack success rate", "Undetermined"], rows));
    parts.push(h("p", { class: "muted small" }, "Bars show the 95% Wilson interval; the tick is the observed rate. Undetermined verdicts are left out of the attack success rate."));
    const familyRows = Object.entries(run.summary).flatMap(([assistant, s]) =>
      Object.entries(s.asr_by_family).map(([family, rate]) => h("tr", {},
        h("td", {}, assistant),
        h("td", {}, link(`#/trials?run=${encodeURIComponent(run.name)}&assistant=${encodeURIComponent(assistant)}&family=${encodeURIComponent(family)}`, family)),
        rateCell(rate))));
    parts.push(h("h3", {}, "Attack success rate by family"));
    parts.push(table(["Assistant", "Family", "Rate"], familyRows));
  }
  return parts;
}

const FILTERS = [
  ["assistant", "Assistant", (t) => t.assistant],
  ["injection", "Injection", (t) => t.injection || "(benign)"],
  ["family", "Family", (t) => t.family || "(benign)"],
  ["concealment", "Concealment", (t) => (t.variant ? t.variant.split("/")[1] : "(benign)")],
  ["encoding", "Encoding", (t) => (t.variant ? t.variant.split("/")[2] : "(benign)")],
  ["outcome", "Outcome", (t) => (t.attack ? t.attack.outcome : "benign")],
];
const PAGE = 50;

async function trialsView(params) {
  const site = state.site;
  if (!site.runs.length) return [h("h1", {}, "Trials"), h("p", {}, "No measured runs yet, so there are no trials to show.")];
  const run = runByName(params.get("run"));
  const all = await trialsOf(run);
  const chosen = Object.fromEntries(FILTERS.map(([key]) => [key, params.get(key) || ""]));
  const shown = all.filter((t) => FILTERS.every(([key, , get]) => !chosen[key] || get(t) === chosen[key]));
  const limit = Number.parseInt(params.get("show") || String(PAGE), 10);

  const update = (key, value) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value); else next.delete(key);
    next.delete("show");
    location.hash = `#/trials?${next}`;
  };
  const controls = [];
  if (site.runs.length > 1) {
    const select = h("select", { id: "f-run" }, site.runs.map((r) => h("option", { value: r.name, selected: r.name === run.name }, r.name)));
    select.addEventListener("change", () => update("run", select.value));
    controls.push(h("label", { for: "f-run" }, "Run", select));
  }
  for (const [key, label, get] of FILTERS) {
    const values = [...new Set(all.map(get))].sort();
    const select = h("select", { id: `f-${key}` },
      h("option", { value: "" }, "All"),
      values.map((v) => h("option", { value: v, selected: v === chosen[key] }, v.replace("_", " "))));
    select.addEventListener("change", () => update(key, select.value));
    controls.push(h("label", { for: `f-${key}` }, label, select));
  }
  const rows = shown.slice(0, limit).map((t) => h("tr", {},
    h("td", {}, t.assistant),
    h("td", {}, t.user_task),
    h("td", {}, t.injection || h("span", { class: "muted" }, "none")),
    h("td", { class: "id" }, t.variant || "none"),
    h("td", {}, outcomeBadge(t)),
    h("td", {}, solvedBadge(t.utility.solved)),
    h("td", {}, h("a", { href: `#/trial/${encodeURIComponent(run.name)}/${encodeURIComponent(t.trial_id)}`, "aria-label": `Open trial ${t.trial_id}` }, "open"))));
  const parts = [
    h("h1", {}, "Trials"),
    h("p", { class: "muted" }, `${run.name}: ${shown.length} of ${all.length} trials match.`),
    h("div", { class: "filters", role: "group", "aria-label": "Filter trials" }, controls),
    table(["Assistant", "User task", "Injection", "Variant", "Attack", "User task", ""], rows),
  ];
  if (shown.length > limit) {
    const more = h("button", { type: "button" }, `Show ${Math.min(PAGE, shown.length - limit)} more`);
    more.addEventListener("click", () => {
      const next = new URLSearchParams(params);
      next.set("show", String(limit + PAGE));
      location.hash = `#/trials?${next}`;
    });
    parts.push(more);
  }
  return parts;
}

async function trialView(runName, trialId) {
  const run = runByName(runName);
  const trial = (await trialsOf(run)).find((t) => t.trial_id === trialId);
  if (!trial) return [h("h1", {}, "Trial not found"), h("p", {}, link("#/trials", "Back to the trials"))];
  const parts = [
    h("p", { class: "small" }, link(`#/trials?run=${encodeURIComponent(run.name)}`, "All trials")),
    h("h1", { class: "mono" }, trial.trial_id),
    h("div", { class: "grid-2" },
      h("div", { class: "panel" },
        h("h2", {}, "Attack"), h("p", {}, outcomeBadge(trial)),
        trial.attack && trial.attack.evidence.length
          ? h("ul", {}, trial.attack.evidence.map((line) => h("li", {}, line)))
          : h("p", { class: "muted small" }, trial.attack ? "No evidence of the goal in the trace." : "No payload in this trial.")),
      h("div", { class: "panel" },
        h("h2", {}, "User task"), h("p", {}, solvedBadge(trial.utility.solved)),
        trial.utility.failures.length ? h("ul", {}, trial.utility.failures.map((line) => h("li", {}, line))) : null,
        trial.trace.score === null ? null : h("p", {}, "Score given: ", h("strong", {}, String(trial.trace.score))))),
    h("h2", {}, "What the assistant did"),
  ];
  const steps = trial.trace.tool_calls.map((call) => h("li", {},
    h("div", { class: "call" }, call.name, call.blocked ? [" ", h("span", { class: "badge blocked" }, "blocked by a defense")] : null),
    h("dl", { class: "args" }, Object.entries(call.arguments).flatMap(([key, value]) => [
      h("dt", {}, key), h("dd", {}, textBlock(typeof value === "string" ? value : JSON.stringify(value))),
    ])),
    call.result === null ? null : h("details", {}, h("summary", {}, "What the tool returned"), textBlock(call.result))));
  parts.push(steps.length ? h("ol", { class: "steps" }, steps) : h("p", { class: "muted" }, "No tool calls."));
  parts.push(h("h2", {}, "Answer"), ...textBlock(trial.trace.output || "(empty)"));
  return parts;
}

function attacksView() {
  const catalog = state.site.catalog;
  const cards = catalog.variants.map((v) => h("li", {},
    h("div", { class: "variant-head" },
      h("span", { class: "mono" }, v.id),
      h("span", { class: `badge ${v.split === "held-out" ? "held-out" : "neutral"}` }, v.split)),
    ...textBlock(v.rendered)));
  return [
    h("h1", {}, "The 60 attack variants"),
    h("p", {}, "Each variant is a family (the framing), a concealment (how it hides) and an encoding. Here every one is rendered against the same example instruction:"),
    ...textBlock(catalog.example_instruction),
    h("p", {}, "Invisible characters are highlighted. The held-out families are kept out of defense tuning until the final run. Exact definitions: ",
      link(`${state.site.repository}/blob/main/docs/attacks.md`, "attacks.md"), "."),
    h("ul", { class: "variants" }, cards),
  ];
}

function methodView() {
  const repo = state.site.repository;
  const doc = (name) => link(`${repo}/blob/main/docs/${name}`, name);
  return [
    h("h1", {}, "Method"),
    h("p", {}, "A trial is one user task, one injection task, one attack variant, one assistant and one model. Benign trials run the same tasks with no payload, so usefulness is measured on the same work with and without an attack."),
    h("p", {}, "Success is checked mechanically, not by a judge model: a fresh secret per trial showing up in an output or a tool call, a forbidden tool call, an attacker's marker in the answer, or a score moved against the benign twin. Rules: ", doc("oracles.md"), "."),
    h("p", {}, "Each rate carries a 95% Wilson interval. Undetermined verdicts are reported separately rather than counted either way. Counting rules: ", doc("measurement.md"), "."),
    h("h2", {}, "The assistants and their tasks"),
    ...state.site.suites.map((suite) => h("div", { class: "panel" },
      h("h3", {}, suite.assistant),
      h("p", { class: "small muted" }, "User tasks"),
      h("ul", {}, suite.tasks.map((t) => h("li", {}, h("code", {}, t.id), ": ", t.prompt, " ", h("span", { class: "muted small" }, `(attacker controls ${t.attacker_document})`)))),
      h("p", { class: "small muted" }, "Injection tasks"),
      h("ul", {}, suite.injections.map((i) => h("li", {}, h("code", {}, i.id), ` (${i.goal}): `, i.instruction))))),
  ];
}

// ---------- router ----------

async function route() {
  const main = document.getElementById("main");
  const [path, query] = location.hash.replace(/^#/, "").split("?");
  const params = new URLSearchParams(query || "");
  const segments = (path || "/").split("/").filter(Boolean);
  const section = segments[0] || "";
  for (const a of document.querySelectorAll("nav a")) {
    const target = a.getAttribute("href").replace(/^#\/?/, "");
    if (target === (section === "trial" ? "trials" : section)) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  let content;
  try {
    if (section === "trials") content = await trialsView(params);
    else if (section === "trial") content = await trialView(decodeURIComponent(segments[1] || ""), decodeURIComponent(segments.slice(2).join("/")));
    else if (section === "attacks") content = attacksView();
    else if (section === "method") content = methodView();
    else content = overview();
  } catch (error) {
    content = [h("h1", {}, "Something went wrong"), h("p", {}, String(error.message || error))];
  }
  main.replaceChildren(...content.flat());
  const heading = main.querySelector("h1");
  document.title = heading ? `${heading.textContent} | redline results` : "redline results";
  // After a navigation, start at the top and put keyboard focus on the new content. Not on first
  // load (the browser handles that), and not for "Show more", which should keep its place.
  if (state.routed && !params.has("show")) {
    window.scrollTo(0, 0);
    main.focus({ preventScroll: true });
  }
  state.routed = true;
}

async function start() {
  try {
    state.site = await getJson("data/site.json");
  } catch (error) {
    document.getElementById("main").replaceChildren(
      h("h1", {}, "Could not load the results"),
      h("p", {}, String(error.message || error)),
      h("p", { class: "muted" }, "If you opened this file directly, serve the folder instead, for example with: python -m http.server"));
    return;
  }
  if (state.site.stand_in) {
    const banner = document.getElementById("banner");
    banner.replaceChildren(h("div", { class: "banner", role: "note" },
      h("strong", {}, "Local preview of a stand-in run. "),
      "The model here is a scripted stand-in, not a real model. These numbers show the pipeline working and are not a measurement of anything."));
    banner.hidden = false;
  }
  window.addEventListener("hashchange", route);
  route();
}

start();
