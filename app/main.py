"""Docker Frutiges Management – Backend v1.0."""

import re
import time
from pathlib import Path

from docker.errors import DockerException
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import auth
import docker_ops
from docker_ops import OpError

STATIC_DIR = Path(__file__).parent / "static"
NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}$")
ACTIONS = {"start", "stop", "restart", "update"}

# Automatische API-Doku abgeschaltet: verrät sonst alle Endpunkte.
app = FastAPI(title="Docker Frutiges Management", docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
    return response


@app.exception_handler(OpError)
async def op_error_handler(_: Request, exc: OpError):
    return JSONResponse(status_code=exc.status, content={"detail": exc.message, "output": exc.output})


@app.exception_handler(DockerException)
async def docker_error_handler(_: Request, exc: DockerException):
    return JSONResponse(status_code=502, content={"detail": f"Docker-Fehler: {exc}"})


# ---------- Zugriffsschutz ----------

def logged_in(request: Request) -> bool:
    return auth.is_valid_session(request.cookies.get(auth.COOKIE_NAME))


def require_login(request: Request) -> None:
    if not logged_in(request):
        raise HTTPException(status_code=401, detail="Bitte anmelden.")


def require_login_and_csrf(request: Request) -> None:
    require_login(request)
    # Schutz gegen fremde Webseiten, die Aktionen auslösen wollen: nur unser eigenes JavaScript setzt diesen Header.
    if request.headers.get("X-DFM") != "1":
        raise HTTPException(status_code=403, detail="Ungültige Anfrage.")


def valid_name(name: str) -> str:
    if not NAME_RE.match(name):
        raise HTTPException(status_code=400, detail="Ungültiger Container-Name.")
    return name


# ---------- Seiten ----------

@app.get("/")
def index(request: Request):
    if not logged_in(request):
        return RedirectResponse("/login", status_code=303)
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/login")
def login_page(request: Request):
    if logged_in(request):
        return RedirectResponse("/", status_code=303)
    return FileResponse(STATIC_DIR / "login.html")


# ---------- Anmeldung ----------

class LoginBody(BaseModel):
    username: str
    password: str


@app.get("/api/health")
def health() -> dict:
    return {"ok": True}


@app.get("/api/login-status")
def login_status(request: Request) -> dict:
    return {"configured": auth.is_configured(), "logged_in": logged_in(request)}


@app.post("/api/login")
def login(body: LoginBody, request: Request, response: Response) -> dict:
    if not auth.is_configured():
        raise HTTPException(status_code=503, detail="Login ist noch nicht eingerichtet (DFM_USERNAME / DFM_PASSWORD_HASH in der .env).")
    client = request.client.host if request.client else "?"
    wait = auth.locked_seconds(client)
    if wait:
        raise HTTPException(status_code=429, detail=f"Zu viele Fehlversuche. Bitte in {wait // 60 + 1} Min. erneut versuchen.")
    if not auth.check_credentials(body.username, body.password):
        auth.register_failure(client)
        time.sleep(0.7)  # bremst Durchprobieren
        raise HTTPException(status_code=401, detail="Benutzername oder Passwort falsch.")
    auth.clear_failures(client)
    response.set_cookie(
        auth.COOKIE_NAME, auth.create_session(),
        max_age=auth.SESSION_SECONDS, httponly=True, samesite="strict", secure=auth.COOKIE_SECURE, path="/",
    )
    return {"ok": True}


@app.post("/api/logout")
def logout(request: Request, response: Response) -> dict:
    auth.end_session(request.cookies.get(auth.COOKIE_NAME))
    response.delete_cookie(auth.COOKIE_NAME, path="/")
    return {"ok": True}


# ---------- Container ----------

@app.get("/api/containers", dependencies=[Depends(require_login)])
def list_containers() -> list[dict]:
    return docker_ops.list_all()


@app.get("/api/containers/{name}", dependencies=[Depends(require_login)])
def container_details(name: str) -> dict:
    return docker_ops.details(valid_name(name))


@app.get("/api/containers/{name}/logs", dependencies=[Depends(require_login)])
def container_logs(name: str, tail: int = 200) -> dict:
    return {"logs": docker_ops.logs(valid_name(name), tail)}


@app.post("/api/containers/{name}/{what}", dependencies=[Depends(require_login_and_csrf)])
def container_action(name: str, what: str) -> dict:
    if what not in ACTIONS:
        raise HTTPException(status_code=404, detail="Unbekannte Aktion.")
    return docker_ops.action(valid_name(name), what)
