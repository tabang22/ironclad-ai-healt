// Ironclad Health - clinical sign-off list page (health workers only).
// The list comes from /api/signoff, which builds it from the rules' code.
"use strict";

const $ = (sel) => document.querySelector(sel);

function el(tag, opts = {}, children = []) {
  const node = document.createElement(tag);
  if (opts.className) node.className = opts.className;
  if (opts.text != null) node.textContent = opts.text; // never innerHTML
  for (const child of children) node.appendChild(child);
  return node;
}

const BASIS_CLASS = {
  "Published source": "basis-published",
  "Ironclad draft - no published number": "basis-draft",
  "Source not recorded - check against SA guidelines": "basis-not-recorded",
};

function itemRow(i) {
  return el("tr", {}, [
    el("td", { className: "signoff-id", text: i.id }),
    el("td", {}, [el("strong", { text: i.rule }), el("div", { className: "muted small", text: i.source })]),
    el("td", { text: i.value }),
    el("td", { text: i.result }),
    el("td", {}, [el("span", { className: `basis ${BASIS_CLASS[i.basis] || ""}`, text: i.basis })]),
    el("td", { className: "signoff-decision", text: "☐ Approve\n☐ Change:" }),
  ]);
}

function render(data) {
  const items = data.sections.flatMap((s) => s.items);
  const count = (b) => items.filter((i) => i.basis === b).length;
  $("#summary").textContent =
    `Rules version ${data.rules_version}. ${items.length} items: ` +
    `${count("Published source")} from a published source, ` +
    `${count("Ironclad draft - no published number")} Ironclad drafts, ` +
    `${count("Source not recorded - check against SA guidelines")} with no source recorded.`;

  const box = $("#sections");
  box.replaceChildren();
  for (const s of data.sections) {
    const table = el("table", { className: "signoff-table" }, [
      el("thead", {}, [el("tr", {}, ["ID", "Rule and source", "Current value", "Result",
        "Basis", "Advisor decision"].map((h) => el("th", { text: h })))]),
      el("tbody", {}, s.items.map(itemRow)),
    ]);
    box.appendChild(el("section", { className: "card signoff-section" }, [
      el("h2", { text: s.title }),
      el("p", { className: "muted", text: s.note }),
      el("div", { className: "table-scroll" }, [table]),
    ]));
  }
}

async function start() {
  try {
    const res = await fetch("/api/signoff", { cache: "no-store", headers: { "X-Ironclad": "1" } });
    if (!res.ok) throw new Error("not allowed");
    render(await res.json());
    $("#signoff-main").hidden = false;
  } catch {
    window.location.replace("/");  // not logged in as a health worker
  }
}

$("#btn-print").addEventListener("click", () => window.print());
start();
