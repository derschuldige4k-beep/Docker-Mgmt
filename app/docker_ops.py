"""Alles, was mit Docker spricht: Liste, Details, Logs, Aktionen und Aktualisieren."""

import os
import subprocess
import threading
from pathlib import Path

import docker

DOCKER_HOST = os.getenv("DOCKER_HOST", "tcp://socket-proxy:2375")
# Ordner, unter dem die compose-Dateien der Dienste liegen (read-only in die App eingebunden).
COMPOSE_ROOT = Path(os.getenv("COMPOSE_ROOT", "/mnt/data/docker")).resolve()
# Der eigene Stack: wird nicht über die Oberfläche gestoppt oder aktualisiert.
OWN_PROJECT = os.getenv("DFM_PROJECT", "docker-frutiges-management")

PULL_TIMEOUT = 900   # Sekunden für "docker compose pull"
UP_TIMEOUT = 300     # Sekunden für "docker compose up -d"

L_PROJECT = "com.docker.compose.project"
L_SERVICE = "com.docker.compose.service"
L_WORKDIR = "com.docker.compose.project.working_dir"
L_FILES = "com.docker.compose.project.config_files"
L_ENVFILES = "com.docker.compose.project.environment_file"

_update_lock = threading.Lock()


class OpError(Exception):
    """Fehler mit verständlicher Meldung für die Oberfläche."""

    def __init__(self, message: str, status: int = 400, output: str = ""):
        super().__init__(message)
        self.message = message
        self.status = status
        self.output = output


def client() -> docker.DockerClient:
    return docker.DockerClient(base_url=DOCKER_HOST, timeout=30)


def status_of(state: dict) -> str:
    raw = state.get("Status", "")
    health = (state.get("Health") or {}).get("Status")
    if raw == "running":
        if health == "unhealthy":
            return "unhealthy"
        if health == "starting":
            return "starting"
        return "running"
    if raw == "restarting":
        return "restarting"
    return "stopped"


def _labels(attrs: dict) -> dict:
    return (attrs.get("Config") or {}).get("Labels") or {}


def is_protected(attrs: dict) -> bool:
    return _labels(attrs).get(L_PROJECT) == OWN_PROJECT


def _inside_root(path_str: str) -> Path | None:
    """Pfad nur zulassen, wenn er wirklich unter COMPOSE_ROOT liegt."""
    try:
        p = Path(path_str).resolve()
    except (OSError, RuntimeError):
        return None
    if p == COMPOSE_ROOT or COMPOSE_ROOT in p.parents:
        return p
    return None


def update_info(attrs: dict) -> tuple[bool, str]:
    """Kann dieser Container über die Oberfläche aktualisiert werden? (ja/nein, Grund)"""
    labels = _labels(attrs)
    if is_protected(attrs):
        return False, "Eigener Stack: bitte per Terminal aktualisieren."
    if not (labels.get(L_PROJECT) and labels.get(L_SERVICE) and labels.get(L_WORKDIR)):
        return False, "Nicht mit docker compose erstellt."
    if not _inside_root(labels[L_WORKDIR]):
        return False, f"compose-Ordner liegt nicht unter {COMPOSE_ROOT}."
    return True, ""


def find(name: str):
    try:
        return client().containers.get(name)
    except docker.errors.NotFound as exc:
        raise OpError(f"Container „{name}“ nicht gefunden.", 404) from exc


# ---------- Lesen ----------

def summary(c) -> dict:
    attrs = c.attrs
    state = attrs.get("State", {})
    return {
        "id": c.short_id,
        "name": c.name,
        "image": (attrs.get("Config") or {}).get("Image", ""),
        "status": status_of(state),
        "started_at": state.get("StartedAt"),
        "finished_at": state.get("FinishedAt"),
        "project": _labels(attrs).get(L_PROJECT, ""),
    }


def list_all() -> list[dict]:
    result = [summary(c) for c in client().containers.list(all=True, ignore_removed=True)]
    result.sort(key=lambda x: (x["project"] or "~", x["name"]))
    return result


def details(name: str) -> dict:
    c = find(name)
    attrs = c.attrs
    state = attrs.get("State", {})
    config = attrs.get("Config") or {}
    host = attrs.get("HostConfig") or {}
    net = attrs.get("NetworkSettings") or {}
    labels = _labels(attrs)

    ports = []
    for container_port, bindings in (net.get("Ports") or {}).items():
        if not bindings:
            ports.append({"container": container_port, "host": ""})
            continue
        for b in bindings:
            ports.append({"container": container_port, "host": f"{b.get('HostIp') or '0.0.0.0'}:{b.get('HostPort')}"})

    networks = [
        {"name": n, "ip": (v or {}).get("IPAddress", "")}
        for n, v in (net.get("Networks") or {}).items()
    ]
    mounts = [
        {
            "type": m.get("Type", ""),
            "source": m.get("Name") if m.get("Type") == "volume" else m.get("Source", ""),
            "destination": m.get("Destination", ""),
            "rw": bool(m.get("RW")),
        }
        for m in attrs.get("Mounts") or []
    ]

    health = state.get("Health") or {}
    last_check = (health.get("Log") or [{}])[-1] if health.get("Log") else {}
    restart = host.get("RestartPolicy") or {}
    can_update, update_reason = update_info(attrs)

    # Umgebungsvariablen werden bewusst NICHT ausgegeben (enthalten oft Passwörter).
    return {
        **summary(c),
        "full_id": c.id,
        "image_id": (attrs.get("Image") or "").replace("sha256:", "")[:12],
        "created": attrs.get("Created"),
        "exit_code": state.get("ExitCode"),
        "restart_count": attrs.get("RestartCount", 0),
        "restart_policy": restart.get("Name") or "no",
        "health": {
            "status": health.get("Status", ""),
            "failing_streak": health.get("FailingStreak", 0),
            "last_output": (last_check.get("Output") or "").strip()[-500:],
        },
        "ports": ports,
        "networks": networks,
        "mounts": mounts,
        "compose": {
            "project": labels.get(L_PROJECT, ""),
            "service": labels.get(L_SERVICE, ""),
            "working_dir": labels.get(L_WORKDIR, ""),
        },
        "protected": is_protected(attrs),
        "can_update": can_update,
        "update_reason": update_reason,
    }


def logs(name: str, tail: int = 200) -> str:
    tail = max(10, min(tail, 1000))
    c = find(name)
    return c.logs(tail=tail, timestamps=True).decode("utf-8", errors="replace")


# ---------- Aktionen ----------

def action(name: str, what: str) -> dict:
    c = find(name)
    if is_protected(c.attrs):
        raise OpError("Eigener Stack: bitte per Terminal steuern.", 403)
    if what == "start":
        c.start()
    elif what == "stop":
        c.stop(timeout=30)
    elif what == "restart":
        c.restart(timeout=30)
    elif what == "update":
        return update(c)
    else:
        raise OpError("Unbekannte Aktion.", 400)
    return {"result": "ok"}


def _run(cmd: list[str], timeout: int) -> subprocess.CompletedProcess:
    env = {**os.environ, "DOCKER_HOST": DOCKER_HOST}
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired as exc:
        raise OpError("Zeitüberschreitung beim Aktualisieren.", 504) from exc
    except FileNotFoundError as exc:
        raise OpError("docker compose ist im App-Container nicht verfügbar.", 500) from exc


def _tail(text: str, lines: int = 40) -> str:
    return "\n".join(text.strip().splitlines()[-lines:])


def update(c) -> dict:
    """Neues Image laden (pull) und den Dienst neu erstellen (up -d), wie im Terminal."""
    ok, reason = update_info(c.attrs)
    if not ok:
        raise OpError(reason, 400)

    labels = _labels(c.attrs)
    project, service = labels[L_PROJECT], labels[L_SERVICE]
    workdir = _inside_root(labels[L_WORKDIR])

    cmd = ["docker", "compose", "-p", project, "--project-directory", str(workdir)]
    for f in filter(None, labels.get(L_FILES, "").split(",")):
        p = _inside_root(f)
        if not p:
            raise OpError(f"compose-Datei liegt nicht unter {COMPOSE_ROOT}: {f}", 400)
        cmd += ["-f", str(p)]
    for f in filter(None, labels.get(L_ENVFILES, "").split(",")):
        p = _inside_root(f)
        if p:
            cmd += ["--env-file", str(p)]

    if not _update_lock.acquire(blocking=False):
        raise OpError("Es läuft bereits eine Aktualisierung. Bitte kurz warten.", 409)
    try:
        old_image = c.attrs.get("Image")

        pull = _run(cmd + ["pull", service], PULL_TIMEOUT)
        if pull.returncode != 0:
            raise OpError("Image konnte nicht geladen werden.", 502, _tail(pull.stdout + pull.stderr))

        up = _run(cmd + ["up", "-d", "--no-deps", service], UP_TIMEOUT)
        if up.returncode != 0:
            raise OpError("Container konnte nicht neu erstellt werden.", 502, _tail(up.stdout + up.stderr))

        new = client().containers.list(
            all=True, filters={"label": [f"{L_PROJECT}={project}", f"{L_SERVICE}={service}"]}
        )
        new_image = new[0].attrs.get("Image") if new else None
        return {
            "result": "updated" if new_image and new_image != old_image else "current",
            "name": new[0].name if new else c.name,
            "output": _tail(pull.stdout + pull.stderr + up.stdout + up.stderr),
        }
    finally:
        _update_lock.release()
