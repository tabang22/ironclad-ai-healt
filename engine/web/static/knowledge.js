// Ironclad Health - knowledge base overview (health workers only).
"use strict";

const $ = (sel) => document.querySelector(sel);

function el(tag, opts = {}, children = []) {
  const node = document.createElement(tag);
  if (opts.className) node.className = opts.className;
  if (opts.text != null) node.textContent = opts.text; // never innerHTML
  if (opts.href) node.href = opts.href;
  for (const child of children) node.appendChild(child);
  return node;
}

const LICENCE = {
  permitted: ["basis basis-published", "Permitted - may be used"],
  unchecked: ["basis basis-draft", "Not checked yet - cannot be used"],
  restricted: ["basis basis-not-recorded", "Restricted - cannot be used"],
  refused: ["basis basis-not-recorded", "Refused - cannot be used"],
};
const STATUS = {
  draft: "basis basis-draft",
  "clinician-reviewed": "basis basis-published",
  approved: "basis basis-published",
};

function sourceRow(s) {
  const [cls, label] = LICENCE[s.licence.status] || ["basis", s.licence.status];
  const link = el("a", { text: s.title, href: s.url });
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  return el("tr", {}, [
    el("td", {}, [el("strong", { text: s.id }), el("div", {}, [link]),
      el("div", { className: "muted small", text: s.publisher }),
      el("div", { className: "small", text: s.citation ? `Cite as: ${s.citation}` : "" })]),
    el("td", { text: s.edition || String(s.year) }),
    el("td", {}, [el("span", { className: cls, text: label }),
      el("div", { className: "muted small", text: s.licence.terms || s.licence.notes || "" })]),
    el("td", { className: "small", text: s.notes || "" }),
  ]);
}

function conditionsBlock(list) {
  if (!list.length) {
    return el("p", { className: "muted",
      text: "No conditions yet. They are added in Stage 3c, after a source's licence " +
            "has been checked (Stage 3b). The checker refuses any condition before then." });
  }
  const rows = list.map((c) => el("tr", {}, [
    el("td", {}, [el("a", { text: c.name, href: `/clinic/knowledge/review#cond-${c.id}` }),
      el("div", { className: "muted small", text: c.icd10 || "" })]),
    el("td", { text: c.must_not_miss ? "Yes" : "No" }),
    el("td", { text: String(c.findings.length) }),
    el("td", {}, [el("span", { className: STATUS[c.status] || "basis", text: c.status })]),
  ]));
  return el("div", { className: "table-scroll" }, [el("table", { className: "signoff-table" }, [
    el("thead", {}, [el("tr", {}, ["Condition", "Must not miss", "Findings", "Status"]
      .map((h) => el("th", { text: h })))]),
    el("tbody", {}, rows),
  ])]);
}

function render(data) {
  const check = $("#kb-check");
  if (data.ok) {
    check.className = "banner banner-ok";
    check.textContent = "Automatic checker: passed - every rule is met.";
  } else {
    check.className = "banner banner-urgent";
    check.replaceChildren(el("div", { text: "Automatic checker: mistakes found" }),
      el("ul", {}, data.errors.map((e) => el("li", { text: e.replace(/^- /, "") }))));
    $("#kb-main").hidden = false;
    return;
  }
  const c = data.counts;
  $("#kb-summary").textContent =
    `Version ${data.version}. ${c.conditions} conditions (${c.draft} draft, ` +
    `${c["clinician-reviewed"]} reviewed, ${c.approved} approved). ` +
    `${c.sources} sources registered, ${c.usable_sources} with a checked licence.`;
  $("#kb-sources").replaceChildren(...data.sources.map(sourceRow));
  $("#kb-conditions").replaceChildren(conditionsBlock(data.conditions));
  $("#kb-main").hidden = false;
}

async function start() {
  try {
    const res = await fetch("/api/knowledge", { cache: "no-store", headers: { "X-Ironclad": "1" } });
    if (!res.ok) throw new Error("not allowed");
    render(await res.json());
  } catch {
    window.location.replace("/");  // not logged in as a health worker
  }
}
start();
