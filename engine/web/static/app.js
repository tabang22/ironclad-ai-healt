// IRONCLAD AI HEALTH - front end.
// Patient data is kept in memory only: never saved in the browser.
"use strict";

const $ = (sel) => document.querySelector(sel);
const form = $("#patient-form");
const results = $("#results");
const btnAi = $("#btn-ai");
const btnSafety = $("#btn-safety");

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
      on_oxygen: value("on_oxygen") ? true : "",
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
  if (safety.notes.length) box.appendChild(card("Notes", safety.notes));
  if (safety.missing.length) {
    box.appendChild(card("Missing readings", [safety.missing.join(", ")]));
  }
}

function renderAi(ai) {
  const out = $("#ai-output");
  out.replaceChildren();
  if (!ai.requested) {
    out.appendChild(el("p", { className: "muted", text: "Not requested (safety check only)." }));
  } else if (ai.error) {
    out.appendChild(el("p", { className: "ai-error", text: ai.error }));
    out.appendChild(el("p", { className: "muted", text: "The safety check above still applies." }));
  } else {
    out.textContent = ai.text;
  }
}

function setBusy(busy, useAi) {
  btnAi.disabled = btnSafety.disabled = busy;
  btnAi.replaceChildren();
  if (busy && useAi) {
    btnAi.appendChild(el("span", { className: "spinner" }));
    btnAi.appendChild(document.createTextNode("Thinking…"));
  } else {
    btnAi.textContent = "Check patient";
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
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    const data = await res.json();
    if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "The server could not read the form.");
    renderSafety(data.safety, payload.file_number);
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
btnSafety.addEventListener("click", () => runCheck(false));

$("#new-patient").addEventListener("click", () => {
  form.reset();
  for (const name of NUMERIC) form.elements[name].setAttribute("aria-invalid", "false");
  for (const row of document.querySelectorAll(".symptom-row.yes")) row.classList.remove("yes");
  updatePregnancy();
  $("#banner").replaceChildren();
  $("#safety").replaceChildren();
  $("#ai-output").replaceChildren();
  results.hidden = true;
  form.hidden = false;
  window.scrollTo({ top: 0 });
  form.elements.file_number.focus();
});

// ------------------------------------------------------------ start
updatePregnancy();
loadStatus();
loadSymptoms();

if ("serviceWorker" in navigator) {
  // Works on localhost and HTTPS. On plain http://192.168.x.x it is skipped.
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}
