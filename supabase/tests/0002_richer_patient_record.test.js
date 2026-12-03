// Tests for migration 0002 (richer patient record) and its security rules.
// Run from this folder:  npm test
import { test, describe, before } from "node:test";
import assert from "node:assert/strict";
import { freshDatabase, refused } from "./helpers.js";

const SYMPTOMS = [
  { code: "abdominal-pain", name: "Abdominal pain", site: "lower right",
    severity: "severe", duration_days: 1, entered_as: "tummy ache" },
  { code: "blood-in-stool", name: "Blood in stool", present: false },
];

describe("patient records their own visit", () => {
  let db, alice, alicePatient, visitId;

  before(async () => {
    db = await freshDatabase();
    alice = await db.newUser("alice@example.test");
    alicePatient = await db.selfRegister(alice, "Alice");
    await db.as(alice);
    visitId = await db.recordVisit({
      patient_id: alicePatient, pulse: 104, temperature_c: 38.4,
      respiratory_rate: 20, consciousness: "alert", on_oxygen: false,
      allergies: ["penicillin"], risk_factors: ["recent travel"],
    }, SYMPTOMS);
  });

  test("the visit is saved with the new readings and snapshots", async () => {
    const v = await db.one("select * from public.visits where id = $1", [visitId]);
    assert.equal(Number(v.respiratory_rate), 20);
    assert.equal(v.consciousness, "alert");
    assert.equal(v.on_oxygen, false);
    assert.deepEqual(v.allergies, ["penicillin"]);
    assert.deepEqual(v.risk_factors, ["recent travel"]);
    assert.equal(v.source, "patient");
    assert.equal(v.symptoms, "");  // free text defaults to empty
  });

  test("symptoms are saved, linked to the right patient, absent ones included", async () => {
    const rows = await db.query(
      "select * from public.visit_symptoms where visit_id = $1 order by name", [visitId]);
    assert.equal(rows.length, 2);
    const [pain, blood] = rows;
    assert.equal(pain.code, "abdominal-pain");
    assert.equal(pain.entered_as, "tummy ache");
    assert.equal(pain.patient_id, alicePatient);
    assert.equal(pain.created_by, alice);
    assert.equal(blood.present, false);
  });

  test("symptoms can never be changed or deleted", async () => {
    await db.asFounder();  // not even the founder
    const msg = await refused(db.query("update public.visit_symptoms set name = 'x'"));
    assert.match(msg, /cannot be changed or deleted/);
    await refused(db.query("delete from public.visit_symptoms"));
  });

  test("another patient cannot see Alice's symptoms or add to her record", async () => {
    const bob = await db.newUser("bob@example.test");
    await db.selfRegister(bob, "Bob");
    await db.as(bob);
    assert.equal((await db.query("select * from public.visit_symptoms")).length, 0);
    await refused(db.recordVisit({ patient_id: alicePatient, pulse: 80 }));
    await refused(db.query(
      "insert into public.visit_symptoms (visit_id, name) values ($1, 'Cough')", [visitId]));
  });

  test("someone not logged in sees nothing and cannot save", async () => {
    await db.asStranger();
    await refused(db.query("select * from public.visit_symptoms"));
    await refused(db.query("select * from public.patient_allergies"));
    await refused(db.recordVisit({ patient_id: alicePatient }));
  });

  test("a patient cannot add examination findings (staff only)", async () => {
    await db.as(alice);
    await refused(db.recordVisit({ patient_id: alicePatient }, [], [{ name: "Tenderness" }]));
  });

  test("details cannot be added to an old visit", async () => {
    await db.asFounder();
    await db.query("alter table public.visits disable trigger visits_immutable");
    await db.query("update public.visits set recorded_at = now() - interval '2 hours' where id = $1",
      [visitId]);
    await db.query("alter table public.visits enable trigger visits_immutable");
    await db.as(alice);
    await refused(db.query(
      "insert into public.visit_symptoms (visit_id, name) values ($1, 'Cough')", [visitId]));
  });
});

describe("saving is all or nothing", () => {
  test("a bad symptom means the visit is not saved either", async () => {
    const db = await freshDatabase();
    const uid = await db.newUser("c@example.test");
    const pid = await db.selfRegister(uid);
    await db.as(uid);
    await refused(db.recordVisit({ patient_id: pid, pulse: 90 },
      [{ name: "Cough", severity: "terrible" }]));
    assert.equal((await db.query("select * from public.visits")).length, 0);
  });

  test("an unknown alertness level is refused", async () => {
    const db = await freshDatabase();
    const uid = await db.newUser("d@example.test");
    const pid = await db.selfRegister(uid);
    await db.as(uid);
    await refused(db.recordVisit({ patient_id: pid, consciousness: "sleepy" }));
  });
});

describe("clinic staff", () => {
  let db, nurseA, nurseB, patientId, visitId;

  before(async () => {
    db = await freshDatabase();
    nurseA = await db.newClinician("nurse.a@example.test", "Clinic A");
    nurseB = await db.newClinician("nurse.b@example.test", "Clinic B");
    await db.as(nurseA.uid);
    patientId = (await db.one(
      "insert into public.patients (file_number, date_of_birth, sex) values ('A-001', '1985-01-01', 'M') returning id"
    )).id;
    visitId = await db.recordVisit({ patient_id: patientId, temperature_c: 39.1 },
      [{ code: "fever", name: "Fever" }],
      [{ name: "Stiff neck", present: false }, { name: "Crackles", site: "right lung base" }]);
  });

  test("a nurse records symptoms and examination findings for a clinic patient", async () => {
    const v = await db.one("select source, clinic_id from public.visits where id = $1", [visitId]);
    assert.equal(v.source, "clinician");
    assert.equal(v.clinic_id, nurseA.clinic);
    const f = await db.query(
      "select * from public.visit_exam_findings where visit_id = $1 order by name", [visitId]);
    assert.equal(f.length, 2);
    assert.equal(f[0].clinic_id, nurseA.clinic);
  });

  test("a nurse at another clinic sees none of it", async () => {
    await db.as(nurseB.uid);
    assert.equal((await db.query("select * from public.visit_symptoms")).length, 0);
    assert.equal((await db.query("select * from public.visit_exam_findings")).length, 0);
    await refused(db.query("select public.save_patient_history($1, '[{\"name\":\"x\"}]'::jsonb)",
      [patientId]));
  });
});

describe("patient history (conditions, medicines, allergies)", () => {
  let db, uid, pid;
  const save = (c, m, a, nka = false) => db.query(
    "select public.save_patient_history($1, $2::jsonb, $3::jsonb, $4::jsonb, $5)",
    [pid, JSON.stringify(c), JSON.stringify(m), JSON.stringify(a), nka]);
  const current = (table) => db.query(
    `select * from public.${table} where patient_id = $1 and ended_at is null order by recorded_at`,
    [pid]);

  before(async () => {
    db = await freshDatabase();
    uid = await db.newUser("e@example.test");
    pid = await db.selfRegister(uid);
    await db.as(uid);
    await save(
      [{ name: "Asthma", since_year: 2010 }, { name: "Hypertension" }],
      [{ name: "Salbutamol", frequency: "when needed" }, { name: "Amlodipine", dose: "5 mg" }],
      [{ substance: "Penicillin", reaction: "rash" }]);
  });

  test("history is saved and the summary on the patient is updated", async () => {
    assert.equal((await current("patient_conditions")).length, 2);
    assert.equal((await current("patient_allergies"))[0].severity, "unknown");
    const p = await db.one("select conditions, medicines from public.patients where id = $1", [pid]);
    assert.deepEqual([...p.conditions].sort(), ["Asthma", "Hypertension"]);
    assert.deepEqual([...p.medicines].sort(), ["Amlodipine", "Salbutamol"]);
  });

  test("saving again with no changes keeps the same entries", async () => {
    const before = (await current("patient_medicines")).map((r) => r.id).sort();
    await save(
      [{ name: "asthma", since_year: 2010 }, { name: "Hypertension" }],
      [{ name: "Salbutamol", frequency: "when needed" }, { name: "Amlodipine", dose: "5 mg" }],
      [{ substance: "Penicillin", reaction: "rash" }]);
    const after = (await current("patient_medicines")).map((r) => r.id).sort();
    assert.deepEqual(after, before);
  });

  test("a stopped medicine is ended, not deleted; a dose change keeps the old dose in history", async () => {
    await save([{ name: "Asthma", since_year: 2010 }, { name: "Hypertension" }],
      [{ name: "Amlodipine", dose: "10 mg" }],
      [{ substance: "Penicillin", reaction: "rash" }]);
    const all = await db.query(
      "select name, dose, ended_at from public.patient_medicines where patient_id = $1 order by recorded_at",
      [pid]);
    assert.equal(all.length, 3);  // Salbutamol (ended), Amlodipine 5 mg (ended), Amlodipine 10 mg
    const now = all.filter((r) => r.ended_at === null);
    assert.deepEqual(now.map((r) => [r.name, r.dose]), [["Amlodipine", "10 mg"]]);
    const p = await db.one("select medicines from public.patients where id = $1", [pid]);
    assert.deepEqual(p.medicines, ["Amlodipine"]);
  });

  test("allergies and 'no known allergies' together are refused", async () => {
    const msg = await refused(save([], [], [{ substance: "Sulfa" }], true));
    assert.match(msg, /no known allergies/);
  });

  test("'no known allergies' ends listed allergies and is stored", async () => {
    await save([], [], [], true);
    assert.equal((await current("patient_allergies")).length, 0);
    const p = await db.one("select no_known_allergies from public.patients where id = $1", [pid]);
    assert.equal(p.no_known_allergies, true);
  });

  test("history entries cannot be deleted, edited, or reopened", async () => {
    const row = await db.one(
      "select id from public.patient_medicines where patient_id = $1 and ended_at is not null limit 1",
      [pid]);
    await refused(db.query("delete from public.patient_medicines where id = $1", [row.id]));
    await refused(db.query("update public.patient_medicines set name = 'x' where id = $1", [row.id]));
    await refused(db.query("update public.patient_medicines set ended_at = null where id = $1", [row.id]));
  });

  test("an entry can be marked 'entered in error' (once)", async () => {
    const row = await db.one(
      "select id from public.patient_medicines where patient_id = $1 and not entered_in_error limit 1",
      [pid]);
    await db.query("update public.patient_medicines set entered_in_error = true where id = $1", [row.id]);
    await refused(db.query(
      "update public.patient_medicines set entered_in_error = false where id = $1", [row.id]));
  });

  test("another user cannot read or change this history", async () => {
    const other = await db.newUser("f@example.test");
    await db.as(other);
    assert.equal((await db.query("select * from public.patient_conditions")).length, 0);
    await refused(db.query("select public.save_patient_history($1)", [pid]));
    await refused(db.query(
      "insert into public.patient_allergies (patient_id, substance) values ($1, 'Latex')", [pid]));
  });
});
