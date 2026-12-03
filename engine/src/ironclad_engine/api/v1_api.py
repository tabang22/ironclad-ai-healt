"""Ironclad Health V1 - patient self-service API (/api/v1/...).

Journey: register / log in -> personal profile -> enter readings and
symptoms -> the existing safety engine (rules.py) assesses them -> the
result is shown and saved -> view history and trends.

No AI is used in V1. The existing /api/check endpoint and the clinician
web page are not changed.

Login tokens are kept in HttpOnly, SameSite=Strict cookies, so page
JavaScript never sees them. State-changing requests must also send the
X-Ironclad header, which other websites cannot add without permission.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any, Literal, Optional

from fastapi import APIRouter, Body, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ironclad_engine.api import supabase_rest as sb
from ironclad_engine.models.patient import patient_from_dict
from ironclad_engine.safety.rules import RULES_VERSION, assess

ACCESS_COOKIE = "ic_access"
REFRESH_COOKIE = "ic_refresh"
COOKIE_PATH = "/api/v1"
CSRF_HEADER = "x-ironclad"

# What a patient sees. SAFETY.md rule 5: URGENT always shows emergency numbers.
PATIENT_BANNERS = {
    "URGENT": "URGENT: Get medical help now. Call 10177 for an ambulance, "
              "or 112 from a mobile phone.",
    "PRIORITY": "PRIORITY: See a nurse or doctor today.",
    "NONE": "No danger signs found in the information given.",
}
DISCLAIMER = "This is a suggestion, not a diagnosis."

PROFILE_FIELDS = "id,full_name,date_of_birth,sex,conditions,medicines"
HISTORY_FIELDS = (
    "id,recorded_at,age_years,pregnant,pregnancy_weeks,bp_systolic,bp_diastolic,"
    "pulse,temperature_c,blood_sugar_mmol,blood_sugar_hi,oxygen_pct,weight_kg,"
    "symptoms,duration,"
    "assessments(id,created_at,level,banner,reasons,reading_problems,notes,missing,rules_version)"
)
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
    response.delete_cookie(ACCESS_COOKIE, path=COOKIE_PATH)
    response.delete_cookie(REFRESH_COOKIE, path=COOKIE_PATH)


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


class ProfileIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    date_of_birth: date
    sex: Optional[Literal["F", "M"]] = None
    conditions: list[str] = Field(default_factory=list, max_length=30)
    medicines: list[str] = Field(default_factory=list, max_length=30)


def _clean_list(items: list[str]) -> list[str]:
    return [i.strip()[:200] for i in items if i and i.strip()]


# ------------------------------------------------------------ helpers

def _get_profile(token: str) -> Optional[dict[str, Any]]:
    uid = sb.token_claims(token)["sub"]
    rows = sb.request("GET", "/rest/v1/patients", token=token,
                      params={"user_id": f"eq.{uid}", "select": PROFILE_FIELDS})
    return rows[0] if rows else None


def age_on(dob: date, today: date) -> float:
    return round((today - dob).days / 365.25, 2)


# ------------------------------------------------------------ auth

@router.get("/status")
def status() -> dict[str, Any]:
    return {"supabase_configured": sb.configured(), "rules_version": RULES_VERSION}


@router.post("/auth/signup")
def signup(request: Request, response: Response, body: Credentials) -> dict[str, Any]:
    try:
        data = sb.request("POST", "/auth/v1/signup",
                          json_body={"email": body.email.strip(), "password": body.password})
    except sb.SupabaseError as exc:
        raise HTTPException(status_code=400 if exc.status < 500 else 502, detail=exc.message)
    if data and data.get("access_token"):
        _set_session(request, response, data)
        return {"logged_in": True}
    return {"logged_in": False,
            "message": "Account created. Check your email to confirm it, then log in."}


@router.post("/auth/login")
def login(request: Request, response: Response, body: Credentials) -> dict[str, Any]:
    try:
        data = sb.request("POST", "/auth/v1/token", params={"grant_type": "password"},
                          json_body={"email": body.email.strip(), "password": body.password})
    except sb.SupabaseError as exc:
        raise HTTPException(status_code=400 if exc.status < 500 else 502, detail=exc.message)
    _set_session(request, response, data)
    return {"logged_in": True}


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
    claims = sb.token_claims(token)
    return {"email": claims.get("email"), "profile": _get_profile(token)}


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
    fields = {
        "full_name": name,
        "date_of_birth": body.date_of_birth.isoformat(),
        "sex": body.sex,
        "conditions": _clean_list(body.conditions),
        "medicines": _clean_list(body.medicines),
    }
    existing = _get_profile(token)
    if existing:
        rows = sb.request("PATCH", "/rest/v1/patients", token=token, json_body=fields,
                          params={"id": f"eq.{existing['id']}", "select": PROFILE_FIELDS},
                          prefer="return=representation")
    else:
        rows = sb.request("POST", "/rest/v1/patients", token=token, json_body=fields,
                          params={"select": PROFILE_FIELDS}, prefer="return=representation")
    return {"profile": rows[0] if rows else None}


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
    }
    try:
        patient = patient_from_dict(data)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    result = assess(patient)
    level = result.level or "NONE"
    safety = result.to_dict()
    safety["level"] = level
    safety["banner"] = PATIENT_BANNERS[level]
    safety["disclaimer"] = DISCLAIMER

    # The result is always returned, even if saving fails.
    saved, save_error = False, None
    r = patient.readings
    try:
        visits = sb.request("POST", "/rest/v1/visits", token=token, prefer="return=representation",
                            params={"select": "id,recorded_at"}, json_body={
            "patient_id": profile["id"],
            "pregnant": patient.pregnant,
            "pregnancy_weeks": patient.pregnancy_weeks,
            "bp_systolic": r.bp_systolic, "bp_diastolic": r.bp_diastolic,
            "pulse": r.pulse, "temperature_c": r.temperature_c,
            "blood_sugar_mmol": r.blood_sugar_mmol, "blood_sugar_hi": r.blood_sugar_hi,
            "oxygen_pct": r.oxygen_pct, "weight_kg": r.weight_kg,
            "symptoms": patient.symptoms, "duration": patient.duration,
            "conditions": patient.condition_names, "medicines": patient.medicine_names,
        })
        sb.request("POST", "/rest/v1/assessments", token=token, json_body={
            "visit_id": visits[0]["id"],
            "audience": "patient",
            "level": level,
            "banner": safety["banner"],
            "reasons": result.reasons,
            "reading_problems": result.reading_problems,
            "notes": result.notes,
            "missing": result.missing,
            "signs_found": sorted(result.signs_found),
            "rules_version": RULES_VERSION,
            "ai_requested": False,
        })
        saved = True
    except sb.SupabaseError as exc:
        if exc.status in (401, 403):
            save_error = "Not saved: please log in again."
        else:
            save_error = f"Not saved: {exc.message}"

    return {"safety": safety, "saved": saved, "save_error": save_error}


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
