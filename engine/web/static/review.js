// Ironclad Health - clinician review pack (health workers only, Stage 3d).
// Shows every knowledge-base entry in plain words, ready to print, with
// "Agree / Change" boxes. The data comes from /api/knowledge.
"use strict";

const $ = (sel) => document.querySelector(sel);

function el(tag, opts = {}, children = []) {
  const node = document.createElement(tag);
  if (opts.className) node.className = opts.className;
  if (opts.text != null) node.textContent = opts.text; // never innerHTML
  if (opts.id) node.id = opts.id;
  for (const child of children) node.appendChild(child);
  return node;
}

const STRENGTH = {
  strong: "Strong",
  moderate: "Moderate",
  weak: "Weak",
  against: "Points away",
};
const STATUS_TEXT = {
  draft: "Draft - not reviewed",
  "clinician-reviewed": "Reviewed by a clinician",
  approved: "Approved",
};
const OPERATOR_TEXT = { ">=": "at least", "<=": "at most", ">": "above", "<": "below",
  "==": "equal to", "!=": "not equal to" };
const DECISION = "☐ Agree\n☐ Change:";

let NAMES = {};
let SOURCES = {};
const nameOf = (id) => NAMES[id] || id;

function whereCell(fact) {
  const src = SOURCES[fact.source];
  return el("td", { className: "small" }, [
    el("div", { text: fact.where }),
    el("div", { className: "muted", text: src ? src.short : fact.source }),
  ]);
}

function table(headers, rows) {
  return el("div", { className: "table-scroll" }, [el("table", { className: "signoff-table" }, [
    el("thead", {}, [el("tr", {}, headers.map((h) => el("th", { text: h })))]),
    el("tbody", {}, rows),
  ])]);
}

function factTable(title, items, label, withStrength) {
  if (!items || !items.length) return null;
  const headers = [label, ...(withStrength ? ["How strong (our guess)"] : []),
    "Where in the guideline", "Guideline wording / note", "Your decision"];
  const rows = items.map((f) => el("tr", {}, [
    el("td", {}, [el("strong", { text: label === "Risk factor" || label === "Test"
      ? (f.factor || f.test) : nameOf(f.finding) })]),
    ...(withStrength ? [el("td", { text: STRENGTH[f.strength] || f.strength })] : []),
    whereCell(f),
    el("td", { className: "small", text: f.note || "" }),
    el("td", { className: "signoff-decision", text: DECISION }),
  ]));
  return el("div", {}, [el("h3", { text: title }), table(headers, rows)]);
}

function conditionBlock(c, n) {
  const facts = [
    factTable("Signs and symptoms", c.findings, "Sign", true),
    factTable("What makes it more likely", c.risk_factors, "Risk factor", false),
    factTable("Danger signs (act now)", c.red_flags, "Danger sign", false),
    factTable("Tests the guideline recommends", c.investigations, "Test", false),
  ].filter(Boolean);
  const reviewed = c.review
    ? `Reviewed by ${c.review.reviewed_by} (${c.review.registration}) on ` +
      `${c.review.reviewed_on}; next review ${c.review.next_review}.`
    : "";
  return el("section", { className: "card review-block", id: `cond-${c.id}` }, [
    el("h2", { text: `${n}. ${c.name}` }),
    el("p", {}, [
      el("span", { className: c.status === "draft" ? "basis basis-draft" : "basis basis-published",
        text: STATUS_TEXT[c.status] || c.status }),
      el("span", { className: "muted small", text:
        `  ICD-10 ${c.icd10 || "-"}  ·  Must not miss: ${c.must_not_miss ? "Yes" : "No"}` }),
    ]),
    reviewed ? el("p", { className: "small", text: reviewed }) : el("span"),
    c.notes ? el("p", { className: "small review-notes", text: c.notes }) : el("span"),
    ...facts,
    el("div", { className: "review-overall" }, [
      el("strong", { text: "Overall for this illness: " }),
      el("span", { text: "☐ Accept as it is   ☐ Accept with my changes   ☐ Do not use yet" }),
      el("div", { text: "Anything missing? ____________________________________________" }),
      el("div", { text: "Initials: ________" }),
    ]),
  ]);
}

function readingsBlock(readings) {
  const box = $("#review-readings");
  if (!readings.length) { box.hidden = true; return; }
  const rows = readings.map((r) => el("tr", {}, [
    el("td", {}, [el("strong", { text: r.name })]),
    el("td", { text: `${r.measurement.replace(/_/g, " ")} ${OPERATOR_TEXT[r.operator] || r.operator} ${r.value}` }),
    whereCell(r),
    el("td", { className: "signoff-decision", text: DECISION }),
  ]));
  box.replaceChildren(
    el("h2", { text: "Number rules (from readings)" }),
    el("p", { className: "muted", text: "Limits the illnesses below use. Each comes from the guideline." }),
    table(["Rule", "In numbers", "Where in the guideline", "Your decision"], rows));
}

function render(data) {
  if (!data.ok) {
    const check = $("#review-check");
    check.hidden = false;
    check.className = "banner banner-urgent";
    check.textContent = "The automatic checker found mistakes. Fix them before printing the pack.";
    return;
  }
  NAMES = data.finding_names || {};
  SOURCES = {};
  for (const s of data.sources) {
    SOURCES[s.id] = { short: `${s.publisher}: ${s.title}${s.edition ? ", " + s.edition : ""}`, ...s };
  }
  const used = new Set();
  for (const c of data.conditions) {
    for (const f of [...c.findings, ...c.risk_factors, ...c.red_flags, ...c.investigations]) {
      used.add(f.source);
    }
  }
  for (const r of data.readings || []) used.add(r.source);
  $("#review-sources").replaceChildren(
    el("p", {}, [el("strong", { text: "Source used:" })]),
    el("ul", {}, [...used].map((id) => el("li", { className: "small",
      text: (SOURCES[id] && SOURCES[id].citation) || id }))));

  const c = data.counts;
  $("#review-summary").textContent =
    `Knowledge base ${data.version}: ${c.conditions} illnesses (${c.draft} draft, ` +
    `${c["clinician-reviewed"]} reviewed, ${c.approved} approved) and ` +
    `${(data.readings || []).length} number rules.`;
  readingsBlock(data.readings || []);
  $("#review-conditions").replaceChildren(...data.conditions.map((x, i) => conditionBlock(x, i + 1)));
}

async function start() {
  try {
    const res = await fetch("/api/knowledge", { cache: "no-store", headers: { "X-Ironclad": "1" } });
    if (!res.ok) throw new Error("not allowed");
    render(await res.json());
    $("#review-main").hidden = false;
    if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
  } catch {
    window.location.replace("/");  // not logged in as a health worker
  }
}

$("#btn-print").addEventListener("click", () => window.print());
start();
