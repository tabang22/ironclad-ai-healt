// Tests for migration 0003 (NEWS2 score, danger patterns and changes saved
// with each result). Run from this folder:  npm test
import { test, describe, before } from "node:test";
import assert from "node:assert/strict";
import { freshDatabase, refused } from "./helpers.js";

const CHANGE = JSON.stringify([{ key: "oxygen_drop", level: "PRIORITY",
  text: "Oxygen fell from 97% to 92%", source: "BTS 2017" }]);
const PATTERN = JSON.stringify([{ key: "meningitis", name: "Meningitis warning",
  level: "URGENT", infections: ["bacterial meningitis"] }]);

const saveResult = (db, visitId, audience, extra = {}) => db.one(
  `insert into public.assessments (visit_id, audience, level, rules_version,
     news2_total, news2_complete, news2_risk, patterns, changes)
   values ($1, $2, 'PRIORITY', 'test', $3, $4, $5, $6::jsonb, $7::jsonb) returning *`,
  [visitId, audience, extra.news2_total ?? 3, extra.news2_complete ?? true,
   extra.news2_risk ?? "low-medium", extra.patterns ?? "[]", extra.changes ?? CHANGE]);

describe("patient saves a result", () => {
  let db, uid, visitId;

  before(async () => {
    db = await freshDatabase();
    uid = await db.newUser("p@example.test");
    const pid = await db.selfRegister(uid);
    await db.as(uid);
    visitId = await db.recordVisit({ patient_id: pid, oxygen_pct: 92 });
  });

  test("score and changes are saved", async () => {
    const row = await saveResult(db, visitId, "patient");
    assert.equal(row.news2_total, 3);
    assert.equal(row.news2_risk, "low-medium");
    assert.equal(row.changes[0].key, "oxygen_drop");
    assert.deepEqual(row.patterns, []);
  });

  test("a patient's copy can never hold the possible-conditions list (D4)", async () => {
    const msg = await refused(saveResult(db, visitId, "patient", { patterns: PATTERN }));
    assert.match(msg, /patient_copy_has_no_patterns/);
  });

  test("impossible scores and wrong shapes are refused", async () => {
    await refused(saveResult(db, visitId, "patient", { news2_total: 25 }));
    await refused(saveResult(db, visitId, "patient", { news2_risk: "terrible" }));
    await refused(saveResult(db, visitId, "patient", { changes: '{"not": "a list"}' }));
  });

  test("saved results still cannot be changed", async () => {
    await refused(db.query("update public.assessments set news2_total = 0"));
  });
});

describe("health worker saves a result", () => {
  test("a clinic's copy may hold the danger patterns", async () => {
    const db = await freshDatabase();
    const nurse = await db.newClinician("n@example.test", "Clinic A");
    await db.as(nurse.uid);
    const pid = (await db.one(
      "insert into public.patients (file_number, date_of_birth, sex) values ('A-1', '1980-01-01', 'F') returning id"
    )).id;
    const visitId = await db.recordVisit({ patient_id: pid, temperature_c: 38.6 });
    const row = await saveResult(db, visitId, "clinician", { patterns: PATTERN });
    assert.equal(row.patterns[0].key, "meningitis");
  });
});

describe("older results", () => {
  test("results saved before 0003 get empty lists, not errors", async () => {
    const db = await freshDatabase();
    const uid = await db.newUser("o@example.test");
    const pid = await db.selfRegister(uid);
    await db.as(uid);
    const visitId = await db.recordVisit({ patient_id: pid });
    const row = await db.one(
      `insert into public.assessments (visit_id, audience, level, rules_version)
       values ($1, 'patient', 'NONE', 'old') returning *`, [visitId]);
    assert.deepEqual(row.patterns, []);
    assert.deepEqual(row.changes, []);
    assert.equal(row.news2_total, null);
  });
});
