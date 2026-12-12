"use strict";
const D = window.MANDATE_EVIDENCE;
const $ = id => document.getElementById(id);
const labels = D.statuses;
const keys = Object.keys(labels);
const nextSteps = {
  clear: "All issuer values are at or below the applicable caps for this account. Retain the evidence and continue normal monitoring.",
  existing: "The selected issuer was already over its prior cap. Link this case to the existing exception rather than treating it as newly triggered.",
  market: "Opening quantities crossed the current cap after repricing, before trade effects. Route to passive-drift review and verify any activity after the crossing.",
  activity: "Repriced opening quantities stayed within the cap; closing positions crossed it. Investigate the net trade and the applicable authorization.",
  policy: "The selected issuer was within the previous cap. The newly stricter cap changed the outcome; notify the rule owner to review affected accounts.",
  blocked: "An underlying holdings file is stale. No exposure or breach decision is published until source holdings have been refreshed."
};
const stamp = new Intl.DateTimeFormat("en", {dateStyle:"medium", timeZone:"UTC"});
const date = value => stamp.format(new Date(value + "T00:00:00Z"));
const cash = new Intl.NumberFormat("en", {maximumFractionDigits:0});
const pct = value => value.toFixed(3) + "%";
const bps = value => (value > 0 ? "+" : "") + (value * 100).toFixed(1) + " bp";
let t = Math.max(0, D.days.findIndex(day => day.counts.market > 0 && day.counts.activity > 0));
let chosen = null;
let g = 0;
let scenarioLimit = null;
const opt = (value, label) => new Option(label, value);
D.days.forEach((d, i) => $("datePick").add(opt(i, date(d.date))));
$("outcome").add(opt("all", "All outcomes"));
keys.forEach(k => $("outcome").add(opt(k, labels[k])));
for (const status of ["market", "activity", "policy", "blocked"]) {
  const found = D.days.findIndex(d => (d.counts[status] || 0) > 0);
  if (found < 0) continue;
  const b = document.createElement("button");
  b.type = "button";
  b.textContent = labels[status];
  b.addEventListener("click", () => { t = found; $("outcome").value = status; renderDay(); });
  $("examples").append(b);
}

function renderDay() {
  scenarioLimit = null;
  $("datePick").value = t;
  $("prev").disabled = t === 0;
  $("next").disabled = t === D.days.length - 1;
  const day = D.days[t];
  const filter = $("outcome").value;
  $("chips").replaceChildren();
  keys.forEach(key => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "chip";
    b.textContent = labels[key] + " · " + (day.counts[key] || 0);
    b.setAttribute("aria-pressed", String(filter === key));
    b.addEventListener("click", () => {
      $("outcome").value = filter === key ? "all" : key;
      renderDay();
      $("chips").children[keys.indexOf(key)].focus();
    });
    $("chips").append(b);
  });
  $("casePick").replaceChildren();
  const rows = day.cases.filter(x => filter === "all" || x.status === filter);
  rows.forEach(x => $("casePick").add(opt(x.id, x.id + " · " + labels[x.status])));
  $("casePick").disabled = rows.length === 0;
  if (!rows.length) $("casePick").add(opt("", "No cases on this date"));
  chosen = rows[0] || null;
  if (chosen && filter === "all") chosen = rows.find(x => ["market", "activity", "policy"].includes(x.status)) || chosen;
  if (chosen) $("casePick").value = chosen.id;
  g = chosen?.g || 0;
  renderCase();
}

function detail(term, value) {
  const d = document.createElement("div");
  const k = document.createElement("dt");
  const v = document.createElement("dd");
  k.textContent = term; v.textContent = value;
  d.append(k, v);
  return d;
}

function renderCase() {
  const c = chosen;
  $("case").hidden = false;
  $("export").hidden = !c;
  $("case-details").hidden = !c || c.status === "blocked";
  $("blocked").hidden = !!c && c.status !== "blocked";
  $("trace").hidden = !c;
  $("trace").replaceChildren();
  if (!c) {
    $("case-eyebrow").textContent = date(D.days[t].date);
    $("case-name").textContent = "No matching cases";
    $("case-reason").textContent = "There were no accounts with this outcome on the selected session.";
    $("blocked").textContent = "Choose another session or view all outcomes.";
    return;
  }
  $("case-eyebrow").textContent = c.id + " / " + date(D.days[t].date);
  $("case-name").textContent = labels[c.status];
  $("case-reason").textContent = nextSteps[c.status];
  $("trace").append(detail("Rule at cutoff", c.rule + " • prior " + c.priorRule),
    detail("Effective", date(c.effective)), detail("Received", date(c.known)),
    detail("Closing NAV", c.status === "blocked" ? "Not released" : cash.format(c.nav) + " CU"));
  if (c.status === "blocked") {
    $("blocked").textContent = "Source to refresh: Pooled instrument " + c.stale
      + ". Request the dated holdings file and rerun the same trade-date review before closing the exception.";
    return;
  }
  const [previous, market, closing, , cap, prior] = c.trace[g];
  $("bridge-title").textContent = D.groups[g] + " issuer family";
  const steps = [
    ["Prior close", pct(previous), "Opening quantities at previous prices; prior cap " + pct(prior)],
    ["Repriced, no trades", pct(market), "Price effect " + bps(market - previous)],
    ["Actual close", pct(closing), "Net activity effect " + bps(closing - market)],
    ["Current cap", pct(cap), (closing > cap ? "Headroom exceeded by " : "Headroom remaining: ") + Math.abs((closing - cap) * 100).toFixed(1) + " bp"]
  ];
  if (g !== c.g) steps.push(["Account decision driver", D.groups[c.g], "Account outcome refers to the issuer with the smallest closing headroom."]);
  const list = document.createElement("ol"); list.className = "steps";
  for (const [name, value, reason] of steps) {
    const li = document.createElement("li"); const span = document.createElement("span");
    const val = document.createElement("b"); const desc = document.createElement("small");
    if (name === "Current cap") li.className = "cap";
    span.textContent = name; val.textContent = value; desc.textContent = reason;
    li.append(span, val, desc); list.append(li);
  }
  $("bridge").replaceChildren(list);
  renderScenario();
  const ordered = c.trace.map((row, idx) => [row, idx]).sort(([a], [b]) => b[2] - a[2]);
  const ceiling = Math.max(...c.trace.map(row => row[2]), 15);
  $("ranks").replaceChildren();
  for (const [[, , observed, pooled], idx] of ordered) {
    const b = document.createElement("button"); b.type = "button"; b.className = "rank";
    b.dataset.issuer = idx;
    b.setAttribute("aria-pressed", String(idx === g));
    b.setAttribute("aria-label", D.groups[idx] + ", " + pct(observed) + " total, " + pct(pooled) + " pooled");
    const name = document.createElement("span"); name.textContent = D.groups[idx];
    const track = document.createElement("span"); track.className = "bar"; track.setAttribute("aria-hidden", "true");
    const direct = document.createElement("span"); direct.className = "direct"; direct.style.width = Math.max(0, (observed - pooled) / ceiling * 100) + "%";
    const fund = document.createElement("span"); fund.className = "pooled"; fund.style.width = (pooled / ceiling * 100) + "%";
    const value = document.createElement("span"); value.textContent = pct(observed);
    track.append(direct, fund); b.append(name, track, value); $("ranks").append(b);
    b.addEventListener("click", () => { g = idx; renderCase(); $("ranks").querySelector('[data-issuer="' + idx + '"]').focus(); });
  }
}

function scenarioDifference(closing, testCap) {
  const difference = testCap - closing;
  return Math.abs(difference) < 0.0000005 ? 0 : difference;
}

function renderScenario() {
  if (!chosen?.trace) return;
  const [, , closing, , cap] = chosen.trace[g];
  const testCap = scenarioLimit ?? cap;
  const difference = scenarioDifference(closing, testCap);
  $("scenario-cap").value = testCap;
  $("scenario-cap").setAttribute("aria-valuetext", pct(testCap));
  $("scenario-reset").disabled = scenarioLimit === null;
  const status = difference >= 0 ? "within illustrative cap" : "over illustrative cap";
  $("scenario-result").textContent = D.groups[g] + " · " + pct(testCap) + " cap · "
    + status + " (" + (difference >= 0 ? "headroom " : "excess ")
    + (Math.abs(difference) * 100).toFixed(2) + " bp)";
  $("scenario-result").dataset.over = String(difference < 0);
}

$("scenario-cap").addEventListener("input", e => {
  scenarioLimit = Number(e.target.value);
  renderScenario();
});
$("scenario-reset").addEventListener("click", () => {
  scenarioLimit = null;
  renderScenario();
  $("scenario-cap").focus();
});
$("datePick").addEventListener("change", event => { t = Number(event.target.value); renderDay(); });
$("prev").addEventListener("click", () => { t = Math.max(0, t - 1); renderDay(); });
$("next").addEventListener("click", () => { t = Math.min(D.days.length - 1, t + 1); renderDay(); });
$("outcome").addEventListener("change", renderDay);
$("casePick").addEventListener("change", e => { chosen = D.days[t].cases.find(x => x.id === e.target.value); g = chosen.g; scenarioLimit = null; renderCase(); });
$("export").addEventListener("click", () => {
  if (!chosen) return;
  const c = chosen;
  let lines = [["synthetic", "session", "case", "status", "rule", "issuer_family", "prior_pct", "market_only_pct", "closing_pct", "pooled_pct", "current_cap_pct", "prior_cap_pct", "blocked_source", "illustrative_cap_pct", "illustrative_headroom_bp"]];
  const base = ["true", D.days[t].date, c.id, c.status, c.rule];
  if (c.status === "blocked") lines.push([...base, "", "", "", "", "", "", "", "pooled " + c.stale, "", ""]);
  else c.trace.forEach((row, idx) => {
    const active = idx === g;
    const cap = scenarioLimit ?? row[4];
    lines.push([...base, D.groups[idx], ...row, "", active ? cap.toFixed(3) : "",
                active ? (scenarioDifference(row[2], cap) * 100).toFixed(2) : ""]);
  });
  const url = URL.createObjectURL(new Blob([lines.map(x => x.join(",")).join("\n") + "\n"], {type: "text/csv"}));
  const link = document.createElement("a");
  link.href = url; link.download = "mandate-" + c.id + "-" + D.days[t].date + ".csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 3000);
});
$("no-js").hidden = true;
$("interactive").hidden = false;
$("examples").hidden = false;
renderDay();
