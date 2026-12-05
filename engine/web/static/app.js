// IRONCLAD AI HEALTH - front end.
// Patient data is kept in memory only: never saved in the browser.
"use strict";

const $ = (sel) => document.querySelector(sel);
const form = $("#patient-form");
const results = $("#results");
const btnAi = $("#btn-ai");

// ------------------------------------------------------------ helpers
function el(tag, opts = {}, children = []) {
  const node = document.createElement(tag);
  if (opts.className) node.className = opts.className;
  if (opts.text != null) node.textContent = opts.text; // never innerHTML
  for (const child of children) node.appendChild(child);
  return node;
}

function list(items) {
  return el("ul", {}, items.map((t) => el("li", { text: t })));
}

function card(title, items, className = "") {
  return el("div", { className: `card ${className}`.trim() }, [
    el("h2", { text: title }),
    list(items),
  ]);
}

function value(name) {
  const field = form.elements[name];
  if (!field) return "";
  if (field instanceof RadioNodeList) return field.value || "";
  if (field.type === "checkbox") return field.checked;
  return field.value.trim();
}

function splitList(text) {
  return text.split(",").map((s) => s.trim()).filter(Boolean);
}

// ------------------------------------------------------------ AI status
async function loadStatus() {
  const pill = $("#ai-status");
  try {
    const res = await fetch("/api/health", { cache: "no-store" });
    const data = await res.json();
    if (data.ai_configured) {
      pill.textContent = "AI ready";
      pill.className = "pill pill-ok";
    } else {
      pill.textContent = "AI off";
      pill.className = "pill pill-warn";
      pill.title = "No API key on the server. Only the safety check will work.";
    }
  } catch {
    pill.textContent = "Offline";
    pill.className = "pill pill-warn";
  }
}

// ------------------------------------------------------------ form logic
function updatePregnancy() {
  const female = value("sex") === "F";
  $("#pregnancy").hidden = !female;
  $("#weeks-field").hidden = !(female && value("pregnant") === "yes");
}
form.addEventListener("change", updatePregnancy);

const NUMERIC = ["age", "pregnancy_weeks", "bp_systolic", "bp_diastolic", "pulse",
  "temperature_c", "blood_sugar_mmol", "oxygen_pct", "weight_kg", "respiratory_rate"];

// ------------------------------------------------------------ symptom list
// Loaded from the engine (/api/symptoms), which reads
// knowledge/findings/symptoms.yaml. Each symptom gets Yes / No / not asked.
let symptomList = [];

const CATEGORY_NAMES = {
  general: "General", respiratory: "Chest and breathing",
  gastrointestinal: "Stomach and bowel", neurological: "Head and nerves",
  urinary: "Urine", skin: "Skin",
};

function symptomRow(s) {
  const group = `sym:${s.id}`;
  const choice = (val, text, checked = false) => {
    const input = el("input");
    input.type = "radio";
    input.name = group;
    input.value = val;
    input.checked = checked;
    input.defaultChecked = checked; // "New patient" resets to "not asked"
    return el("label", {}, [input, el("span", { text })]);
  };
  const row = el("div", { className: "symptom-row" }, [
    el("span", { className: "name", text: s.name }),
    el("div", { className: "segmented" }, [
      choice("yes", "Yes"), choice("no", "No"), choice("", "—", true),
    ]),
  ]);
  row.querySelector(".segmented").setAttribute("aria-label", s.name);
  row.addEventListener("change", () => {
    row.classList.toggle("yes", value(group) === "yes");
  });
  return row;
}

async function loadSymptoms() {
  const box = $("#symptom-picker");
  try {
    const res = await fetch("/api/symptoms", { cache: "no-store" });
    if (!res.ok) throw new Error();
    symptomList = (await res.json()).symptoms;
  } catch {
    box.replaceChildren(el("p", { className: "hint",
      text: "Symptom list not available. Use the free-text box below." }));
    return;
  }
  const groups = new Map();
  for (const s of symptomList) {
    if (!groups.has(s.category)) groups.set(s.category, []);
    groups.get(s.category).push(s);
  }
  box.replaceChildren(...[...groups].map(([cat, items]) =>
    el("div", { className: "symptom-group" }, [
      el("h3", { text: CATEGORY_NAMES[cat] || cat }),
      ...items.map(symptomRow),
    ])));
}

function pickedSymptoms() {
  const out = [];
  for (const s of symptomList) {
    const v = value(`sym:${s.id}`);
    if (v === "yes" || v === "no") out.push({ code: s.id, name: s.name, present: v === "yes" });
  }
  return out;
}

function validate() {
  let firstBad = null;
  for (const name of NUMERIC) {
    const field = form.elements[name];
    const v = field.value.trim().replace(",", ".");
    const bad = v !== "" && !/^\d+(\.\d+)?$/.test(v);
    field.setAttribute("aria-invalid", bad ? "true" : "false");
    if (bad && !firstBad) firstBad = field;
  }
  const sys = value("bp_systolic"), dia = value("bp_diastolic");
  if ((sys === "") !== (dia === "")) {
    return { field: form.elements[sys === "" ? "bp_systolic" : "bp_diastolic"],
             message: "Enter both blood pressure numbers, or leave both blank." };
  }
  if (firstBad) return { field: firstBad, message: "Please enter numbers only in the marked boxes." };
  return null;
}

function buildPayload(useAi) {
  const sex = value("sex");
  const pregnant = sex === "F" ? value("pregnant") : "";
  return {
    use_ai: useAi,
    file_number: value("file_number"),
    age: value("age"),
    sex,
    pregnant,
    pregnancy_weeks: pregnant === "yes" ? value("pregnancy_weeks") : "",
    readings: {
      bp_systolic: value("bp_systolic"),
      bp_diastolic: value("bp_diastolic"),
      pulse: value("pulse"),
      temperature_c: value("temperature_c"),
      blood_sugar_mmol: value("blood_sugar_hi") ? "HI" : value("blood_sugar_mmol"),
      oxygen_pct: value("oxygen_pct"),
      weight_kg: value("weight_kg"),
      respiratory_rate: value("respiratory_rate"),
      consciousness: value("consciousness"),
      on_oxygen: value("on_oxygen"),
    },
    symptoms: value("symptoms"),
    duration: value("duration"),
    structured_symptoms: pickedSymptoms(),
    conditions: splitList(value("conditions")),
    medicines: splitList(value("medicines")),
    allergies: splitList(value("allergies")),
    no_known_allergies: value("no_known_allergies"),
  };
}

// ------------------------------------------------------------ rendering
function renderSafety(safety, fileNumber) {
  const banner = $("#banner");
  banner.hidden = false;
  banner.replaceChildren();
  if (safety.level === "URGENT" || safety.level === "PRIORITY") {
    banner.className = `banner banner-${safety.level.toLowerCase()}`;
    banner.appendChild(el("div", { text: safety.banner }));
    banner.appendChild(list(safety.reasons));
  } else {
    banner.className = "banner banner-ok";
    banner.textContent = "No danger signs found by the fixed rules in the information given.";
  }

  const box = $("#safety");
  box.replaceChildren();
  if (fileNumber) {
    box.appendChild(el("p", { className: "muted", text: `File number: ${fileNumber}` }));
  }
  if (safety.reading_problems.length) {
    box.appendChild(card("Measure again - these readings do not make sense",
      safety.reading_problems, "problems"));
  }
  if (safety.patterns && safety.patterns.length) box.appendChild(patternsCard(safety.patterns));
  if (safety.changes && safety.changes.length) {
    box.appendChild(card("Changes since earlier checks", safety.changes.map((c) => c.text), "changes"));
  }
  if (safety.news2) box.appendChild(news2Card(safety.news2));
  if (safety.notes.length) box.appendChild(card("Notes", safety.notes));
  if (safety.missing.length) {
    box.appendChild(card("Missing readings", [safety.missing.join(", ")]));
  }
}

// Dangerous combinations (Stage 2b): one block per pattern found.
function labelled(label, text, className = "") {
  return el("p", { className }, [el("strong", { text: `${label}: ` }), el("span", { text })]);
}

function patternsCard(patterns) {
  const box = el("div", { className: "card patterns" });
  box.appendChild(el("h2", { text: "Danger patterns (signs found together)" }));
  for (const p of patterns) {
    const css = p.urgency.toLowerCase().replace(" ", "-");  // urgent, priority, tb-test, assess
    const item = el("div", { className: `pattern pattern-${css}` }, [
      el("div", { className: "pattern-head" }, [
        el("span", { className: "pattern-badge", text: p.urgency }),
        el("strong", { text: p.name }),
      ]),
      labelled("Could be", p.infections.join(" or ")),
      labelled("Urgency", p.urgency_text, "pattern-urgency"),
      labelled("Found", p.found.join(", ")),
      labelled("Action", p.action, "pattern-advice"),
    ]);
    if (p.missing.length) {
      item.appendChild(el("p", { className: "news2-warn", text: `Not measured: ${p.missing.join(", ")}` }));
    }
    item.appendChild(el("p", { className: "muted small", text: `Source: ${p.source}` }));
    box.appendChild(item);
  }
  box.appendChild(el("p", { className: "muted small",
    text: "These are possibilities to act on, not diagnoses. Draft - not yet signed off by a clinician." }));
  return box;
}

// NEWS2 early-warning score: total, risk, and points for each measurement.
function news2Card(n) {
  const box = el("div", { className: "card news2" });
  box.appendChild(el("h2", { text: "Early-warning score (NEWS2)" }));
  if (!n.applies) {
    box.appendChild(list(n.notes));
    return box;
  }
  const risk = n.risk || "unknown";
  const headline = n.complete
    ? `Score ${n.total} - ${risk} risk`
    : `Score at least ${n.total} - INCOMPLETE`;
  box.appendChild(el("p", { className: `news2-total news2-${risk}`, text: headline }));
  if (n.response) box.appendChild(el("p", { text: n.response }));
  if (!n.complete) {
    box.appendChild(el("p", { className: "news2-warn",
      text: `Missing: ${n.missing.join(", ")}. Do not treat this as low risk - ` +
            "measure these and check again." }));
  }
  const rows = n.parts.map((p) => el("tr", { className: p.points === 3 ? "news2-three" : "" }, [
    el("td", { text: p.name }),
    el("td", { text: p.value == null ? "not measured" : String(p.value) }),
    el("td", { text: p.points == null ? "-" : String(p.points) }),
  ]));
  box.appendChild(el("table", { className: "news2-table" }, [
    el("thead", {}, [el("tr", {}, [
      el("th", { text: "Measurement" }), el("th", { text: "Value" }), el("th", { text: "Points" }),
    ])]),
    el("tbody", {}, rows),
  ]));
  if (n.notes.length) box.appendChild(list(n.notes));
  box.appendChild(el("p", { className: "muted small",
    text: `Source: ${n.source}. Draft - limits not yet signed off by a clinician.` }));
  return box;
}

// Possible illnesses (Stage 4): from the knowledge base, no AI.
// Full detail for health workers (patients get a plain version, D34). Never changes the safety level above.
function shortWhere(e) {
  return e.where.replace(/^Chapter \d+, /, "").replace(/ \(page/, " (p.");
}

function evidenceList(items, withWhere = true) {
  return el("ul", { className: "poss-list" }, items.map((e) => el("li", {}, [
    el("span", { text: e.text }),
    ...(withWhere ? [el("span", { className: "muted small", text: `  - STG ${shortWhere(e)}` })] : []),
  ])));
}

function possibilityBlock(p, n) {
  const head = el("div", { className: "pattern-head" }, [
    el("span", { className: "poss-rank", text: String(n) }),
    el("strong", { text: p.name }),
  ]);
  if (p.must_not_miss) head.appendChild(el("span", { className: "pattern-badge", text: "MUST NOT MISS" }));
  const item = el("div", { className: `possibility${p.danger_signs.length ? " poss-danger" : ""}` }, [
    head,
    el("p", { className: "muted small",
      text: `${p.fits.length} of ${p.signs_total} listed signs fit · points ${p.score}` }),
  ]);
  if (p.danger_signs.length) {
    item.appendChild(el("p", { className: "news2-warn", text: "Danger sign present - the guideline says act now / refer:" }));
    item.appendChild(evidenceList(p.danger_signs));
  }
  item.appendChild(el("p", {}, [el("strong", { text: "Fits:" })]));
  item.appendChild(evidenceList(p.fits));
  if (p.does_not_fit.length) {
    item.appendChild(el("p", {}, [el("strong", { text: "Does not fit:" })]));
    item.appendChild(evidenceList(p.does_not_fit));
  }
  if (p.ask_about.length) item.appendChild(labelled("Ask about", p.ask_about.join(", ")));
  if (p.measure.length) item.appendChild(labelled("Measure", p.measure.join(", ")));
  if (p.risk_factors.length) {
    item.appendChild(labelled("Also ask (risk factors)", p.risk_factors.map((r) => r.text).join("; ")));
  }
  if (p.tests.length) {
    item.appendChild(labelled("Tests the guideline suggests", p.tests.map((t) => t.text).join("; ")));
  }
  return item;
}

function renderPossibilities(d) {
  const box = $("#possibilities");
  box.replaceChildren();
  if (!d) return;
  const cardBox = el("div", { className: "card possibilities" });
  cardBox.appendChild(el("h2", { text: "Possible illnesses to consider" }));
  cardBox.appendChild(el("p", { className: "news2-warn", text: d.note }));
  if (d.error) {
    cardBox.appendChild(el("p", { className: "ai-error", text: d.error }));
  } else if (!d.possibilities.length) {
    cardBox.appendChild(el("p", { className: "muted",
      text: "No illness in the library matches yet. Answer more symptom questions (Yes / No) and add readings." }));
  } else {
    d.possibilities.forEach((p, i) => cardBox.appendChild(possibilityBlock(p, i + 1)));
  }
  if (d.not_considered.length) {
    cardBox.appendChild(el("p", { className: "muted small", text: `Not considered: ${d.not_considered.join("; ")}.` }));
  }
  cardBox.appendChild(el("p", { className: "muted small",
    text: `Knowledge base ${d.kb_version || "-"}. Source: Standard Treatment Guidelines, PHC level 2024 ` +
          "(updated March 2026). Order = Ironclad draft points (sign-off list, section I)." }));
  box.appendChild(cardBox);
}

function renderAi(ai) {
  const out = $("#ai-output");
  out.replaceChildren();
  if (!ai.requested) {
    out.appendChild(el("p", { className: "muted", text: "Not requested." }));
  } else if (ai.error) {
    out.appendChild(el("p", { className: "ai-error", text: ai.error }));
    out.appendChild(el("p", { className: "muted", text: "The safety check above still applies." }));
  } else if (ai.answer) {
    out.replaceChildren(...aiAnswerParts(ai.answer));
  }
  // Stage 5b: was this AI request recorded?
  if (ai.audit) {
    out.appendChild(el("p", { className: ai.audit.saved ? "muted small" : "news2-warn",
      text: ai.audit.note }));
  }
}

// Stage 5: the AI's checked answer, box by box. Never innerHTML.
function aiAnswerParts(a) {
  const parts = [];
  const section = (title, items) => {
    if (items && items.length) parts.push(el("h3", { text: title }), list(items));
  };
  if (a.extra_warnings && a.extra_warnings.length) {
    parts.push(el("div", { className: "banner banner-priority" }, [
      el("div", { text: "Extra warning from the AI (the safety check above still applies)" }),
      list(a.extra_warnings),
    ]));
  }
  if (a.reminders && a.reminders.length) {
    parts.push(el("div", { className: "banner banner-priority" }, [
      el("div", { text: "Reminder from the software" }), list(a.reminders)]));
  }
  if (a.summary) parts.push(el("p", { className: "ai-summary", text: a.summary }));
  const libraryTag = (x) => (x.library_id ? "" : " (not in the Ironclad library - check the guideline)");
  if (a.top_three && a.top_three.length) {
    parts.push(el("h3", { text: "Top 3 most likely (AI suggestion)" }));
    parts.push(el("ol", { className: "ai-top3" }, a.top_three.map((x) => el("li", {}, [
      el("strong", { text: x.name }),
      el("span", { className: "muted small", text: libraryTag(x) }),
      el("div", { text: x.reason }),
    ]))));
  }
  section("All possible illnesses to consider",
    (a.all_possibilities || []).map((x) => `${x.name}${libraryTag(x)}: ${x.reason}`));
  section("Questions to ask", a.questions_to_ask);
  section("Missing information", a.missing_information);
  const removed = (a.checks && a.checks.removed) || [];
  parts.push(el("p", { className: removed.length ? "news2-warn" : "muted small",
    text: removed.length
      ? `Automatic checks removed ${removed.length} item(s) from the AI answer:`
      : "Automatic checks: passed." }));
  if (removed.length) parts.push(list(removed));
  parts.push(el("p", { className: "muted small",
    text: `${a.disclaimer || ""} (${a.model || "AI"}, instructions ${a.prompt_version || "-"})` }));
  return parts;
}

function setBusy(busy, useAi) {
  btnAi.disabled = busy;
  btnAi.replaceChildren();
  if (busy && useAi) {
    btnAi.appendChild(el("span", { className: "spinner" }));
    btnAi.appendChild(document.createTextNode("Thinking…"));
  } else {
    btnAi.textContent = "Check patient using AI";
  }
}

// ------------------------------------------------------------ submit
async function runCheck(useAi) {
  const err = $("#form-error");
  err.hidden = true;
  const problem = validate();
  if (problem) {
    err.textContent = problem.message;
    err.hidden = false;
    problem.field.focus();
    return;
  }

  const payload = buildPayload(useAi);
  setBusy(true, useAi);
  try {
    const res = await fetch("/api/check", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Ironclad": "1" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    if (res.status === 401 || res.status === 403) {
      window.location.replace("/");  // logged out, or not a health worker
      return;
    }
    const data = await res.json();
    if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "The server could not read the form.");
    renderSafety(data.safety, payload.file_number);
    renderPossibilities(data.possibilities);
    renderAi(data.ai);
    results.hidden = false;
    form.hidden = true;
    window.scrollTo({ top: 0, behavior: "smooth" });
  } catch (e) {
    err.textContent = e instanceof TypeError
      ? "Cannot reach the server. Check the connection and try again."
      : e.message;
    err.hidden = false;
  } finally {
    setBusy(false, useAi);
  }
}

form.addEventListener("submit", (e) => { e.preventDefault(); runCheck(true); });

$("#new-patient").addEventListener("click", () => {
  form.reset();
  for (const name of NUMERIC) form.elements[name].setAttribute("aria-invalid", "false");
  for (const row of document.querySelectorAll(".symptom-row.yes")) row.classList.remove("yes");
  updatePregnancy();
  $("#banner").replaceChildren();
  $("#safety").replaceChildren();
  $("#possibilities").replaceChildren();
  $("#ai-output").replaceChildren();
  results.hidden = true;
  form.hidden = false;
  window.scrollTo({ top: 0 });
  form.elements.file_number.focus();
});

// ------------------------------------------------------------ login
// Only logged-in health workers may use this page. Anyone else is sent to
// the front door. (The server also refuses /api/check to anyone else.)
async function requireHealthWorker() {
  try {
    const res = await fetch("/api/v1/me", { cache: "no-store" });
    if (!res.ok) throw new Error("not logged in");
    const me = await res.json();
    if (me.account_type !== "health_worker") throw new Error("not a health worker");
    $("#who").textContent = me.email || "";
    $("#clinic-main").hidden = false;
    return true;
  } catch {
    window.location.replace("/");
    return false;
  }
}

$("#btn-logout").addEventListener("click", async () => {
  try {
    await fetch("/api/v1/auth/logout", { method: "POST", headers: { "X-Ironclad": "1" } });
  } catch { /* the front door will ask to log in anyway */ }
  window.location.replace("/");
});

// ------------------------------------------------------------ start
requireHealthWorker().then((ok) => {
  if (!ok) return;
  updatePregnancy();
  loadStatus();
  loadSymptoms();
});

if ("serviceWorker" in navigator) {
  // Works on localhost and HTTPS. On plain http://192.168.x.x it is skipped.
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}
