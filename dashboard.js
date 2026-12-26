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
const agentMeasures = {
  output: "Output tokens",
  input: "Input tokens",
  initial_input: "Initial input",
  repair_input: "Repair input",
  total_tokens: "Total tokens",
  tokens_per_pass: "Tokens per pass",
  reasoning: "Reasoning tokens",
  turns: "Requested turns",
  repair_requests: "Repair requests",
  rejected: "Rejected proposals",
  hidden_fail: "Hidden failures",
  timeouts: "Timeouts",
  no_response: "No response",
  unknown_usage: "Unknown usage",
  missed_defects: "Missed defects",
  first_pass: "First passes",
  final_pass: "Final passes",
};
function agentValue(r, key) {
  return key in r ? r[key] : r.unknown_usage ? null : r.known_tokens[key];
}
const effortKeys = ["input", "initial_input", "repair_input", "total_tokens", "tokens_per_pass"];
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
  const active = a.study === currentStudy && a.model.id === defaultModel;
  const score = a.study === "clearing-calibration" && agents.calibration?.scores[a.model.id];
  trials[key] ??= {
    name: `${title(a.task)} / ${a.model.id ?? JSON.stringify(a.model)} / ${active ? "Current" : a.study === "clearing-compact" ? "Compact repairs" : "Archive: " + title(a.study)}`,
    note: score
      ? `${active ? "Default" : "Calibration"}: ${a.model.id}. Across four languages, ${score.public} of 8 passed public checks. ${score.hidden} of those failed independent checks. Only independent passes enter the mutation audit.`
      : a.task === "clearing"
      ? "The clearing task tests simultaneous transfers and sequence rollover. Token totals include repairs. Only passing solutions count toward the defect audit."
      : undefined,
    rows: {},
  };
  trials[key].rows[a.language] = a;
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
      rows: Object.fromEntries(doc.arms.map((a, i) => [`${i + 1}. ${a.name}${a.noisy ? " (noisy)" : ""}${a.disqualified ? " (disqualified)" : ""}`, a.ms])),
      receipt: [!!doc.checked, !!doc.parity],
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
  view = next;
  for (const b of document.querySelectorAll("nav button"))
    b.setAttribute("aria-pressed", b.value === view);
  $("subtitle").textContent = {
    local: "",
    agents: `${agents.trials.length} archived trials. Compare matching tasks and model settings.`,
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
    items = entries(agentMeasures).filter(
      ([id]) =>
        id !== "missed_defects" ||
        Object.values(current.rows).some((r) => r.defects),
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
        ? ""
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
  const excluded = [];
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
      if (value == null || (key === "missed_defects" && !r.defects)) {
        const reason = key === "tokens_per_pass" && !r.final_pass ? "no passes"
          : r.unknown_usage && key !== "missed_defects" ? "incomplete usage" : "no observation";
        excluded.push(`${title(id)}: ${reason}`);
        continue;
      }
      rows.push({ ...base, value });
    } else rows.push({ ...base, value: r });
  }
  $("excluded").hidden = !excluded.length;
  $("excluded").querySelector("summary").textContent =
    `${excluded.length} without this measure`;
  $("excluded").querySelector("p").textContent = excluded.join("; ");
  $("measure").textContent = $("metric").selectedOptions[0].text;
  if (current.receipt) render_receipt($("description"), ...current.receipt);
  else if (view === "agents" && effortKeys.includes(key))
    render_effort($("description"), key === "tokens_per_pass", key === "total_tokens");
  else $("description").textContent =
      current.note ??
      `${current.name}. Totals include repairs. Missing token receipts are excluded. Defects are seeded regressions.`;
  asc = !["first_pass", "final_pass"].includes(metric);
  selected =
    rows.find((r) => r.id === selected)?.id ??
    rows.find((r) => r.id.startsWith("gilt"))?.id ??
    rows[0]?.id;
  render();
}
function render() {
  rows.sort((a, b) => (a.value - b.value) * (asc ? 1 : -1));
  $("order").textContent = asc ? "Lowest first ↓" : "Highest first ↑";
  $("order").title = asc ? "Sort highest first" : "Sort lowest first";
  const max = Math.max(...rows.flatMap((r) => r.samples ?? [r.value])) || 1;
  const pct = (n) => (100 * n) / max;
  $("plot").innerHTML = rows.length
    ? `<div class="axis"><span>Target</span><div><span>0</span><span>${fmt(max)} ${unit}</span></div><span>${view === "local" ? "Median" : metric === "tokens_per_pass" ? "Per pass" : view === "agents" ? "Total" : "Result"} ${unit}</span>${view === "local" ? '<span class="p95">p95</span>' : ""}<span id="relative">Ratio</span></div>` +
      rows
        .map((r, i) => {
          const dots = (r.samples ?? [])
            .map((n) => `<i style="left:${pct(n)}%"></i>`)
            .join("");
          return `<button class="lane" value="${i}" aria-pressed="${selected === r.id}" aria-controls="details"><b>${text(r.label)}</b><span class="track"><span class="bar" style="width:${pct(r.value)}%"></span>${dots}</span><strong>${fmt(r.value)}</strong>${view === "local" ? `<span class="p95">${fmt(r.p95)}</span>` : ""}<span class="ratio"></span></button>`;
        })
        .join("")
    : "No measurements for this workload.";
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
  const biggest = Math.max(...rows.flatMap((r) => r.samples ?? [r.value])) || 1;
  $("needle").style.transform =
    `rotate(${16 + (360 * row.value) / biggest}deg)`;
  $("relative").title = `Value divided by ${row.label}'s result`;
  for (const b of document.querySelectorAll(".lane")) {
    const r = rows[b.value];
    const cell = b.querySelector(".ratio");
    const ratio = r.value / row.value;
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
  const value = (r) => `${fmt(r.value)}${unit ? " " + unit : ""}`;
  const name = current.invocation ? current.name.split(" / ")[1] : current.name.split(" / ")[0];
  const measurement = $("measure")
    .textContent.toLowerCase()
    .replace("ram", "RAM")
    .replace("cpu", "CPU");
  const description = metric === "execute" ? "runtime" : measurement;
  $("headline").textContent =
    view === "local"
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
    view === "local" ? "Local medians" : "Trial totals";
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
        rank(a) - rank(b),
    );
  const headers = ["Target"];
  const lines = participants.map(
    ([id]) => `<th scope="row">${text(targetName(id))}</th>`,
  );
  const sortKeys = new Map();
  function column(label, values, unit = "", numbers = values) {
    if (values.every((v) => v == null)) return;
    const numeric = numbers.filter(Number.isFinite);
    const maximum = Math.max(...numeric);
    const heading = text(label) + (unit ? `<small>${unit}</small>` : "");
    if (numeric.length > 1) sortKeys.set(headers.length, numbers);
    headers.push(numeric.length > 1 ? `<button>${heading}</button>` : heading);
    values.forEach((v, i) => {
      const meter = Number.isFinite(numbers[i])
        ? `<div class="meter" aria-hidden="true"><i style="width:${maximum > 0 ? (100 * numbers[i]) / maximum : 0}%"></i></div>`
        : "";
      lines[i] +=
        `<td>${v == null ? "<span>N/A</span>" : Number.isFinite(v) ? fmt(v) : text(v)}${meter}</td>`;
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
    const first = metric === "tokens_per_pass" || metric === "total_tokens"
      ? ["tokens_per_pass", "final_pass", "total_tokens", "input", "output", "reasoning"]
      : effortKeys.includes(metric)
        ? ["initial_input", "repair_input", "input", "total_tokens", "final_pass", "tokens_per_pass"]
        : ["output", "missed_defects", "turns", "scheduled"];
    const labels = { ...agentMeasures, scheduled: "Scheduled" };
    for (const key of new Set([...first, ...Object.keys(labels)])) {
      const label = labels[key];
      const values = participants.map(([, r]) =>
        key === "missed_defects"
          ? r.defects
            ? `${r.missed_defects} / ${r.defects}`
            : null
          : agentValue(r, key),
      );
      if (key === "missed_defects")
        column(
          label,
          values,
          "",
          participants.map(([, r]) =>
            r.defects ? r.missed_defects / r.defects : null,
          ),
        );
      else column(label, values);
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
    $("headline").textContent = "No measurements for this workload.";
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
    facts.push(
      ["Scheduled", r.scheduled],
      ["First passes", r.first_pass],
      ["Final passes", r.final_pass],
      ["Repairs", r.repair_requests],
      ["No response", r.no_response],
      ["Unknown usage", r.unknown_usage],
      [
        "Missed defects",
        r.defects ? `${r.missed_defects} of ${r.defects}` : "No audit",
      ],
    );
    caption = r.model.id
      ? `${r.model.id} ${r.model.variant ?? ""}`
      : JSON.stringify(r.model);
  } else {
    const other = rows.find((x) => x !== row);
    if (other) facts.push(
      [other.label, `${fmt(other.value)} ${unit}`],
      ["Relative to " + other.label, `${fmt(row.value / other.value)}×`],
    );
    caption = row.id;
  }
  $("details").innerHTML =
    `<h2>${text(row.label)}</h2><div class="value">${fmt(row.value)} <small>${unit}</small></div>${graph}<dl>${facts.map(([k, v]) => `<div><dt>${text(k)}</dt><dd>${text(v)}</dd></div>`).join("")}</dl><code>${text(caption)}</code>`;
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
