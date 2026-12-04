// Tests for migration 0004 (a record of every AI request). Run from this
// folder:  npm test
import { test, describe, before } from "node:test";
import assert from "node:assert/strict";
import { freshDatabase, refused } from "./helpers.js";

const HASH = "a".repeat(64);

const addRecord = (db, extra = {}) => db.one(
  `insert into public.ai_audit (outcome, model, prompt_version, rules_version, kb_version,
     input_sha256, safety_level, possibility_ids, raw_answer, checked_answer, removed, error)
   values ($1, 'claude-opus-5-5', 'p2', 'r5', 'kb3', $2, $3, $4, $5::jsonb, $6::jsonb, $7::jsonb, $8)
   returning *`,
  [extra.outcome ?? "answered", extra.hash ?? HASH, extra.level ?? "NONE",
   extra.ids ?? ["malaria"], extra.raw ?? '{"summary": "Could be malaria."}',
   extra.checked ?? '{"summary": "Could be malaria."}', extra.removed ?? "[]",
   extra.error ?? null]);

describe("adding AI records", () => {
  let db, nurse, other;

  before(async () => {
    db = await freshDatabase();
    nurse = await db.newClinician("n@example.test", "Clinic A");
    other = await db.newClinician("o@example.test", "Clinic B");
  });

  test("a logged-in health worker can add a record; the database fills in who and where", async () => {
    await db.as(nurse.uid);
    const row = await addRecord(db);
    assert.equal(row.user_id, nurse.uid);
    assert.equal(row.clinic_id, nurse.clinic);
    assert.deepEqual(row.possibility_ids, ["malaria"]);
  });

  test("you cannot write a record in someone else's name", async () => {
    await db.as(nurse.uid);
    await refused(db.query(
      `insert into public.ai_audit (user_id, outcome, prompt_version, rules_version, input_sha256)
       values ($1, 'answered', 'p', 'r', $2)`, [other.uid, HASH]));
  });

  test("an error record must say what went wrong", async () => {
    await db.as(nurse.uid);
    await refused(addRecord(db, { outcome: "error" }));
    const row = await addRecord(db, { outcome: "error", error: "AI not available: no API key." });
    assert.equal(row.outcome, "error");
  });

  test("wrong shapes are refused", async () => {
    await db.as(nurse.uid);
    await refused(addRecord(db, { hash: "patient text here" }));   // must be a fingerprint
    await refused(addRecord(db, { outcome: "maybe" }));
    await refused(addRecord(db, { level: "LOW" }));
    await refused(addRecord(db, { removed: '{"not": "a list"}' }));
  });

  test("someone not logged in cannot add a record", async () => {
    await db.asStranger();
    await refused(addRecord(db));
  });
});

describe("reading and keeping AI records", () => {
  let db, nurse, admin, outsider;

  before(async () => {
    db = await freshDatabase();
    nurse = await db.newClinician("n@example.test", "Clinic A");
    outsider = await db.newClinician("x@example.test", "Clinic B");
    admin = { uid: await db.newUser("admin@example.test") };
    await db.query("update public.profiles set role = 'clinic_admin', clinic_id = $1 where id = $2",
      [nurse.clinic, admin.uid]);
    await db.as(nurse.uid);
    await addRecord(db);
  });

  test("you can read your own records", async () => {
    await db.as(nurse.uid);
    assert.equal((await db.query("select * from public.ai_audit")).length, 1);
  });

  test("the clinic admin can read the clinic's records", async () => {
    await db.as(admin.uid);
    assert.equal((await db.query("select * from public.ai_audit")).length, 1);
  });

  test("a health worker at another clinic cannot", async () => {
    await db.as(outsider.uid);
    assert.equal((await db.query("select * from public.ai_audit")).length, 0);
  });

  test("records can never be changed or deleted", async () => {
    await db.as(nurse.uid);
    await refused(db.query("update public.ai_audit set outcome = 'error', error = 'x'"));
    await refused(db.query("delete from public.ai_audit"));
    await db.asFounder();
    await refused(db.query("delete from public.ai_audit"));
  });
});
