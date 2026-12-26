"""Docker Frutiges Management – Backend v0.1 (nur lesen)."""

import os
from pathlib import Path

import docker
from docker.errors import DockerException
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

DOCKER_HOST = os.getenv("DOCKER_HOST", "tcp://socket-proxy:2375")
STATIC_DIR = Path(__file__).parent / "static"

# Automatische API-Doku abgeschaltet: verrät sonst alle Endpunkte.
app = FastAPI(title="Docker Frutiges Management", docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def get_client() -> docker.DockerClient:
    return docker.DockerClient(base_url=DOCKER_HOST, timeout=10)


def status_of(state: dict) -> str:
    """Docker-Zustand auf einfache Stati abbilden."""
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


@app.get("/api/health")
def health() -> dict:
    return {"ok": True}


@app.get("/api/containers")
def list_containers() -> list[dict]:
    try:
        client = get_client()
        containers = client.containers.list(all=True, ignore_removed=True)
    except DockerException as exc:
        raise HTTPException(status_code=502, detail=f"Docker nicht erreichbar: {exc}") from exc

    result = []
    for c in containers:
        attrs = c.attrs
        state = attrs.get("State", {})
        labels = (attrs.get("Config") or {}).get("Labels") or {}
        result.append(
            {
                "id": c.short_id,
                "name": c.name,
                "image": (attrs.get("Config") or {}).get("Image", ""),
                "status": status_of(state),
                "started_at": state.get("StartedAt"),
                "finished_at": state.get("FinishedAt"),
                "project": labels.get("com.docker.compose.project", ""),
            }
        )
    result.sort(key=lambda x: (x["project"] or "~", x["name"]))
    return result


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
