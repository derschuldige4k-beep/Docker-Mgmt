# Docker Frutiges Management

Eigene Web-Oberfläche zur Verwaltung eines Docker-Homeservers, im Frutiger-Aero-Look
(weitere Designs: Skeuomorph 2010, Metro, Liquid Glass).

**Stand:** v0.1.1 – Container-Liste mit Status (nur lesen), Design-Umschalter.

## Aufbau

- `socket-proxy` (tecnativa/docker-socket-proxy): einziger Container mit Zugriff auf den Docker-Socket, gibt nur freigegebene API-Bereiche weiter.
- `app` (Python/FastAPI + HTML/CSS/JS ohne Build-Schritt): die Weboberfläche.

## Installation (Server)

```bash
cd /mnt/data/docker
git clone https://github.com/derschuldige4k-beep/docker-mgmt.git docker-frutiges-management
cd docker-frutiges-management
cp .env.example .env
nano .env          # BIND_IP auf die LAN-IP des Servers setzen
docker compose up -d --build
```

Aufruf im Heimnetz: `http://<BIND_IP>:8088`

## Sicherheit

- Die App ist nicht für das öffentliche Internet gedacht, nur für LAN bzw. Tailscale.
- Keine Secrets ins Repo: `.env` ist in `.gitignore`.
