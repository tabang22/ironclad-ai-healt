// Helpers for the database tests: build a practice database and act as
// different people (founder, patient, nurse, stranger).
import { readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { PGlite } from "@electric-sql/pglite";

const here = dirname(fileURLToPath(import.meta.url));
const migrationsDir = join(here, "..", "migrations");

/** A fresh practice database with every migration applied, in order. */
export async function freshDatabase() {
  const db = new PGlite();
  await db.exec(readFileSync(join(here, "supabase_stub.sql"), "utf8"));
  const files = readdirSync(migrationsDir).filter((f) => f.endsWith(".sql")).sort();
  for (const f of files) {
    await db.exec(readFileSync(join(migrationsDir, f), "utf8"));
  }
  return new Actor(db);
}

class Actor {
  constructor(db) {
    this.db = db;
  }

  /** Act as the founder in the Supabase dashboard (no login, no rules). */
  async asFounder() {
    await this.db.exec("reset role; select set_config('request.jwt.claim.sub', '', false);");
  }

  /** Act as a logged-in user: every security rule applies. */
  async as(userId) {
    await this.db.exec(
      `reset role; select set_config('request.jwt.claim.sub', '${userId}', false); set role authenticated;`);
  }

  /** Act as someone who is not logged in. */
  async asStranger() {
    await this.db.exec("reset role; select set_config('request.jwt.claim.sub', '', false); set role anon;");
  }

  async query(sql, params = []) {
    return (await this.db.query(sql, params)).rows;
  }

  async one(sql, params = []) {
    return (await this.query(sql, params))[0];
  }

  /** Founder creates a login (the sign-up trigger makes a 'patient' profile). */
  async newUser(email) {
    await this.asFounder();
    return (await this.one("insert into auth.users (email) values ($1) returning id", [email])).id;
  }

  /** Founder creates a clinic and makes a user a clinician there. */
  async newClinician(email, clinicName) {
    const uid = await this.newUser(email);
    const clinic = (await this.one("insert into public.clinics (name) values ($1) returning id",
      [clinicName])).id;
    await this.query("update public.profiles set role = 'clinician', clinic_id = $1 where id = $2",
      [clinic, uid]);
    return { uid, clinic };
  }

  /** A user registers themselves as a patient (V1 self-service). */
  async selfRegister(uid, name = "Test Patient") {
    await this.as(uid);
    return (await this.one(
      "insert into public.patients (full_name, date_of_birth, sex) values ($1, '1990-05-01', 'F') returning id",
      [name])).id;
  }

  /** Save a visit through record_visit(); returns the visit id. */
  async recordVisit(visit, symptoms = [], findings = []) {
    return (await this.one("select public.record_visit($1::jsonb, $2::jsonb, $3::jsonb) as id",
      [JSON.stringify(visit), JSON.stringify(symptoms), JSON.stringify(findings)])).id;
  }
}

/** Expect a database action to be refused. Returns the error message. */
export async function refused(promise) {
  try {
    await promise;
  } catch (e) {
    return e.message;
  }
  throw new Error("Expected the database to refuse this, but it was allowed.");
}
