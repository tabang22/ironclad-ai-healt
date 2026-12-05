"""Ironclad Health V1 - patient self-service API (/api/v1/...).

Journey: register / log in -> personal profile -> enter readings and
symptoms -> the existing safety engine (rules.py) assesses them -> the
result is shown and saved -> view history and trends.

No AI is used in V1. Since D34 (December 2026) the patient's result also
shows the danger combinations, the ranked list of possible illnesses from
the knowledge base, and the type of specialist for each (patient_view).

Everyone logs in with an email address. Each time they log in they first
choose "patient" or "health worker"; the choice must match the account
type set when the account was created ("account type"). Health workers use
the clinician page (/clinic) and /api/check; see require_health_worker.
The account type only decides which screens a person gets. It does NOT
give access to anyone's records: in the database a person only becomes
a clinician when the founder or a clinic admin sets their role.

Login tokens are kept in HttpOnly, SameSite=Strict cookies, so page
JavaScript never sees them. State-changing requests must also send the
X-Ironclad header, which other websites cannot add without permission.
"""
from __future__ import annotations

import os
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal, Optional

from fastapi import APIRouter, Body, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ironclad_engine.api import supabase_rest as sb
from ironclad_engine.differential import find_possibilities
from ironclad_engine.intake import prepare_patient
from ironclad_engine.patient_view import patient_guide
from ironclad_engine.safety.rules import RULES_VERSION, assess

ACCESS_COOKIE = "ic_access"
REFRESH_COOKIE = "ic_refresh"
COOKIE_PATH = "/api"          # sent to /api/v1/... and to /api/check
OLD_COOKIE_PATH = "/api/v1"   # before account types; still removed on log out
ACCOUNT_TYPES = ("patient", "health_worker")
CSRF_HEADER = "x-ironclad"

# What a patient sees. SAFETY.md rule 5: URGENT always shows emergency numbers.
PATIENT_BANNERS = {
    "URGENT": "URGENT: Get medical help now. Call 10177 for an ambulance, "
              "or 112 from a mobile phone.",
    "PRIORITY": "PRIORITY: See a nurse or doctor today.",
    "NONE": "No danger signs found in the information given.",
}
DISCLAIMER = "This is a suggestion, not a diagnosis."

PROFILE_FIELDS = "id,full_name,date_of_birth,sex,conditions,medicines,no_known_allergies"
HISTORY_FIELDS = (
    "id,recorded_at,age_years,pregnant,pregnancy_weeks,bp_systolic,bp_diastolic,"
    "pulse,temperature_c,blood_sugar_mmol,blood_sugar_hi,oxygen_pct,weight_kg,"
    "respiratory_rate,consciousness,on_oxygen,allergies,no_known_allergies,"
    "symptoms,duration,"
    "visit_symptoms(code,name,present,site,duration_days,severity,entered_as),"
    "assessments(id,created_at,level,banner,reasons,reading_problems,notes,missing,rules_version)"
)
MAX_SYMPTOMS = 60
# Earlier visits used to find changes over time (trends/changes.py).
EARLIER_FIELDS = (
    "recorded_at,age_years,pregnant,bp_systolic,bp_diastolic,pulse,temperature_c,"
    "blood_sugar_mmol,oxygen_pct,weight_kg,respiratory_rate,consciousness,on_oxygen"
)
EARLIER_DAYS = 183
SA_ID = re.compile(r"[0-9]{13}")


def _csrf_guard(request: Request) -> None:
    if request.method in {"POST", "PUT", "PATCH", "DELETE"} and \
            request.headers.get(CSRF_HEADER) != "1":
        raise HTTPException(status_code=403, detail="Request blocked.")


router = APIRouter(prefix="/api/v1", dependencies=[Depends(_csrf_guard)])


# ------------------------------------------------------------ sessions

def _set_session(request: Request, response: Response, data: dict[str, Any]) -> None:
    secure = request.url.scheme == "https"
    response.set_cookie(ACCESS_COOKIE, data["access_token"],
                        max_age=max(60, int(data.get("expires_in", 3600)) - 30),
                        httponly=True, samesite="strict", secure=secure, path=COOKIE_PATH)
    response.set_cookie(REFRESH_COOKIE, data["refresh_token"], max_age=60 * 60 * 24 * 14,
                        httponly=True, samesite="strict", secure=secure, path=COOKIE_PATH)


def _clear_session(response: Response) -> None:
    for path in (COOKIE_PATH, OLD_COOKIE_PATH):
        response.delete_cookie(ACCESS_COOKIE, path=path)
        response.delete_cookie(REFRESH_COOKIE, path=path)


def _token(request: Request, response: Response) -> str:
    """The user's access token: from a Bearer header (future Expo app) or cookies."""
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    token = request.cookies.get(ACCESS_COOKIE)
    if token:
        return token
    refresh = request.cookies.get(REFRESH_COOKIE)
    if refresh:
        try:
            data = sb.request("POST", "/auth/v1/token", params={"grant_type": "refresh_token"},
                              json_body={"refresh_token": refresh})
        except sb.SupabaseError:
            _clear_session(response)
            raise HTTPException(status_code=401, detail="Please log in again.")
        _set_session(request, response, data)
        return data["access_token"]
    raise HTTPException(status_code=401, detail="Please log in.")


# ------------------------------------------------------------ models

class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=6, max_length=72)


class SignupIn(Credentials):
    account_type: Literal["patient", "health_worker"]


class LoginIn(Credentials):
    account_type: Literal["patient", "health_worker"]


TYPE_NAMES = {"patient": "patient", "health_worker": "health worker"}


class ProfileIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    date_of_birth: date
    sex: Optional[Literal["F", "M"]] = None
    conditions: list[str] = Field(default_factory=list, max_length=30)
    medicines: list[str] = Field(default_factory=list, max_length=30)
    allergies: list[str] = Field(default_factory=list, max_length=30)
    no_known_allergies: bool = False


def _clean_list(items: list[str]) -> list[str]:
    return [i.strip()[:200] for i in items if i and i.strip()]


# ------------------------------------------------------------ helpers

def _get_profile(token: str) -> Optional[dict[str, Any]]:
    """The user's own patient record, with their current allergies."""
    uid = sb.token_claims(token)["sub"]
    rows = sb.request("GET", "/rest/v1/patients", token=token,
                      params={"user_id": f"eq.{uid}", "select": PROFILE_FIELDS})
    if not rows:
        return None
    profile = rows[0]
    allergies = sb.request("GET", "/rest/v1/patient_allergies", token=token, params={
        "patient_id": f"eq.{profile['id']}", "ended_at": "is.null",
        "entered_in_error": "is.false", "select": "substance,reaction,severity",
        "order": "recorded_at.asc",
    }) or []
    profile["allergies"] = [a["substance"] for a in allergies]
    return profile


def _account(token: str) -> dict[str, Any]:
    """Ask Supabase who this is. Unlike token_claims(), this CHECKS the token,
    so it is safe to use for deciding what a person may do."""
    try:
        user = sb.request("GET", "/auth/v1/user", token=token) or {}
    except sb.SupabaseError as exc:
        if exc.status in (401, 403):
            raise HTTPException(status_code=401, detail="Please log in again.") from exc
        raise
    kind = (user.get("user_metadata") or {}).get("account_type")
    return {"email": user.get("email"),
            "account_type": kind if kind in ACCOUNT_TYPES else None}


def require_health_worker(request: Request, response: Response) -> str:
    """Only logged-in health workers may use /api/check (the clinician page)."""
    _csrf_guard(request)
    token = _token(request, response)
    if _account(token)["account_type"] != "health_worker":
        raise HTTPException(status_code=403,
                            detail="Only health worker accounts can use this page.")
    return token


def _earlier_visits(token: str, patient_id: str,
                    now: datetime) -> tuple[Optional[list[dict[str, Any]]], Optional[str]]:
    """The patient's earlier visits (last ~6 months), newest first.
    If they cannot be loaded the check still runs, with a note."""
    since = (now - timedelta(days=EARLIER_DAYS)).isoformat()
    try:
        rows = sb.request("GET", "/rest/v1/visits", token=token, params={
            "patient_id": f"eq.{patient_id}",
            "recorded_at": f"gte.{since}",
            "select": EARLIER_FIELDS,
            "order": "recorded_at.desc",
            "limit": "50",
        })
    except sb.SupabaseError:
        return None, "Earlier checks could not be loaded, so changes over time were not checked."
    return rows or [], None


def age_on(dob: date, today: date) -> float:
    return round((today - dob).days / 365.25, 2)


# ------------------------------------------------------------ auth

@router.get("/status")
def status() -> dict[str, Any]:
    return {"supabase_configured": sb.configured(), "rules_version": RULES_VERSION}


def confirm_page_url(request: Request) -> str:
    """Where the link in the sign-up email should take people.

    Uses PUBLIC_APP_URL from engine/.env (the address people use to open
    the app, e.g. https://app.example.org) or, if not set, the address of
    this request. Supabase only follows it if it is in the project's list
    of allowed Redirect URLs, so a forged address cannot be used.
    """
    base = os.environ.get("PUBLIC_APP_URL", "").strip().rstrip("/") or         str(request.base_url).rstrip("/")
    return f"{base}/app/confirmed"


@router.post("/auth/signup")
def signup(request: Request, response: Response, body: SignupIn) -> dict[str, Any]:
    try:
        data = sb.request("POST", "/auth/v1/signup",
                          params={"redirect_to": confirm_page_url(request)},
                          json_body={"email": body.email.strip(), "password": body.password,
                                     "data": {"account_type": body.account_type}})
    except sb.SupabaseError as exc:
        raise HTTPException(status_code=400 if exc.status < 500 else 502, detail=exc.message)
    if data and data.get("access_token"):
        _set_session(request, response, data)
        return {"logged_in": True}
    return {"logged_in": False,
            "message": "Account created. Check your email to confirm it, then log in."}


@router.post("/auth/login")
def login(request: Request, response: Response, body: LoginIn) -> dict[str, Any]:
    try:
        data = sb.request("POST", "/auth/v1/token", params={"grant_type": "password"},
                          json_body={"email": body.email.strip(), "password": body.password})
    except sb.SupabaseError as exc:
        raise HTTPException(status_code=400 if exc.status < 500 else 502, detail=exc.message)

    token = data["access_token"]
    current = _account(token)["account_type"]
    if current is None:
        # Account made before account types existed: the first choice is kept.
        sb.request("PUT", "/auth/v1/user", token=token,
                   json_body={"data": {"account_type": body.account_type}})
    elif current != body.account_type:
        try:
            sb.request("POST", "/auth/v1/logout", token=token)  # end the session just made
        except sb.SupabaseError:
            pass
        name = TYPE_NAMES[current]
        raise HTTPException(status_code=403, detail=(
            f"This email is registered as a {name} account. "
            f"Go back and choose \"{name.capitalize()}\", or use a different account."))
    _set_session(request, response, data)
    return {"logged_in": True, "account_type": body.account_type}


@router.post("/auth/logout")
def logout(request: Request, response: Response) -> dict[str, Any]:
    token = request.cookies.get(ACCESS_COOKIE)
    if token:
        try:
            sb.request("POST", "/auth/v1/logout", token=token)
        except sb.SupabaseError:
            pass  # the cookies are removed anyway
    _clear_session(response)
    return {"logged_in": False}


# ------------------------------------------------------------ profile

@router.get("/me")
def me(request: Request, response: Response) -> dict[str, Any]:
    token = _token(request, response)
    account = _account(token)
    profile = _get_profile(token) if account["account_type"] == "patient" else None
    return {**account, "profile": profile}


@router.put("/me/profile")
def save_profile(request: Request, response: Response, body: ProfileIn) -> dict[str, Any]:
    token = _token(request, response)
    name = " ".join(body.full_name.split())
    if not name:
        raise HTTPException(status_code=422, detail="Please enter your name.")
    if SA_ID.search(re.sub(r"[\s.\-]", "", name)):
        raise HTTPException(status_code=422, detail="Do not enter an ID number in the name.")
    if not (date(1900, 1, 1) <= body.date_of_birth <= date.today()):
        raise HTTPException(status_code=422, detail="Please check the date of birth.")
    allergies = _clean_list(body.allergies)
    if allergies and body.no_known_allergies:
        raise HTTPException(status_code=422,
                            detail="You listed allergies and also ticked 'no known allergies'.")
    fields = {
        "full_name": name,
        "date_of_birth": body.date_of_birth.isoformat(),
        "sex": body.sex,
    }
    existing = _get_profile(token)
    if existing:
        rows = sb.request("PATCH", "/rest/v1/patients", token=token, json_body=fields,
                          params={"id": f"eq.{existing['id']}", "select": "id"},
                          prefer="return=representation")
    else:
        rows = sb.request("POST", "/rest/v1/patients", token=token, json_body=fields,
                          params={"select": "id"}, prefer="return=representation")
    # Conditions, medicines and allergies are history: items no longer
    # listed are ended (kept, with a date), never deleted. Migration 0002.
    sb.request("POST", "/rest/v1/rpc/save_patient_history", token=token, json_body={
        "patient": rows[0]["id"],
        "conditions": [{"name": c} for c in _clean_list(body.conditions)],
        "medicines": [{"name": m} for m in _clean_list(body.medicines)],
        "allergies": [{"substance": a} for a in allergies],
        "no_known_allergies": body.no_known_allergies,
    })
    return {"profile": _get_profile(token)}


# ------------------------------------------------------------ checks

@router.post("/me/checks")
def new_check(request: Request, response: Response,
              payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Run the existing safety engine on the user's readings and symptoms, then save."""
    token = _token(request, response)
    profile = _get_profile(token)
    if not profile:
        raise HTTPException(status_code=409, detail="Please complete your profile first.")

    dob = date.fromisoformat(profile["date_of_birth"])
    pregnant = payload.get("pregnant") if profile.get("sex") == "F" else None
    data = {
        "age": age_on(dob, date.today()),
        "sex": profile.get("sex"),
        "pregnant": pregnant,
        "pregnancy_weeks": payload.get("pregnancy_weeks") if pregnant in (True, "yes") else None,
        "readings": payload.get("readings") or {},
        "symptoms": str(payload.get("symptoms") or "")[:2000],
        "duration": str(payload.get("duration") or "")[:200],
        "conditions": profile.get("conditions") or [],
        "medicines": profile.get("medicines") or [],
        "allergies": profile.get("allergies") or [],
        "no_known_allergies": bool(profile.get("no_known_allergies")),
        "structured_symptoms": payload.get("structured_symptoms") or [],
    }
    if not isinstance(data["structured_symptoms"], list) or \
            len(data["structured_symptoms"]) > MAX_SYMPTOMS:
        raise HTTPException(status_code=422, detail="Too many symptoms in one check.")
    try:
        patient = prepare_patient(data)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    now = datetime.now(timezone.utc)
    history, history_note = _earlier_visits(token, profile["id"], now)
    result = assess(patient, history=history, now=now)
    if history_note:
        result.notes.append(history_note)
    level = result.level or "NONE"
    safety = result.to_dict()
    safety["level"] = level
    safety["banner"] = PATIENT_BANNERS[level]
    safety["disclaimer"] = DISCLAIMER
    # D34 (replaces D4 for the patient screen): patients see the danger
    # combinations and the possible illnesses, in plain words, through
    # patient_guide. The NEWS2 score table stays for health workers only.
    safety.pop("patterns", None)
    safety.pop("news2", None)
    try:
        differential = find_possibilities(patient)
    except Exception:   # the safety result must never be lost because of the list
        differential = None
    guide = patient_guide(result, differential, patient.age)

    # The result is always returned, even if saving fails.
    saved, save_error = False, None
    r = patient.readings
    try:
        # One call saves the visit and its symptoms together (all or nothing).
        visit_id = sb.request("POST", "/rest/v1/rpc/record_visit", token=token, json_body={
            "visit": {
                "patient_id": profile["id"],
                "pregnant": patient.pregnant,
                "pregnancy_weeks": patient.pregnancy_weeks,
                "bp_systolic": r.bp_systolic, "bp_diastolic": r.bp_diastolic,
                "pulse": r.pulse, "temperature_c": r.temperature_c,
                "blood_sugar_mmol": r.blood_sugar_mmol, "blood_sugar_hi": r.blood_sugar_hi,
                "oxygen_pct": r.oxygen_pct, "weight_kg": r.weight_kg,
                "respiratory_rate": r.respiratory_rate, "consciousness": r.consciousness,
                "on_oxygen": r.on_oxygen,
                "symptoms": patient.symptoms, "duration": patient.duration,
                "conditions": patient.condition_names, "medicines": patient.medicine_names,
                "allergies": [a.substance for a in patient.allergies],
                "no_known_allergies": patient.no_known_allergies,
                "risk_factors": patient.risk_factors,
            },
            "symptoms": [
                {"code": s.code, "name": s.name, "present": s.present, "site": s.site,
                 "duration_days": s.duration_days, "severity": s.severity,
                 "onset": s.onset, "notes": s.notes, "entered_as": s.entered_as}
                for s in patient.structured_symptoms
            ],
            "exam_findings": [],  # patients do not examine themselves
        })
        sb.request("POST", "/rest/v1/assessments", token=token, json_body={
            "visit_id": visit_id,
            "audience": "patient",
            "level": level,
            "banner": safety["banner"],
            "reasons": result.reasons,
            "reading_problems": result.reading_problems,
            "notes": result.notes,
            "missing": result.missing,
            "signs_found": sorted(result.signs_found),
            "rules_version": RULES_VERSION,
            # Migration 0003. Patterns (possible conditions) are not stored
            # on a patient's copy; the database enforces this too. Since D34
            # they are SHOWN to the patient (guide) but still not saved.
            "news2_total": result.news2.total if result.news2 and result.news2.applies else None,
            "news2_complete": bool(result.news2 and result.news2.applies and result.news2.complete),
            "news2_risk": result.news2.risk if result.news2 else None,
            "patterns": [],
            "changes": [c.to_dict() for c in result.changes],
            "ai_requested": False,
        })
        saved = True
    except sb.SupabaseError as exc:
        if exc.status in (401, 403):
            save_error = "Not saved: please log in again."
        else:
            save_error = f"Not saved: {exc.message}"

    return {"safety": safety, "guide": guide, "saved": saved, "save_error": save_error}


@router.get("/me/history")
def history(request: Request, response: Response) -> dict[str, Any]:
    token = _token(request, response)
    profile = _get_profile(token)
    if not profile:
        return {"visits": []}
    visits = sb.request("GET", "/rest/v1/visits", token=token, params={
        "patient_id": f"eq.{profile['id']}",
        "select": HISTORY_FIELDS,
        "order": "recorded_at.desc",
        "assessments.order": "created_at.desc",
        "limit": "200",
    })
    return {"visits": visits or []}


# ------------------------------------------------------------ install

def _supabase_error(_request: Request, exc: sb.SupabaseError) -> JSONResponse:
    if exc.status in (401, 403):
        return JSONResponse({"detail": "Your session has ended. Please log in again."},
                            status_code=401)
    status_code = exc.status if 400 <= exc.status < 500 else 502
    return JSONResponse({"detail": exc.message}, status_code=status_code)


def install(app: FastAPI) -> None:
    sb.load_env_file()
    app.add_exception_handler(sb.SupabaseError, _supabase_error)
    app.include_router(router)
