"""IRONCLAD AI HEALTH - web server.

Serves the web / mobile app and one API endpoint. The Anthropic API key
stays here on the server; the browser or phone never sees it.

Run:
    python -m ironclad_engine.api.server         # this computer only: http://localhost:8000
    python -m ironclad_engine.api.server --lan   # also phones on the same Wi-Fi (see README)
"""
from __future__ import annotations

import argparse
import socket
from typing import Any

from fastapi import Body, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from ironclad_engine.ai import assistant
from ironclad_engine.audit import ai_log
from ironclad_engine.differential import find_possibilities
from ironclad_engine.intake import prepare_patient
from ironclad_engine.intake.catalogue import default_catalogue
from ironclad_engine.knowledge.base import KnowledgeError, load_knowledge_base
from ironclad_engine.safety import signoff
from ironclad_engine.safety.rules import assess
from ironclad_engine.api import v1_api
from ironclad_engine.paths import WEB_DIR

APP_NAME = "IRONCLAD AI HEALTH"

app = FastAPI(title=APP_NAME, docs_url=None, redoc_url=None)
v1_api.install(app)  # V1 patient app API (/api/v1/...) and engine/.env settings


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self'; "
        "script-src 'self'; connect-src 'self'; frame-ancestors 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        # Patient data must not be kept in browser or proxy caches.
        response.headers["Cache-Control"] = "no-store"
    else:
        # Pages, scripts and styles: the browser must ask the server for a
        # newer version every time, so updates show at once.
        response.headers["Cache-Control"] = "no-cache"
    return response


# ------------------------------------------------------------------ API

def _ai_configured() -> bool:
    return assistant.api_key_set()


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"ok": True, "ai_configured": _ai_configured(), "model": assistant.MODEL}


@app.get("/api/signoff")
def signoff_list(request: Request, response: Response) -> dict[str, Any]:
    """Every limit and rule, for clinical sign-off (health workers only)."""
    v1_api.require_health_worker(request, response)
    return signoff.to_dict()


@app.get("/api/knowledge")
def knowledge(request: Request, response: Response) -> dict[str, Any]:
    """The knowledge base and the checker's verdict (health workers only).
    Loaded fresh each time so the preview shows edits straight away."""
    v1_api.require_health_worker(request, response)
    try:
        kb = load_knowledge_base()
    except KnowledgeError as exc:
        return {"ok": False, "errors": str(exc).splitlines()[1:]}
    return {"ok": True, "errors": [], **kb.to_dict()}


@app.get("/api/symptoms")
def symptoms() -> dict[str, Any]:
    """The official symptom list (the "menu" the app shows). DRAFT until reviewed."""
    return default_catalogue().to_dict()


@app.post("/api/check")
def check(request: Request, response: Response,
          payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Run the safety check, then (optionally) ask the AI.

    Only for logged-in health workers. Body: the same JSON as a patient
    file, plus "use_ai": true/false.
    """
    token = v1_api.require_health_worker(request, response)
    use_ai = bool(payload.pop("use_ai", True))
    try:
        patient = prepare_patient(payload)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    assessment = assess(patient)
    differential = find_possibilities(patient)
    result: dict[str, Any] = {
        "safety": assessment.to_dict(),
        # Stage 4: possible illnesses (patients see them too since D34), never saved
        # to a patient's own view, never changes the safety level.
        "possibilities": differential.to_dict(),
        "ai": {"requested": use_ai, "answer": None, "error": None, "audit": None},
    }
    if use_ai:
        # Stage 5a: a checked, structured answer; it cannot change the above.
        run = assistant.run_ai(patient, assessment, differential)
        result["ai"]["answer"] = run.answer
        result["ai"]["error"] = run.error
        # Stage 5b: every AI request is recorded (no patient text stored).
        result["ai"]["audit"] = ai_log.record_ai_request(run, assessment, differential, token)
    return result


# ------------------------------------------------------------------ app

# The service worker must be served from the root so it can control the
# whole site.
@app.get("/sw.js", include_in_schema=False)
def service_worker() -> FileResponse:
    return FileResponse(WEB_DIR / "sw.js", media_type="text/javascript",
                        headers={"Cache-Control": "no-cache"})


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest() -> FileResponse:
    return FileResponse(WEB_DIR / "manifest.webmanifest",
                        media_type="application/manifest+json")


@app.get("/", include_in_schema=False)
def start_page() -> FileResponse:
    """Front door: log in or create an account (patient or health worker)."""
    return FileResponse(WEB_DIR / "app.html", headers={"Cache-Control": "no-cache"})


@app.get("/clinic", include_in_schema=False)
def clinic_page() -> FileResponse:
    """Health worker page. The page sends people who are not logged-in
    health workers back to the front door, and /api/check refuses them."""
    return FileResponse(WEB_DIR / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/clinic/knowledge", include_in_schema=False)
def knowledge_page() -> FileResponse:
    """Knowledge base overview (health workers only, like /clinic)."""
    return FileResponse(WEB_DIR / "knowledge.html", headers={"Cache-Control": "no-cache"})


@app.get("/clinic/knowledge/review", include_in_schema=False)
def review_page() -> FileResponse:
    """Printable clinician review pack (health workers only, like /clinic)."""
    return FileResponse(WEB_DIR / "review.html", headers={"Cache-Control": "no-cache"})


@app.get("/clinic/signoff", include_in_schema=False)
def signoff_page() -> FileResponse:
    """Printable clinical sign-off list (health workers only, like /clinic)."""
    return FileResponse(WEB_DIR / "signoff.html", headers={"Cache-Control": "no-cache"})


@app.get("/app/confirmed", include_in_schema=False)
def email_confirmed() -> FileResponse:
    """Where Supabase sends people after they click the link in their sign-up email."""
    return FileResponse(WEB_DIR / "confirmed.html", headers={"Cache-Control": "no-cache"})


@app.get("/app", include_in_schema=False)
def patient_app() -> FileResponse:
    """Same page as "/" (kept so older links still work)."""
    return FileResponse(WEB_DIR / "app.html", headers={"Cache-Control": "no-cache"})


app.mount("/static",StaticFiles(directory=WEB_DIR / "static"), name="static")


# ------------------------------------------------------------------ run

def _lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # no packet is sent
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(description=f"{APP_NAME} web server")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--lan", action="store_true",
                        help="Allow phones on the same Wi-Fi to connect")
    args = parser.parse_args()

    host = "0.0.0.0" if args.lan else "127.0.0.1"
    print(f"\n  {APP_NAME}")
    print(f"  Log in (everyone):      http://localhost:{args.port}")
    print(f"  Health worker page:     http://localhost:{args.port}/clinic (after logging in)")
    if args.lan:
        print(f"  Open on a phone (same Wi-Fi):  http://{_lan_ip()}:{args.port}")
        print("  WARNING: anyone on this Wi-Fi can open the app. Use only on a")
        print("  trusted clinic network, and only with made-up test patients.")
    if not v1_api.sb.configured():
        print("  NOTE: Supabase is not set up (engine/.env) - nobody can log in.")
    else:
        # Open the connection to Supabase now, so the first login is quicker.
        import threading
        threading.Thread(target=v1_api.sb.warm_up, daemon=True).start()
    if not _ai_configured():
        print("  NOTE: ANTHROPIC_API_KEY is not set - only the safety check will work.")
    else:
        # Load the AI library in the background so the first check is quick.
        import threading
        threading.Thread(target=assistant.preload_sdk, daemon=True).start()
    print("  Press Ctrl+C to stop.\n")
    uvicorn.run(app, host=host, port=args.port)


if __name__ == "__main__":
    main()
