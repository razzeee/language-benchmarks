import { visible, render_receipt, render_sort, render_effort } from "data:text/javascript;base64,POLICY_DATA";

const $ = (id) => document.getElementById(id);
const [local, log, agents, published, scale] = JSON.parse(
  $("data").textContent,
);
const names = {
  gilt: "gilt",
  "gilt-pcre2": "gilt search",
  simdjson: "simdjson",
  "gilt-verified": "gilt verified",
  "gilt-runtime": "gilt runtime",
  "gilt-js": "gilt JS",
  "gilt-wasm": "gilt Wasm",
  "gilt-web": "gilt web",
  "gilt-fixed": "gilt fixed",
  cpp: "C++",
  typescript: "TypeScript",
  "blood-wasm": "Blood Wasm",
  bgrep: "Blood bgrep",
  rg: "ripgrep",
  grep: "GNU grep",
  "blood-pull-rel": "Blood pull",
  "blood-deflate": "Blood deflate",
  "blood-image": "Blood image",
  "blood-thin": "Blood thin",
  "simdjson-od-reuse": "simdjson",
  "libjpeg-turbo": "libjpeg-turbo",
  libwebp: "libwebp",
  libdeflate: "libdeflate",
};
const title = (s) =>
  names[s] || s.charAt(0).toUpperCase() + s.slice(1).replaceAll("-", " ");
const text = (s) =>
  String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const fmt = (n) =>
  n.toLocaleString("en-US", { maximumFractionDigits: n > 0 && n < 1 ? 4 : 2 });
const entries = Object.entries;
const webTargets = new Set(["blood-wasm", "gilt-js", "gilt-wasm", "typescript", "elm"]);
const phases = {
  execute: "Execution",
  compile_clean: "Clean build",
  compile_edit: "Rebuild",
  check_clean: "Clean check",
  check_edit: "Edit check",
  check_noop: "Unchanged check",
  prove: "Separate proof",
  artifact_bytes: "Artifact size",
  workspace_bytes: "Project size",
};
const timingNotes = {
  request_seconds: "Median time per model request, including retries, failed requests and session setup. Provider load and network latency vary.",
  grading_seconds: "Median total grading time per assessed trial. Includes public checks, repairs and both independent checks when reached. Hardware and concurrent jobs affect timing.",
  pass_seconds: "Median time from the first request through the final reference check for successful trials only. Includes repairs. Provider load and network latency vary.",
};
const agentMeasures = {
  final_pass: "Independent passes",
  first_pass: "First-try passes",
  tokens_per_pass: "Tokens per pass",
  repair_requests: "Repair requests",
  hidden_fail: "Hidden failures",
  missed_defects: "Missed defects",
  output: "Output tokens",
  input: "Input tokens",
  initial_input: "Initial input",
  repair_input: "Repair input",
  total_tokens: "Total tokens",
  reasoning: "Reasoning tokens",
  turns: "Requested turns",
  rejected: "Public failures",
  timeouts: "Timeouts",
  no_response: "No response",
  unknown_usage: "Unknown usage",
  request_seconds: "Request time",
  grading_seconds: "Grading time",
  pass_seconds: "Time to pass",
};
const denominators = {
  first_pass: "scheduled",
  final_pass: "scheduled",
  missed_defects: "defects",
};
function agentValue(r, key) {
  if (key in timingNotes) return r.timing?.[key]?.median ?? null;
  if (denominators[key] && !r[denominators[key]]) return null;
  return key in r ? r[key] : r.unknown_usage ? null : r.known_tokens[key];
}
function agentLabel(r, key) {
  const value = agentValue(r, key);
  if (value == null && key in timingNotes)
    return key === "pass_seconds" && !r.final_pass ? "No passes" : "No timing";
  if (value == null) return key === "missed_defects" ? "No audit"
    : key === "tokens_per_pass" && !r.final_pass ? "No passes" : "Incomplete";
  return denominators[key] ? `${value} / ${r[denominators[key]]}` : fmt(value);
}
function agentScore(r, key) {
  const value = agentValue(r, key);
  return value == null || !denominators[key] ? value : value / r[denominators[key]];
}
const agentNotes = {
  initial_input: "Input tokens in the first request of each trial. Follow-up requests count separately.",
  repair_input: "Input tokens in requests after the first attempt, including retries after timeouts.",
  output: "Output tokens include failed attempts and repairs. Compare final passes before comparing totals.",
  reasoning: "Reasoning tokens include failed attempts and repairs.",
  turns: "Each trial starts with one request. Every follow-up request adds a turn.",
  repair_requests: "Every request after the first counts as a repair, including retries after timeouts.",
  rejected: "Public checks rejected these attempts. A later repair can still pass.",
  hidden_fail: "These attempts passed public checks but failed independent checks. They received no retry.",
  no_response: "Requests with a missing response or a transport error. Timeouts count separately.",
  unknown_usage: "Requests with missing token counts. Incomplete totals stay out of token comparisons.",
  timeouts: "Timeouts count even if a later retry or recheck succeeded.",
};
const localGroups = {};
for (const suite of local.suites) {
  const policy = suite.task === "publish";
  localGroups[suite.task] = {
    name: policy ? "Publication policy" : "Fannkuch, N = 10",
    rows: suite.rows,
    tools: suite.tools,
    note: policy
      ? "131,072 answers per run. Includes startup, parsing and output. gilt and Verus prove the policy during builds."
      : "Checksum 73,196. Maximum 38 flips. gilt uses runtime checks. Implementations and optimization flags differ.",
  };
}
if (local.loops) {
  localGroups.reverse = {
    name: "Prefix reversal",
    rows: local.loops.rows,
    proofCommand: local.loops.proof_command,
    note: `Both modes reverse 65,536 entries and emit identical C. The verified build proves ${local.loops.rows["gilt-verified"].proof.obligations} obligations across two loops. Both keep runtime checks.`,
  };
}
localGroups.log = {
  name: "50 MB log search",
  rows: log.rows,
  note: `${fmt(log.matches)} matching lines. gilt implements this fixed pattern only. The other tools accept general regexes.`,
};
for (const group of scale.results) {
  localGroups["scale" + group.added_functions] = {
    name: `${fmt(group.added_functions)} added functions`,
    rows: group.rows,
    note: "Each checker rejected an undefined name in the last function. Checks exclude proof.",
  };
}
for (const [suite, prefix] of [["search", "Search"], ["stream", "JSON"]]) {
  for (const [task, group] of entries(local[suite]?.groups ?? {})) {
    localGroups[suite + task] = {
      name: `${prefix} / ${task.replaceAll("_", " ")}`,
      rows: group.rows,
      note: suite === "stream"
        ? `${local.stream.iterations} passes per run. Counts, decoded string hashes and number bits checked against Python.`
        : `${task.includes("_mt") ? "gilt requests eight workers. Rivals choose their worker count." : "All tools use one worker."} gilt uses PCRE2 or literal search. Compiler files come from Blood 0.0.21.`,
    };
  }
}
for (const [count, group] of entries(local.verification?.groups ?? {})) {
  const prior = local["verification-before"]?.groups[count];
  localGroups["proof" + count] = {
    name: `Proof over ${fmt(Number(count))} inputs`,
    rows: prior ? {...group.rows, "Before reuse": prior.rows.Exhaustive} : group.rows,
    note: `Both methods caught the error at 57 with every gate enabled. Times include startup. SMT uses ${local.verification.solver}.${prior ? " The earlier exhaustive checker copied inputs on every case." : ""}`,
  };
}
if (local.million) {
  const m = local.million;
  localGroups.million = {
    name: "Million-line workspace",
    note: `${fmt(m.lines)} lines, ${fmt(m.files)} files. Cold: ${fmt(m.cold_ms)} ms, ${fmt(m.peak_kib)} KiB peak. Each bar is a different edit in the same warm gilt type checker. Explicit notifications, no proof or build.`,
    rows: Object.fromEntries(entries(m.samples_ms).map(([id, samples]) => [id, {
      summary: {check_edit: {ms: m.summary_ms[id]}},
      samples: samples.map(ms => ({check_edit: {ms}})),
      command: "gilt workspace modules.json",
    }])),
  };
}
const trials = {};
const defaultModel = agents.calibration?.selected ?? "gpt-6.3-astra";
const currentStudy = ["clearing-default", "clearing-calibration", "clearing-author", "escrow-author"]
  .find(study => agents.summary.some(a => a.study === study && a.model.id === defaultModel));
for (const a of agents.summary) {
  const key = JSON.stringify([a.study, a.task, a.model]);
  const calibration = a.study === "clearing-calibration";
  const experiment = calibration ? "Clearing calibration" : title(a.task);
  trials[key] ??= {
    task: a.task,
    model: a.model,
    study: a.study,
    name: `${experiment} / ${a.model.id ?? JSON.stringify(a.model)} / ${calibration ? "Model selection" : title(a.study)}`,
    note: calibration
      ? "Two trials per language cannot establish a ranking."
      : a.task === "clearing"
      ? "Clearing tests simultaneous transfers and sequence rollover."
      : undefined,
    rows: {},
  };
  trials[key].rows[a.language] = a;
}
function environment(group) {
  const panel = $("environment");
  panel.hidden = view !== "agents";
  if (panel.hidden) return;
  const { model, study, rows } = group;
  const records = agents.trials.filter(t => t.study === study && t.task === group.task &&
    Object.keys({...model, ...t.model}).every(k => model[k] === t.model[k]));
  const evaluator = study === "clearing-calibration" ? agents.calibrationEvaluator : null;
  group.environment = {
    study, model, evaluator, grade_file_date_utc: evaluator ? "2026-12-26" : null,
    trials: records.map(t => ({id: t.id, language: t.language, ...t.environment})),
  };
  const fields = [];
  if (evaluator) {
    fields.push(["Grade files", `${group.environment.grade_file_date_utc} UTC`],
      ["Evaluator", evaluator], ["Rust requested", "1.98.1"]);
  }
  const unknown = [];
  for (const id of Object.keys(rows)) {
    const receipts = records.filter(t => t.language === id).map(t => t.environment);
    if (!receipts.some(Boolean)) {
      unknown.push(title(id));
      continue;
    }
    for (const r of receipts) {
      fields.push([title(id), r?.started_utc ?? "Date unknown"],
        ["Evaluator", r?.evaluator], ["Version", r?.version],
        ["Commit", r?.commit], ["Binary SHA-256", r?.sha256]);
    }
  }
  if (unknown.length) {
    if (unknown.length !== Object.keys(rows).length) fields.push(["Missing data", unknown.join(", ")]);
    if (!evaluator) fields.push(["Date / evaluator", null]);
    fields.push(["Compiler builds", "Not recorded"]);
  }
  panel.querySelector("div").innerHTML = `<dl>${fields.map(([label, value]) => {
    const display = evaluator && value === evaluator
      ? `<a href="https://github.com/razzeee/gilt/commit/${evaluator}" title="${evaluator}">gilt ${evaluator.slice(0, 10)}</a>`
      : text(value ?? "Unknown");
    return `<dt>${text(label)}</dt><dd>${display}</dd>`;
  }).join("")}</dl>`;
  const counts = Object.values(rows).map(r => r.scheduled);
  const total = counts.reduce((a, b) => a + b, 0);
  const each = new Set(counts).size === 1 && counts.length > 1 ? `, ${counts[0]} per target` : "";
  $("headline").textContent = `${group.name.split(" / ")[0]}: ${total} trials${each}`;
  $("subtitle").textContent = [model.providerID, model.id, model.variant].filter(Boolean).join(" / ");
  $("outcomes").innerHTML = entries(rows).map(([id, r]) => {
    const attempts = records.filter(t => t.language === id).map(t => {
      const outcome = t.turns.at(-1).outcome;
      const failed = outcome === "public-fail" || outcome === "hidden-fail";
      const label = outcome === "pass" ? t.turns.length > 1 ? "Repaired" : "Passed"
        : failed ? "Failed" : "No result";
      return `<li${failed ? ' class="failure"' : ""}>${label}</li>`;
    });
    return `<div>${text(targetName(id))}<strong>${agentLabel(r, "final_pass")}</strong><ol>${attempts.join("")}</ol></div>`;
  }).join("");
}
const targets = published.rows.map((r) => ({
  name: `${r.workload === "corpus_log_regex_1t_pipe" ? "50 MB log search" : title(r.workload.replaceAll("_", " "))} / ${r.rival}`,
  rows: { [r.blood]: r.blood_ms, [r.rival]: r.rival_ms },
  note: r.tie
    ? "Published verdict: tie."
    : `Published median per pass. The original verdict favors ${r.blood_ms < r.rival_ms ? r.blood : r.rival} and also considers CPU cycles.`,
  unit: "ms",
}));
for (const r of published.wasm.rows)
  targets.push({
    name: `Wasm / ${r.build}`,
    rows: { Blood: r.blood_gzip, Rust: r.rust_gzip },
    note: "Compressed module size for six workloads.",
    unit: "bytes",
  });
for (const [version, docs] of entries(local.catalog?.versions ?? {}).reverse()) {
  for (const doc of docs) {
    targets.push({
      name: `${version} / ${doc.file.split("/").pop().replace(".json", "")} / ${doc.path.join(" / ")}`,
      rows: Object.fromEntries(doc.arms.map((a, i) => [`${i + 1}. ${a.name}${a.noisy ? " (noisy)" : ""}`, a.ms])),
      receipt: [!!doc.checked, !!doc.parity],
      excluded: doc.excluded.map(a => `${a.name}: ${fmt(a.ms)} ms${a.noisy ? " (noisy)" : ""}${a.disqualified ? " (disqualified)" : ""}`),
      unit: "ms",
      invocation: true,
    });
  }
}
const groups = { local: localGroups, agents: trials, published: targets };
const targetName = (id) => id === "gilt" && view === "local" ? "gilt native" : title(id);
let view = "local",
  platform = "all",
  current,
  rows,
  selected,
  comparison,
  unit,
  asc = true,
  metric;
function options(el, items, preferred) {
  el.replaceChildren(...items.map(([id, label]) => new Option(label, id)));
  if (items.some(([id]) => id === preferred)) el.value = preferred;
}
function switchView(next) {
  if (next === "agents" || view === "agents") selected = comparison = undefined;
  view = next;
  document.body.classList.toggle("trials", view === "agents");
  $("pair").hidden = $("trialSummary").hidden = view !== "agents";
  $(view === "agents" ? "pair" : "lead").append($("matchup"));
  for (const b of document.querySelectorAll("nav button"))
    b.setAttribute("aria-pressed", b.value === view);
  $("subtitle").textContent = {
    local: "",
    agents: "",
    published: "Blood results come from separate hardware. Imported timings include all passes in each command.",
  }[view];
  options(
    $("task"),
    entries(groups[view]).map(([id, g]) => [id, g.name]),
    {
      local: "publish",
      agents: Object.keys(trials).find((k) => {
        const [study, , model] = JSON.parse(k);
        return study === currentStudy && model.id === defaultModel;
      }) ?? Object.keys(trials).find((k) => JSON.parse(k)[1] === "transfer"),
    }[view],
  );
  switchTask();
}
function switchTask() {
  current = groups[view][$("task").value];
  environment(current);
  $("task").title = current.name;
  let items = [];
  if (view === "local") {
    for (const [key, label] of entries(phases)) {
      if (!Object.values(current.rows).some((r) => r.summary?.[key])) continue;
      items.push([key, label]);
      if (!key.endsWith("_bytes") && Object.values(current.rows).some(r => r.summary?.[key]?.max_rss_kib))
        items.push([key + ":rss", label + " peak RAM"]);
      if (key === "execute") {
        for (const [field, title] of entries(runMetrics))
          if (Object.values(current.rows).some(r => r.summary?.execute?.[field]))
            items.push([`execute:${field}`, title.label]);
      }
    }
  } else if (view === "agents") {
    items = entries(agentMeasures).filter(([id]) =>
      Object.values(current.rows).some(r => agentValue(r, id) != null),
    );
  } else
    items = [
      ["published", current.invocation ? "Time per invocation" : current.unit === "ms" ? "Time per pass" : "Gzip size"],
    ];
  options($("metric"), items, $("metric").value);
  $("metric").disabled = items.length === 1;
  switchMetric();
}
const runMetrics = {
  cpu_ms: { label: "CPU time", unit: "ms" },
  package_j: { label: "Package energy", unit: "J" },
};
function switchMetric() {
  metric = $("metric").value;
  const [key, suffix] = metric.split(":");
  const rss = suffix === "rss";
  const size = key.endsWith("_bytes");
  unit =
    view === "published"
      ? current.unit
      : view === "agents"
        ? key in timingNotes ? "s" : ""
        : rss || size
          ? "KiB"
          : runMetrics[suffix]?.unit ?? "ms";
  const field = rss ? "max_rss_kib" : suffix ?? "ms";
  const grouped =
    view === "local" &&
    $("task").value === "publish" &&
    entries(current.rows).some(([id, r]) => webTargets.has(id) && r.summary) &&
    entries(current.rows).some(([id, r]) => !webTargets.has(id) && r.summary);
  $("targets").hidden = !grouped;
  for (const b of $("targets").querySelectorAll("button"))
    b.setAttribute("aria-pressed", b.value === platform);
  const excluded = [...(current.excluded ?? [])];
  rows = [];
  const targets = entries(current.rows).filter(
    ([id]) => visible(grouped, platform === "all", webTargets.has(id), platform === "web"),
  );
  compare(targets);
  for (const [id, r] of targets) {
    const base = { id, label: targetName(id), raw: r };
    if (view === "local") {
      const summary = r.summary?.[key];
      if (!summary || (!size && !summary[field])) {
        excluded.push(
          `${title(id)}: ${r.status === "matched" ? "measure unavailable" : r.status.replaceAll("-", " ")}`,
        );
        continue;
      }
      const m = size ? summary : summary[field];
      const factor = size ? 1024 : 1;
      rows.push({
        ...base,
        value: m.median / factor,
        p95: m.p95 / factor,
        samples: r.samples.map((s) => (size ? s[key] : s[key][field]) / factor),
      });
    } else if (view === "agents") {
      const value = agentValue(r, key);
      if (value == null) {
        const reason = ["tokens_per_pass", "pass_seconds"].includes(key) && !r.final_pass ? "no passes"
          : key in timingNotes ? "no timing"
          : key === "missed_defects" ? "no audit" : "incomplete usage";
        excluded.push(`${title(id)}: ${reason}`);
        continue;
      }
      rows.push({ ...base, value });
    } else rows.push({ ...base, value: r });
  }
  $("excluded").hidden = !excluded.length;
  $("excluded").querySelector("summary").textContent =
    current.invocation ? `${excluded.length} excluded from comparison` : `${excluded.length} without this measure`;
  $("excluded").querySelector("p").textContent = excluded.join("; ");
  $("measure").textContent = $("metric").selectedOptions[0].text;
  if (current.receipt) render_receipt($("description"), ...current.receipt);
  else if (view === "agents" && key in timingNotes)
    $("description").textContent = `${timingNotes[key]} Timings exclude seeded defects. Small samples can vary widely.`;
  else if (view === "agents" && denominators[key])
    $("description").textContent = key === "missed_defects"
      ? "Missed defects are seeded changes that the agent's checks accepted. Bars show the share missed."
      : key === "first_pass" ? "Only first attempts count." : "Passes include successful repairs.";
  else if (view === "agents" && ["input", "total_tokens", "tokens_per_pass"].includes(key))
    render_effort($("description"), key === "tokens_per_pass", key === "total_tokens");
  else $("description").textContent = view === "agents" ? agentNotes[key] : current.note;
  if (view === "agents" && current.task === "clearing") {
    $("description").append(" Blood and Rust required extra test cases.");
    if (current.note) $("description").append(` ${current.note}`);
  }
  asc = !["first_pass", "final_pass"].includes(metric);
  selected =
    rows.find((r) => r.id === selected)?.id ??
    (view === "agents" ? rows[0] : rows.find((r) => r.id.startsWith("gilt")))?.id ??
    rows[0]?.id;
  render();
}
const score = r => view === "agents" ? agentScore(r.raw, metric) : r.value;
const display = r => view === "agents" ? agentLabel(r.raw, metric) : fmt(r.value);
function plotMax() {
  return denominators[metric] ? 1 : Math.max(...rows.flatMap(r => r.samples ?? [r.value])) || 1;
}
function render() {
  rows.sort((a, b) => (score(a) - score(b)) * (asc ? 1 : -1));
  $("order").textContent = asc ? "Lowest first ↓" : "Highest first ↑";
  $("order").title = asc ? "Sort highest first" : "Sort lowest first";
  const max = plotMax();
  const limit = denominators[metric] ? "100%" : `${fmt(max)} ${unit}`;
  const heading = view === "local" || metric in timingNotes ? "Median" : metric === "tokens_per_pass" ? "Per pass"
    : metric === "missed_defects" ? "Missed" : denominators[metric] ? "Passed"
    : view === "agents" ? "Total" : "Result";
  const pct = (n) => (100 * n) / max;
  $("plot").innerHTML = rows.length
    ? `<div class="axis"><span>Target</span><div><span>0</span><span>${limit}</span></div><span>${heading} ${unit}</span>${view === "local" ? '<span class="p95">p95</span>' : ""}<span id="relative">Ratio</span></div>` +
      rows
        .map((r, i) => {
          const dots = (r.samples ?? [])
            .map((n) => `<i style="left:${pct(n)}%"></i>`)
            .join("");
          const samples = metric in timingNotes
            ? `<small class="sample-count">n=${r.raw.timing[metric].samples}</small>` : "";
          return `<button class="lane" value="${i}" aria-pressed="${selected === r.id}" aria-controls="details"><b>${text(r.label)}${samples}</b><span class="track"><span class="bar" style="width:${pct(score(r))}%"></span>${dots}</span><strong>${display(r)}</strong>${view === "local" ? `<span class="p95">${fmt(r.p95)}</span>` : ""}<span class="ratio"></span></button>`;
        })
        .join("")
    : current.excluded?.length ? "No eligible measurements." : "No measurements for this workload.";
  if (view === "local" && rows.length)
    $("plot").insertAdjacentHTML(
      "beforeend",
      '<div class="key"><span>Median</span><span>Individual rounds</span><span>Select a row to compare</span></div>',
    );
  for (const button of $("plot").querySelectorAll("button")) {
    button.onclick = () => {
      const next = rows[button.value].id;
      if (next === $("rival").value) comparison = selected;
      selected = next;
      for (const b of $("plot").querySelectorAll("button"))
        b.setAttribute("aria-pressed", b === button);
      detail();
    };
  }
  detail();
}
function highlight(row) {
  $("needle").style.transform =
    `rotate(${16 + (360 * score(row)) / plotMax()}deg)`;
  $("relative").title = `Value divided by ${row.label}'s result`;
  for (const b of document.querySelectorAll(".lane")) {
    const r = rows[b.value];
    const cell = b.querySelector(".ratio");
    const ratio = score(r) / score(row);
    cell.textContent =
      r === row
        ? "Base"
        : row.value
          ? `${ratio > 0 && ratio < 0.01 ? "<0.01" : ratio.toFixed(2)}×`
          : "N/A";
    cell.title = r === row ? "Comparison baseline" : `Relative to ${row.label}`;
  }
  const rivals = rows.filter((x) => x !== row);
  const other =
    rivals.find((x) => x.id === comparison) ??
    rivals.find((x) => ["blood", "blood-wasm", "bgrep"].includes(x.id)) ??
    rivals.find((x) => x.id.startsWith("gilt")) ??
    rivals[0];
  const value = (r) => `${display(r)}${unit ? " " + unit : ""}`;
  const name = current.invocation ? current.name.split(" / ")[1] : current.name.split(" / ")[0];
  const measurement = $("measure")
    .textContent.toLowerCase()
    .replace("ram", "RAM")
    .replace("cpu", "CPU");
  const description = metric === "execute" ? "runtime" : measurement;
  if (view !== "agents") $("headline").textContent =
    view === "local" || metric in timingNotes
      ? `${name}: median ${description}`
      : `${name}: ${measurement}`;
  if (view === "local") {
    const diff = other?.value ? 100 * (row.value / other.value - 1) : null;
    let change = "";
    if (diff !== null) {
      const direction =
        unit === "ms"
          ? diff > 0
            ? "longer"
            : "less time"
          : diff > 0
            ? "more"
            : "less";
      change =
        Math.abs(diff) < 0.05
          ? "Within 0.05% of each other. "
          : `${row.label} ${unit === "ms" ? "took" : "used"} ${Math.abs(diff).toFixed(1)}% ${direction}. `;
    }
    const hardware = document.createElement("span");
    hardware.textContent = ` on ${local.cpu.replace(" 6-Core Processor", "")}`;
    $("subtitle").replaceChildren(
      `${change}${row.samples.length} local rounds`,
      hardware,
      ".",
    );
  }
  $("baseValue").textContent = value(row);
  $("comparison").hidden = $("versus").hidden = !other;
  $("rivalValue").textContent = other ? value(other) : "";
  for (const [id, list, active] of [
    ["base", rows, row],
    ["rival", rivals, other],
  ]) {
    const el = $(id);
    options(
      el,
      list.map((x) => [x.id, x.label]),
      active?.id,
    );
    el.disabled = list.length <= 1;
    el.style.width = `${(active?.label.length ?? 0) + (el.disabled ? 0 : 1.55)}ch`;
  }
  return other;
}
function compare(targets) {
  const hide = view === "published";
  $("matrixTitle").hidden = $("matrixKey").hidden = $("matrix").hidden = hide;
  if (hide) return;
  $("matrixTitle").textContent =
    view === "local" ? "Local medians" : "Trial outcomes";
  $("matrixKey").textContent = view === "local"
    ? "Select a heading to sort. Each bar shows the value relative to its column maximum."
    : "Tokens per pass include failures and repairs."
      + (targets.some(([, r]) => r.defects) ? " Only passes enter the defect audit." : "");
  const rank = (id) =>
    id.startsWith("gilt")
      ? 0
      : ["blood", "blood-wasm", "bgrep"].includes(id)
        ? 1
        : 2;
  const participants = targets
    .filter(([, r]) => view === "agents" || Object.keys(r.summary ?? {}).length)
    .sort(
      ([a, x], [b, y]) =>
        Number(!!y.summary?.execute) - Number(!!x.summary?.execute) ||
        Number(webTargets.has(a)) - Number(webTargets.has(b)) ||
        (view === "agents" ? a.localeCompare(b) : rank(a) - rank(b)),
    );
  const headers = ["Target"];
  const lines = participants.map(
    ([id]) => {
      const builds = current.environment?.trials.filter(t => t.language === id)
        .map(t => t.version || t.commit?.slice(0, 10) || t.sha256?.slice(0, 10));
      const version = builds?.some(Boolean)
        ? [...new Set(builds.map(v => v || "Unknown"))].join(", ") : "";
      return `<th scope="row">${text(targetName(id))}${version ? `<small>${text(version)}</small>` : ""}</th>`;
    },
  );
  const sortKeys = new Map();
  function column(label, values, unit = "", numbers = values, fraction = false, failure = false) {
    if (values.every((v) => v == null)) return;
    const numeric = numbers.filter(Number.isFinite);
    const maximum = fraction ? 1 : Math.max(...numeric);
    const heading = text(label) + (unit ? `<small>${unit}</small>` : "");
    if (numeric.length > 1) sortKeys.set(headers.length, numbers);
    headers.push(numeric.length > 1 ? `<button>${heading}</button>` : heading);
    values.forEach((v, i) => {
      const meter = view !== "agents" && Number.isFinite(numbers[i])
        ? `<div class="meter" aria-hidden="true"><i style="width:${maximum > 0 ? (100 * numbers[i]) / maximum : 0}%"></i></div>`
        : "";
      lines[i] +=
        `<td${failure && numbers[i] > 0 ? ' class="failure"' : ""}>${v == null ? "<span>N/A</span>" : Number.isFinite(v) ? fmt(v) : text(v)}${meter}</td>`;
    });
  }
  if (view === "local") {
    const measures = [
      "execute",
      ...Object.keys(runMetrics).map(field => `execute:${field}`),
      "compile_clean",
      "check_edit",
      "compile_clean:rss",
      "artifact_bytes",
      "workspace_bytes",
      "compile_edit",
      "check_clean",
      "check_noop",
      "prove",
      "execute:rss",
    ];
    if (!measures.includes(metric)) measures.push(metric);
    for (const id of measures) {
      const [key, suffix] = id.split(":");
      const rss = suffix === "rss";
      const extra = runMetrics[suffix];
      const size = key.endsWith("_bytes");
      const values = participants.map(([, r]) => {
        const s = r.summary?.[key];
        if (!s) return null;
        if (size) return s.median / 1024;
        if (extra) return s[suffix]?.median ?? null;
        return rss ? (s.max_rss_kib ? s.max_rss_kib.median / 1024 : null) : s.ms.median;
      });
      const label = rss
        ? `${key === "compile_clean" ? "Build" : key === "execute" ? "Run" : phases[key]} RAM`
        : phases[key];
      const short = {
        execute: "Run",
        compile_clean: "Build",
        artifact_bytes: "Artifact",
        workspace_bytes: "Project",
      };
      column(extra?.label ?? short[id] ?? label, values, extra?.unit ?? (rss ? "MiB" : size ? "KiB" : "ms"));
    }
    if (current === localGroups.publish)
      column(
        "Policy proof in build",
        participants.map(([id, r]) =>
          !r.summary.compile_clean
            ? null
            : ["gilt", "gilt-js", "gilt-wasm", "verus"].includes(id)
              ? "Yes"
              : "No",
        ),
      );
  } else {
    const first = ["final_pass", "first_pass", "tokens_per_pass", "repair_requests", metric];
    const labels = { ...agentMeasures, scheduled: "Scheduled", first_pass: "First try",
      final_pass: "Independent", repair_requests: "Repairs" };
    for (const key of new Set([...first, ...Object.keys(labels)])) {
      const numbers = participants.map(([, r]) => agentScore(r, key));
      if ((key === "missed_defects" || key in timingNotes) && numbers.every(n => n == null)) continue;
      column(labels[key], participants.map(([, r]) => agentLabel(r, key)),
        key in timingNotes ? "median, s" : "", numbers, !!denominators[key],
        ["hidden_fail", "rejected", "missed_defects"].includes(key));
    }
  }
  const table = $("matrix").querySelector("table");
  table.innerHTML = `<thead><tr>${headers.map((label) => `<th scope="col">${label}</th>`).join("")}</tr></thead><tbody>${lines.map((line, i) => `<tr data-id="${text(participants[i][0])}">${line}</tr>`).join("")}</tbody>`;
  $("matrix").scrollLeft = 0;
  const body = table.tBodies[0];
  const original = Array.from(body.rows);
  for (const button of table.querySelectorAll("thead button")) {
    button.onclick = () => {
      const header = button.closest("th");
      const states = [null, "ascending", "descending"];
      const state = BigInt(states.indexOf(header.ariaSort ?? null));
      table.querySelector("[aria-sort]")?.removeAttribute("aria-sort");
      render_sort(header, state);
      const direction = header.getAttribute("aria-sort");
      if (!direction) {
        body.replaceChildren(...original);
        return;
      }
      const values = sortKeys.get(header.cellIndex);
      const order = original
        .map((_, i) => i)
        .sort((a, b) => {
          const x = values[a],
            y = values[b];
          if (x == null || y == null)
            return Number(x == null) - Number(y == null);
          return direction === "ascending" ? x - y : y - x;
        });
      body.replaceChildren(...order.map((i) => original[i]));
    };
  }
}
$("base").onchange = () => {
  if ($("base").value === $("rival").value) comparison = selected;
  selected = $("base").value;
  render();
};
$("rival").onchange = () => {
  comparison = $("rival").value;
  detail();
};
function detail() {
  const row = rows.find((r) => r.id === selected);
  if (!row) {
    $("headline").textContent = $("plot").textContent;
    $("matchup").hidden = true;
    $("details").textContent = "No target selected.";
    return;
  }
  const r = row.raw;
  $("matchup").hidden = false;
  const rival = highlight(row);
  for (const tr of $("matrix").querySelectorAll("tbody tr"))
    tr.classList.toggle("baseline", tr.dataset.id === selected);
  const facts = [];
  let caption = "",
    graph = "";
  if (view === "local") {
    const max = Math.max(...row.samples) || 1;
    graph = `<div class="rounds" role="img" aria-label="Samples: ${row.samples.map(fmt).join(", ")} ${unit}">${row.samples.map((n, i) => `<span title="Round ${i + 1}: ${fmt(n)} ${unit}" style="height:${(100 * n) / max}%"></span>`).join("")}</div>`;
    facts.push(
      ["Rounds", row.samples.length],
      ["95th percentile", `${fmt(row.p95)} ${unit}`],
      ["Minimum", `${fmt(Math.min(...row.samples))} ${unit}`],
    );
    if (rival?.value)
      facts.push([
        `Relative to ${rival.label}`,
        `${fmt(row.value / rival.value)}×`,
      ]);
    const key = metric.split(":")[0];
    const index = key.startsWith("check") ? 0 : key === "execute" ? 2 : 1;
    caption =
      key === "prove"
        ? (r.command ?? current.proofCommand ??
          "gilt prove policy.gilt --baseline trusted.json")
        : r.commands?.[index] || r.command || log.pattern;
    if (r.binary_bytes)
      facts.push(["Executable", `${fmt(r.binary_bytes / 1024)} KiB`]);
    if (row.id === "mojo") caption += " (object emission)";
  } else if (view === "agents") {
    if (metric in timingNotes) facts.push(["Timed samples", r.timing[metric].samples]);
    facts.push(
      ...["first_pass", "final_pass", "tokens_per_pass", "repair_requests",
        "hidden_fail", "missed_defects", "rejected", "timeouts", "no_response", "unknown_usage"]
        .filter(key => key !== metric)
        .map(key => [agentMeasures[key], agentLabel(r, key)]),
    );
    for (const [key, timing] of entries(r.timing ?? {})) {
      if (key !== metric)
        facts.push([agentMeasures[key], `${fmt(timing.median)} s, n=${timing.samples}`]);
    }
    caption = "Select a chart row to change the baseline.";
  } else {
    const other = rows.find((x) => x !== row);
    if (other) facts.push(
      [other.label, `${fmt(other.value)} ${unit}`],
      ["Relative to " + other.label, `${fmt(row.value / other.value)}×`],
    );
    caption = row.id;
  }
  $("details").innerHTML =
    `<h2>${view === "agents" ? "Baseline: " : ""}${text(row.label)}</h2><div class="value">${display(row)} <small>${unit}</small></div>${graph}<dl>${facts.map(([k, v]) => `<div><dt>${text(k)}</dt><dd>${text(v)}</dd></div>`).join("")}</dl><code>${text(caption)}</code>`;
}
for (const b of document.querySelectorAll("nav button"))
  b.onclick = () => switchView(b.value);
for (const b of $("targets").querySelectorAll("button"))
  b.onclick = () => {
    platform = b.value;
    switchMetric();
  };
$("order").onclick = () => {
  asc = !asc;
  render();
};
$("task").onchange = switchTask;
$("metric").onchange = switchMetric;
$("info").onclick = () => document.querySelector("dialog").showModal();
const systemTheme = matchMedia("(prefers-color-scheme: dark)");
function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $("theme").title = `Switch to ${theme === "dark" ? "light" : "dark"} mode`;
  $("theme").setAttribute("aria-label", $("theme").title);
}
setTheme(systemTheme.matches ? "dark" : "light");
systemTheme.onchange = () => setTheme(systemTheme.matches ? "dark" : "light");
$("theme").onclick = () =>
  setTheme(
    document.documentElement.dataset.theme === "dark" ? "light" : "dark",
  );
$("machine").textContent =
  `${local.cpu}. ${local.platform}. Policy run started ${local.started_utc}. Kernel run started ${local.kernel_start ?? local.started_utc}.`;
$("source").href =
  `https://github.com/anomalyco/blood-benchmarks/tree/${published.pin}/results/v${published.version}`;
$("download").onclick = () => {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob(
      [
        JSON.stringify(
          {
            collection: view,
            workload: current.name,
            environment: current.environment,
            platform: $("targets").hidden ? undefined : platform,
            metric,
            unit,
            baseline: selected,
            comparison: $("rival").value || undefined,
            rows,
          },
          null,
          2,
        ),
      ],
      { type: "application/json" },
    ),
  );
  a.download = `split-${view}-${metric.replace(":", "-")}.json`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
};
switchView("local");

function filterStudies() {
  for (const article of document.querySelectorAll("[data-study]")) {
    article.hidden = article.dataset.study !== $("study").value;
    if (article.hidden) continue;
    const rows = [...article.querySelectorAll("tbody tr")];
    const key = row => row.dataset.filter;
    if (this !== $("study-filter")) {
      const keys = [...new Set(rows.map(key))];
      options($("study-filter"), [["", "All rows"], ...keys.map(k => [k, k])]);
      $("study-filter").disabled = keys.length < 2;
    }
    for (const row of rows)
      row.hidden = !!$("study-filter").value && key(row) !== $("study-filter").value;
  }
}
$("study").onchange = $("study-filter").onchange = filterStudies;
filterStudies();

if ($("native-run")) {
  const filterNative = () => {
    for (const article of document.querySelectorAll("[data-native-run]")) {
      article.hidden = article.dataset.nativeRun !== $("native-run").value;
      for (const row of article.querySelectorAll("tbody tr"))
        row.hidden = row.cells[0].textContent !== $("native-case").value;
    }
  };
  $("native-run").onchange = $("native-case").onchange = filterNative;
  filterNative();
}
