// Ironclad Health - front door (log in / create account, patient or health worker)
// and the patient app (profile, checks, history, trends). Health workers are
// sent on to /clinic.
// Login tokens live in HttpOnly cookies set by the server; this script never sees them.
"use strict";

const $ = (sel) => document.querySelector(sel);
const VIEWS = ["choose", "auth", "profile", "check", "result", "history"];
const TYPE_NAMES = { patient: "Patient", health_worker: "Health worker" };
let state = { profile: null };
let chosenType = null;  // chosen on the front door before logging in

// ------------------------------------------------------------ helpers
function el(tag, opts = {}, children = []) {
  const node = document.createElement(tag);
  if (opts.className) node.className = opts.className;
  if (opts.text != null) node.textContent = opts.text; // never innerHTML
  for (const child of children) node.appendChild(child);
  return node;
}
const SVGNS = "http://www.w3.org/2000/svg";
function svg(tag, attrs = {}) {
  const node = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  return node;
}
function list(items) { return el("ul", {}, items.map((t) => el("li", { text: t }))); }
function card(title, items, className = "") {
  return el("div", { className: `card ${className}`.trim() }, [el("h2", { text: title }), list(items)]);
}
function showMsg(id, text) { const m = $(id); m.textContent = text || ""; m.hidden = !text; }
function splitList(text) { return text.split(",").map((s) => s.trim()).filter(Boolean); }
function stripLevel(reason) { return reason.replace(/^\[(URGENT|PRIORITY)\]\s*/, ""); }
function fmtDate(iso) {
  return new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", year: "numeric",
    hour: "2-digit", minute: "2-digit" });
}
function ageFrom(dob) {
  if (!dob) return null;
  const d = new Date(dob + "T00:00:00"), now = new Date();
  let age = now.getFullYear() - d.getFullYear();
  if (now < new Date(now.getFullYear(), d.getMonth(), d.getDate())) age -= 1;
  return age >= 0 ? age : null;
}

class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

async function api(method, path, body) {
  const opts = { method, headers: { "X-Ironclad": "1" }, cache: "no-store" };
  if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(path, opts);
  } catch {
    throw new ApiError(0, "Cannot reach the server. Check the connection and try again.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg = typeof data.detail === "string" ? data.detail : "Please check the form and try again.";
    if (res.status === 401) showView("choose");
    throw new ApiError(res.status, msg);
  }
  return data;
}

function showView(name) {
  for (const v of VIEWS) $(`#view-${v}`).hidden = v !== name;
  const loggedIn = name !== "auth" && name !== "choose";
  $("#tabs").hidden = !loggedIn || !state.profile;
  $("#btn-logout").hidden = !loggedIn;
  for (const b of document.querySelectorAll("#tabs button")) {
    b.setAttribute("aria-current", b.dataset.view === name ? "page" : "false");
  }
  window.scrollTo({ top: 0 });
}

// ------------------------------------------------------------ start
async function start() {
  try {
    const st = await api("GET", "/api/v1/status");
    $("#setup-warning").hidden = st.supabase_configured;
  } catch { /* shown on next action */ }
  try {
    const me = await api("GET", "/api/v1/me");
    afterLogin(me);
  } catch {
    showView("choose");
  }
}

function afterLogin(me) {
  if (me.account_type === "health_worker") {
    window.location.replace("/clinic");
    return;
  }
  if (!me.account_type) {
    showView("choose");  // older session without a type: log in again and choose
    return;
  }
  state.profile = me.profile;
  if (!state.profile) {
    fillProfile(null);
    showView("profile");
  } else {
    prepareCheck();
    showView("check");
  }
}

// ------------------------------------------------------------ 1. choose, then log in
for (const b of document.querySelectorAll("#view-choose [data-type]")) {
  b.addEventListener("click", () => {
    chosenType = b.dataset.type;
    $("#auth-title").textContent = `${TYPE_NAMES[chosenType]}: log in or create account`;
    showMsg("#auth-msg", "");
    showView("auth");
    authForm.elements.email.focus();
  });
}
$("#btn-change-type").addEventListener("click", () => {
  chosenType = null;
  showView("choose");
});

const authForm = $("#auth-form");
authForm.addEventListener("change", () => {
  const signup = authForm.elements.mode.value === "signup";
  $("#btn-auth").textContent = signup ? "Create account" : "Log in";
  authForm.elements.password.autocomplete = signup ? "new-password" : "current-password";
});
authForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  showMsg("#auth-msg", "");
  if (!chosenType) {
    showView("choose");
    return;
  }
  const mode = authForm.elements.mode.value;
  const email = authForm.elements.email.value.trim();
  const password = authForm.elements.password.value;
  if (!email || password.length < 6) {
    showMsg("#auth-msg", "Enter your email and a password of at least 6 characters.");
    return;
  }
  const btn = $("#btn-auth");
  btn.disabled = true;
  try {
    const res = await api("POST", `/api/v1/auth/${mode}`,
      { email, password, account_type: chosenType });
    if (!res.logged_in) {
      showMsg("#auth-msg", res.message || "Please log in.");
      authForm.elements.mode.value = "login";
      $("#btn-auth").textContent = "Log in";
      return;
    }
    authForm.reset();
    afterLogin(await api("GET", "/api/v1/me"));
  } catch (err) {
    showMsg("#auth-msg", err.message);
  } finally {
    btn.disabled = false;
  }
});

$("#btn-logout").addEventListener("click", async () => {
  try { await api("POST", "/api/v1/auth/logout"); } catch { /* ignore */ }
  state = { profile: null };
  $("#trends").replaceChildren();
  $("#history-list").replaceChildren();
  chosenType = null;
  showView("choose");
});

// ------------------------------------------------------------ 2. profile
const profileForm = $("#profile-form");
function fillProfile(p) {
  const f = profileForm.elements;
  f.full_name.value = p?.full_name || "";
  f.date_of_birth.value = p?.date_of_birth || "";
  f.date_of_birth.max = new Date().toISOString().slice(0, 10);
  for (const r of f.sex) r.checked = r.value === p?.sex;
  f.conditions.value = (p?.conditions || []).join(", ");
  f.medicines.value = (p?.medicines || []).join(", ");
  f.allergies.value = (p?.allergies || []).join(", ");
  f.no_known_allergies.checked = Boolean(p?.no_known_allergies);
  updateAge();
}
function updateAge() {
  const age = ageFrom(profileForm.elements.date_of_birth.value);
  $("#age-text").textContent = age == null ? "" : `(age ${age})`;
}
profileForm.elements.date_of_birth.addEventListener("input", updateAge);
profileForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  showMsg("#profile-msg", "");
  const f = profileForm.elements;
  if (!f.full_name.value.trim() || !f.date_of_birth.value) {
    showMsg("#profile-msg", "Please enter your name and date of birth.");
    return;
  }
  try {
    const res = await api("PUT", "/api/v1/me/profile", {
      full_name: f.full_name.value.trim(),
      date_of_birth: f.date_of_birth.value,
      sex: f.sex.value || null,
      conditions: splitList(f.conditions.value),
      medicines: splitList(f.medicines.value),
      allergies: splitList(f.allergies.value),
      no_known_allergies: f.no_known_allergies.checked,
    });
    state.profile = res.profile;
    prepareCheck();
    showView("check");
  } catch (err) {
    showMsg("#profile-msg", err.message);
  }
});

// ------------------------------------------------------------ 3 + 4. check
const checkForm = $("#check-form");
const NUMERIC = ["pregnancy_weeks", "bp_systolic", "bp_diastolic", "pulse",
  "temperature_c", "blood_sugar_mmol", "oxygen_pct", "weight_kg", "respiratory_rate"];

// Symptom list from the engine (knowledge/findings/symptoms.yaml).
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
    input.type = "radio"; input.name = group; input.value = val;
    input.checked = checked; input.defaultChecked = checked;
    return el("label", {}, [input, el("span", { text })]);
  };
  const row = el("div", { className: "symptom-row" }, [
    el("span", { className: "name", text: s.name }),
    el("div", { className: "segmented" }, [
      choice("yes", "Yes"), choice("no", "No"), choice("", "\u2014", true)]),
  ]);
  row.querySelector(".segmented").setAttribute("aria-label", s.name);
  row.addEventListener("change", () => row.classList.toggle("yes", value(group) === "yes"));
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
      text: "Symptom list not available. Describe how you feel below." }));
    return;
  }
  const groups = new Map();
  for (const s of symptomList) {
    if (!groups.has(s.category)) groups.set(s.category, []);
    groups.get(s.category).push(s);
  }
  box.replaceChildren(...[...groups].map(([cat, items]) =>
    el("div", { className: "symptom-group" }, [
      el("h3", { text: CATEGORY_NAMES[cat] || cat }), ...items.map(symptomRow)])));
}
function pickedSymptoms() {
  const out = [];
  for (const s of symptomList) {
    const v = checkForm.elements[`sym:${s.id}`]?.value || "";
    if (v === "yes" || v === "no") out.push({ code: s.id, name: s.name, present: v === "yes" });
  }
  return out;
}

function prepareCheck() {
  checkForm.reset();
  for (const row of document.querySelectorAll(".symptom-row.yes")) row.classList.remove("yes");
  for (const n of NUMERIC) checkForm.elements[n].setAttribute("aria-invalid", "false");
  updatePregnancy();
  showMsg("#check-msg", "");
}
function updatePregnancy() {
  const female = state.profile?.sex === "F";
  $("#pregnancy-box").hidden = !female;
  $("#weeks-field").hidden = !(female && checkForm.elements.pregnant.value === "yes");
}
checkForm.addEventListener("change", updatePregnancy);

function value(name) { return (checkForm.elements[name]?.value || "").trim(); }

function validateCheck() {
  let firstBad = null;
  for (const n of NUMERIC) {
    const field = checkForm.elements[n];
    const v = field.value.trim().replace(",", ".");
    const bad = v !== "" && !/^\d+(\.\d+)?$/.test(v);
    field.setAttribute("aria-invalid", bad ? "true" : "false");
    if (bad && !firstBad) firstBad = field;
  }
  if ((value("bp_systolic") === "") !== (value("bp_diastolic") === "")) {
    return "Enter both blood pressure numbers, or leave both blank.";
  }
  if (firstBad) { firstBad.focus(); return "Please enter numbers only in the marked boxes."; }
  return null;
}

checkForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  showMsg("#check-msg", "");
  const problem = validateCheck();
  if (problem) { showMsg("#check-msg", problem); return; }

  const pregnant = state.profile?.sex === "F" ? checkForm.elements.pregnant.value : "";
  const payload = {
    pregnant,
    pregnancy_weeks: pregnant === "yes" ? value("pregnancy_weeks") : "",
    readings: {
      bp_systolic: value("bp_systolic"),
      bp_diastolic: value("bp_diastolic"),
      pulse: value("pulse"),
      temperature_c: value("temperature_c"),
      blood_sugar_mmol: checkForm.elements.blood_sugar_hi.checked ? "HI" : value("blood_sugar_mmol"),
      oxygen_pct: value("oxygen_pct"),
      weight_kg: value("weight_kg"),
      respiratory_rate: value("respiratory_rate"),
    },
    symptoms: value("symptoms"),
    duration: value("duration"),
    structured_symptoms: pickedSymptoms(),
  };
  const btn = $("#btn-check");
  btn.disabled = true;
  btn.textContent = "Checking…";
  try {
    renderResult(await api("POST", "/api/v1/me/checks", payload));
    showView("result");
  } catch (err) {
    showMsg("#check-msg", err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "Run safety check";
  }
});

// ------------------------------------------------------------ 5 + 6. result
function renderResult(data) {
  const s = data.safety;
  const banner = $("#result-banner");
  banner.className = `banner banner-${s.level === "NONE" ? "ok" : s.level.toLowerCase()}`;
  banner.replaceChildren(el("div", { text: s.banner }));
  if (s.reasons.length) banner.appendChild(list(s.reasons.map(stripLevel)));

  renderGuide(data.guide);

  const box = $("#result-details");
  box.replaceChildren();
  if (s.reading_problems.length) {
    box.appendChild(card("Measure again - these readings do not make sense", s.reading_problems, "problems"));
  }
  if (s.changes && s.changes.length) {
    box.appendChild(card("Changes since your earlier checks", s.changes.map((c) => c.text), "changes"));
  }
  if (s.notes.length) box.appendChild(card("Notes", s.notes));
  if (s.missing.length) box.appendChild(card("Not measured", [s.missing.join(", ")]));
  box.appendChild(el("p", { className: "muted", text: s.disclaimer }));

  $("#result-saved").textContent = data.saved ? "Saved to your history." : (data.save_error || "Not saved.");
}
// D34: danger combinations, possible illnesses and the type of doctor.
const GO_CLASS = { URGENT: "guide-go-urgent", PRIORITY: "guide-go-priority", NONE: "" };
function doctorBox(item, goText) {
  const box = el("div", { className: "guide-doctor" }, [
    el("div", {}, [el("strong", { text: "Specialist: " }), el("span", { text: item.doctor })]),
    el("div", { className: GO_CLASS[item.level] || "", text: `Where to go first: ${goText}` }),
  ]);
  if (item.note) box.appendChild(el("div", { className: "muted", text: item.note }));
  return box;
}
function renderGuide(g) {
  const box = $("#result-guide");
  box.replaceChildren();
  if (!g) return;
  if (g.patterns.length) {
    const c = el("div", { className: "card" }, [
      el("h2", { text: "Danger signs together" }),
      el("p", { className: "muted", text: g.patterns_note }),
    ]);
    for (const p of g.patterns) {
      c.appendChild(el("div", { className: "guide-item" }, [
        el("div", { className: "guide-head" }, [el("strong", { text: p.name })]),
        el("p", { text: `Can lead to: ${p.can_lead_to.join("; ")}` }),
        el("p", { className: "muted", text: `Because of: ${p.found.join(", ")}` }),
        doctorBox(p, p.what_to_do),
      ]));
    }
    box.appendChild(c);
  }
  const c = el("div", { className: "card" }, [
    el("h2", { text: "Possible illnesses" }),
    el("p", { className: "news2-warn", text: g.note }),
  ]);
  if (g.error) {
    c.appendChild(el("p", { className: "form-error", text: g.error }));
  } else if (!g.possibilities.length) {
    c.appendChild(el("p", { className: "muted",
      text: "No illness in the list matches yet. Answer more symptom questions (Yes / No) and add readings." }));
  }
  for (const p of g.possibilities) {
    const item = el("div", { className: "guide-item" }, [
      el("div", { className: "guide-head" }, [
        el("span", { className: "poss-rank", text: String(p.rank) }),
        el("strong", { text: p.name }),
        el("span", { className: "muted small", text: `${p.fits.length} of ${p.signs_total} signs fit` }),
      ]),
    ]);
    if (p.danger_signs.length) {
      item.appendChild(el("p", { className: "guide-go-urgent", text: `Danger signs: ${p.danger_signs.join(", ")}` }));
    }
    if (p.fits.length) item.appendChild(el("p", { text: `Signs that fit: ${p.fits.join(", ")}` }));
    if (p.does_not_fit.length) {
      item.appendChild(el("p", { className: "muted", text: `Signs that do not fit: ${p.does_not_fit.join(", ")}` }));
    }
    item.appendChild(doctorBox(p, p.where_to_go));
    c.appendChild(item);
  }
  c.appendChild(el("p", { className: "muted small",
    text: "Ironclad never names a doctor. Your clinic or GP refers you to a specialist if you need one." }));
  box.appendChild(c);
}
$("#btn-again").addEventListener("click", () => { prepareCheck(); showView("check"); });
$("#btn-to-history").addEventListener("click", () => openHistory());

// ------------------------------------------------------------ 8. history + trends
const METRICS = [
  { title: "Blood pressure", unit: "mmHg", series: [
    { key: "bp_systolic", label: "Top" }, { key: "bp_diastolic", label: "Bottom", dashed: true }] },
  { title: "Pulse", unit: "beats/min", series: [{ key: "pulse" }] },
  { title: "Blood sugar", unit: "mmol/L", series: [{ key: "blood_sugar_mmol" }] },
  { title: "Oxygen", unit: "%", series: [{ key: "oxygen_pct" }] },
  { title: "Breathing rate", unit: "breaths/min", series: [{ key: "respiratory_rate" }] },
  { title: "Temperature", unit: "°C", series: [{ key: "temperature_c" }] },
  { title: "Weight", unit: "kg", series: [{ key: "weight_kg" }] },
];
const LEVEL_TEXT = { URGENT: "Urgent", PRIORITY: "Priority", NONE: "No danger signs" };

async function openHistory() {
  showView("history");
  const trends = $("#trends"), listBox = $("#history-list");
  trends.replaceChildren(el("p", { className: "muted", text: "Loading…" }));
  listBox.replaceChildren();
  let visits;
  try {
    visits = (await api("GET", "/api/v1/me/history")).visits;
  } catch (err) {
    trends.replaceChildren(el("p", { className: "form-error", text: err.message }));
    return;
  }
  trends.replaceChildren();
  if (!visits.length) {
    trends.appendChild(el("p", { className: "muted", text: "No checks yet. Do your first check to start your history." }));
    return;
  }
  const oldestFirst = [...visits].reverse();
  for (const m of METRICS) {
    const chart = lineChart(m, oldestFirst);
    if (chart) trends.appendChild(chart);
  }
  if (!trends.children.length) {
    trends.appendChild(el("p", { className: "muted", text: "Trends appear after two checks with the same reading." }));
  }
  for (const v of visits) listBox.appendChild(historyItem(v));
}

function historyItem(v) {
  const a = (v.assessments || [])[0];
  const level = a?.level || "NONE";
  const readings = [];
  if (v.bp_systolic != null && v.bp_diastolic != null) readings.push(`BP ${v.bp_systolic}/${v.bp_diastolic}`);
  if (v.pulse != null) readings.push(`Pulse ${v.pulse}`);
  if (v.temperature_c != null) readings.push(`${v.temperature_c} °C`);
  if (v.blood_sugar_hi) readings.push("Sugar HI");
  else if (v.blood_sugar_mmol != null) readings.push(`Sugar ${v.blood_sugar_mmol}`);
  if (v.oxygen_pct != null) readings.push(`Oxygen ${v.oxygen_pct}%`);
  if (v.respiratory_rate != null) readings.push(`Breathing ${v.respiratory_rate}/min`);
  if (v.weight_kg != null) readings.push(`${v.weight_kg} kg`);

  const head = el("div", { className: "history-head" }, [
    el("span", { className: `level-badge level-${level.toLowerCase()}`, text: LEVEL_TEXT[level] || level }),
    el("span", { className: "muted", text: fmtDate(v.recorded_at) }),
  ]);
  const item = el("div", { className: "card history-item" }, [head]);
  if (readings.length) item.appendChild(el("p", { text: readings.join(" · ") }));
  const ticked = v.visit_symptoms || [];
  const yes = ticked.filter((s) => s.present).map((s) => s.name);
  const no = ticked.filter((s) => !s.present).map((s) => s.name);
  if (yes.length) item.appendChild(el("p", { text: `Has: ${yes.join(", ")}` }));
  if (no.length) item.appendChild(el("p", { className: "muted", text: `Does not have: ${no.join(", ")}` }));
  if (v.symptoms) item.appendChild(el("p", { className: "muted", text: `In own words: ${v.symptoms}` }));
  if (a?.reasons?.length) item.appendChild(list(a.reasons.map(stripLevel)));
  return item;
}

// Small line chart: one measure per chart, one y-axis, recessive grid,
// 2px lines, 8px points with a surface ring, native hover tooltip per point.
function lineChart(metric, visits) {
  const series = metric.series.map((s) => ({
    ...s,
    points: visits.filter((v) => v[s.key] != null).map((v) => ({ t: new Date(v.recorded_at), v: Number(v[s.key]) })),
  })).filter((s) => s.points.length);
  if (!series.some((s) => s.points.length >= 2)) return null;

  const W = 320, H = 150, L = 36, R = 44, T = 10, B = 22;
  const all = series.flatMap((s) => s.points);
  let yMin = Math.min(...all.map((p) => p.v)), yMax = Math.max(...all.map((p) => p.v));
  const pad = Math.max((yMax - yMin) * 0.15, 1);
  yMin -= pad; yMax += pad;
  const t0 = all.reduce((m, p) => Math.min(m, p.t), Infinity);
  const t1 = all.reduce((m, p) => Math.max(m, p.t), -Infinity);
  const x = (t) => L + (t1 === t0 ? (W - L - R) / 2 : ((t - t0) / (t1 - t0)) * (W - L - R));
  const y = (v) => T + (1 - (v - yMin) / (yMax - yMin)) * (H - T - B);

  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img",
    "aria-label": `${metric.title} over time, ${metric.unit}` });
  for (const f of [0, 0.5, 1]) {
    const v = yMin + f * (yMax - yMin);
    root.appendChild(svg("line", { class: "grid", x1: L, x2: W - R, y1: y(v), y2: y(v) }));
    const label = svg("text", { class: "axis", x: L - 4, y: y(v) + 3, "text-anchor": "end" });
    label.textContent = Math.round(v);
    root.appendChild(label);
  }
  const fmtShort = (t) => new Date(t).toLocaleDateString(undefined, { day: "numeric", month: "short" });
  for (const [t, anchor] of [[t0, "start"], [t1, "end"]]) {
    const label = svg("text", { class: "axis", x: anchor === "start" ? L : W - R, y: H - 6, "text-anchor": anchor });
    label.textContent = fmtShort(t);
    root.appendChild(label);
  }
  for (const s of series) {
    const d = s.points.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)},${y(p.v).toFixed(1)}`).join(" ");
    root.appendChild(svg("path", { class: s.dashed ? "series dashed" : "series", d }));
    for (const p of s.points) {
      const c = svg("circle", { class: "pt", cx: x(p.t), cy: y(p.v), r: 4 });
      const tip = svg("title");
      tip.textContent = `${s.label ? s.label + " " : ""}${p.v} ${metric.unit} - ${fmtDate(p.t)}`;
      c.appendChild(tip);
      root.appendChild(c);
    }
    if (s.label) { // direct label at the line end
      const last = s.points[s.points.length - 1];
      const lab = svg("text", { class: "axis", x: x(last.t) + 6, y: y(last.v) + 3 });
      lab.textContent = s.label;
      root.appendChild(lab);
    }
  }
  const caption = el("figcaption", { text: `${metric.title} (${metric.unit})` });
  if (series.length > 1) { // legend: identity is never color alone
    caption.appendChild(el("span", { className: "legend",
      text: series.map((s) => `${s.label}: ${s.dashed ? "dashed" : "solid"} line`).join(" · ") }));
  }
  return el("figure", { className: "card chart" }, [caption, root]);
}

// ------------------------------------------------------------ tabs
for (const b of document.querySelectorAll("#tabs button")) {
  b.addEventListener("click", () => {
    const view = b.dataset.view;
    if (view === "history") openHistory();
    else if (view === "profile") { fillProfile(state.profile); showView("profile"); }
    else { prepareCheck(); showView("check"); }
  });
}

loadSymptoms();
start();
