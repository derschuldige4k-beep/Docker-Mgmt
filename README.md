# Docker Frutiges Management

Eigene Web-Oberfläche zur Verwaltung eines Docker-Homeservers, im Frutiger-Aero-Look
(weitere Designs: Skeuomorph 2010, Metro, Liquid Glass).

## Funktionen (v1.0)

- Übersicht aller Container mit Status (läuft / unhealthy / gestoppt)
- Detailansicht pro Container: Status, Healthcheck, Ports, Netzwerke, Speicher, Compose-Infos, letzte Logs
- Container starten, stoppen, neu starten
- Container aktualisieren: neues Image laden und neu erstellen (`docker compose pull` + `up -d`), nur für Dienste, die mit docker compose unter `COMPOSE_ROOT` laufen
- Login (ein Benutzer), Design-Umschalter

Die App selbst (`docker-frutiges-management`) lässt sich über die Oberfläche nicht stoppen oder aktualisieren, damit man sich nicht aussperrt.

## Aufbau

- `socket-proxy` (tecnativa/docker-socket-proxy): einziger Container mit Zugriff auf den Docker-Socket, gibt nur freigegebene API-Bereiche weiter.
- `app` (Python/FastAPI + HTML/CSS/JS ohne Build-Schritt): die Weboberfläche. Bringt Docker-CLI und compose-Plugin für „Aktualisieren“ mit.

## Installation (Server)

```bash
cd /mnt/data/docker
git clone https://github.com/derschuldige4k-beep/docker-mgmt.git docker-frutiges-management
cd docker-frutiges-management
cp .env.example .env
nano .env                                                   # BIND_IP, DFM_USERNAME setzen
docker compose build app
docker compose run --rm --no-deps app python hash_password.py   # Hash in .env eintragen
docker compose up -d
```

Aufruf im Heimnetz: `http://<BIND_IP>:8088`

## Update der App selbst

```bash
cd /mnt/data/docker/docker-frutiges-management
git pull
docker compose up -d --build
```

## Sicherheit

- Wer die App bedienen kann, kann Container steuern und damit praktisch den ganzen Server. Darum: Login ist Pflicht, und die App ist nur an die LAN-IP gebunden.
- Nicht ohne Weiteres ins Internet stellen. Falls später über Nginx Proxy Manager: nur mit Access List (LAN + Tailscale) und `DFM_COOKIE_SECURE=true`.
- Der Ordner `COMPOSE_ROOT` wird nur lesend eingebunden. Die App kann damit die compose- und `.env`-Dateien der anderen Dienste lesen (nötig für „Aktualisieren“).
- Umgebungsvariablen der Container werden in der Oberfläche nicht angezeigt.
- Keine Secrets ins Repo: `.env` steht in `.gitignore`.
