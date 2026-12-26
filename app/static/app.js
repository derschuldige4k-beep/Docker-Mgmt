// Docker Frutiges Management – Frontend v1.0
"use strict";

const STATUS = {
  running: { label: "Läuft", cls: "running" },
  unhealthy: { label: "Unhealthy", cls: "unhealthy" },
  starting: { label: "Startet", cls: "starting" },
  restarting: { label: "Startet neu", cls: "starting" },
  stopped: { label: "Gestoppt", cls: "stopped" },
};
const ORBS = ["yellow", "blue", "green", "aqua"];
const REFRESH_MS = 5000;
// Container, über die evtl. der eigene Zugriff oder das DNS läuft: extra Warnung.
const CRITICAL = /tailscale|proxy|pihole|adguard|wireguard|vpn/i;
const rtf = new Intl.RelativeTimeFormat("de", { numeric: "auto" });

const $ = (id) => document.getElementById(id);
let current = null;   // Name des Containers in der Detailansicht
let busy = false;     // läuft gerade eine Aktion?

// ---------- Hilfsfunktionen ----------

function relative(iso) {
  if (!iso) return "";
  const t = new Date(iso);
  if (isNaN(t) || t.getFullYear() < 2000) return "";
  const sec = Math.round((t - Date.now()) / 1000);
  const units = [["year", 31536000], ["month", 2592000], ["day", 86400], ["hour", 3600], ["minute", 60]];
  for (const [unit, size] of units) {
    if (Math.abs(sec) >= size) return rtf.format(Math.round(sec / size), unit);
  }
  return "gerade eben";
}

function dateTime(iso) {
  if (!iso) return "–";
  const t = new Date(iso);
  if (isNaN(t) || t.getFullYear() < 2000) return "–";
  return t.toLocaleString("de-DE");
}

function orbFor(name) {
  let h = 0;
  for (const ch of name) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return ORBS[h % ORBS.length];
}

function paintOrb(el, name) {
  el.className = "orb " + orbFor(name);
  el.textContent = name.charAt(0).toUpperCase();
}

function paintStatus(el, status) {
  const s = STATUS[status] || STATUS.stopped;
  el.className = "status " + s.cls;
  el.querySelector(".slabel").textContent = s.label;
}

function showError(msg) {
  $("error").textContent = msg;
  $("error").hidden = !msg;
}

let toastTimer;
function toast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, 6000);
}

async function api(path, options = {}) {
  const opts = { cache: "no-store", ...options, headers: { ...(options.headers || {}) } };
  if (opts.method && opts.method !== "GET") opts.headers["X-DFM"] = "1";
  const res = await fetch(path, opts);
  if (res.status === 401) {
    location.replace("/login");
    throw new Error("Bitte anmelden.");
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(body.detail || `Fehler ${res.status}`);
    err.output = body.output || "";
    throw err;
  }
  return body;
}

// Definitionsliste (Beschriftung → Wert) sicher als Text aufbauen.
function fillList(dl, rows) {
  dl.replaceChildren();
  if (rows.length === 0) rows = [["", "Keine Angaben"]];
  for (const [label, value] of rows) {
    const dt = document.createElement("dt");
    dt.textContent = label;
    const dd = document.createElement("dd");
    dd.textContent = value === "" || value == null ? "–" : String(value);
    dl.append(dt, dd);
  }
}

// ---------- Übersicht ----------

function renderList(containers) {
  const list = $("list");
  const tpl = $("row-tpl");
  list.replaceChildren();

  if (containers.length === 0) {
    const p = document.createElement("p");
    p.className = "empty";
    p.textContent = "Keine Container gefunden.";
    list.append(p);
  }

  for (const c of containers) {
    const row = tpl.content.firstElementChild.cloneNode(true);
    row.href = "#/c/" + encodeURIComponent(c.name);
    if (c.status === "unhealthy") row.classList.add("is-unhealthy");
    paintOrb(row.querySelector(".orb"), c.name);
    row.querySelector(".name").textContent = c.name;
    const img = row.querySelector(".image");
    img.textContent = c.image;
    img.title = c.image;
    paintStatus(row.querySelector(".status"), c.status);
    const isUp = c.status !== "stopped";
    const when = relative(isUp ? c.started_at : c.finished_at);
    row.querySelector(".since").textContent = when ? (isUp ? "gestartet " : "gestoppt ") + when : "";
    row.querySelector(".project").textContent = c.project;
    list.append(row);
  }

  const count = (st) => containers.filter((c) => c.status === st).length;
  $("n-running").textContent = count("running");
  $("n-unhealthy").textContent = count("unhealthy");
  $("n-stopped").textContent = count("stopped");
  $("n-total").textContent = containers.length;
}

async function loadList() {
  try {
    renderList(await api("/api/containers"));
    showError("");
    $("updated").textContent = "Aktualisiert " + new Date().toLocaleTimeString("de-DE");
  } catch (err) {
    showError("Container konnten nicht geladen werden: " + err.message);
  }
}

// ---------- Detailansicht ----------

function renderDetail(d) {
  paintOrb($("d-orb"), d.name);
  $("d-name").textContent = d.name;
  $("d-image").textContent = d.image;
  $("d-image").title = d.image;
  paintStatus($("d-status"), d.status);
  document.title = d.name + " · Docker Frutiges Management";

  // Buttons passend zum Zustand
  const running = d.status !== "stopped";
  const show = { start: !running, stop: running, restart: running, update: d.can_update };
  for (const btn of $("d-actions").querySelectorAll("button")) {
    btn.hidden = !show[btn.dataset.action];
    btn.disabled = busy || d.protected;
  }
  const note = $("d-note");
  if (d.protected) {
    note.textContent = "Das ist die Verwaltungs-App selbst. Stoppen und Aktualisieren bitte per Terminal, sonst sperrst du dich aus.";
  } else if (!d.can_update && d.update_reason) {
    note.textContent = "Aktualisieren nicht möglich: " + d.update_reason;
  } else {
    note.textContent = "";
  }
  note.hidden = !note.textContent;

  const h = d.health || {};
  const general = [
    ["Status", (STATUS[d.status] || STATUS.stopped).label + (d.status === "stopped" && d.exit_code != null ? ` (Exit-Code ${d.exit_code})` : "")],
    ["Gestartet", dateTime(d.started_at)],
    ["Erstellt", dateTime(d.created)],
    ["Neustart-Regel", d.restart_policy],
    ["Neustarts", d.restart_count],
    ["Container-ID", d.id],
    ["Image-ID", d.image_id],
  ];
  if (h.status) {
    general.push(["Healthcheck", h.status + (h.failing_streak ? ` (${h.failing_streak}× fehlgeschlagen)` : "")]);
    if (h.status !== "healthy" && h.last_output) general.push(["Letzte Prüfung", h.last_output]);
  }
  fillList($("d-general"), general);

  fillList($("d-net"), [
    ...d.networks.map((n) => ["Netzwerk " + n.name, n.ip || "–"]),
    ...d.ports.map((p) => ["Port " + p.container, p.host ? "→ " + p.host : "nur intern"]),
  ]);
  fillList($("d-mounts"), d.mounts.map((m) => [
    m.destination,
    `${m.type === "volume" ? "Volume" : "Ordner"}: ${m.source}${m.rw ? "" : " (nur lesen)"}`,
  ]));
  fillList($("d-compose"), d.compose.project ? [
    ["Projekt", d.compose.project],
    ["Dienst", d.compose.service],
    ["Ordner", d.compose.working_dir],
  ] : []);
}

async function loadDetail(name, withLogs = false) {
  try {
    renderDetail(await api("/api/containers/" + encodeURIComponent(name)));
    showError("");
  } catch (err) {
    showError(err.message);
  }
  if (withLogs) loadLogs(name);
}

async function loadLogs(name) {
  const pre = $("d-logs");
  pre.textContent = "Lade Logs …";
  try {
    const { logs } = await api("/api/containers/" + encodeURIComponent(name) + "/logs?tail=200");
    pre.textContent = logs || "(keine Ausgabe)";
    pre.scrollTop = pre.scrollHeight;
  } catch (err) {
    pre.textContent = "Logs konnten nicht geladen werden: " + err.message;
  }
}

const CONFIRM = {
  start: () => null,
  stop: (n) => `„${n}“ stoppen?\nDie Dienste darin sind dann nicht mehr erreichbar.`,
  restart: (n) => `„${n}“ neu starten?\nKurze Unterbrechung.`,
  update: (n) => `„${n}“ aktualisieren?\n\nDas neue Image wird geladen und der Container neu erstellt. Daten in Volumes und Ordnern bleiben erhalten. Das kann einige Minuten dauern.`,
};
const DONE = { start: "gestartet", stop: "gestoppt", restart: "neu gestartet" };

async function runAction(what) {
  const name = current;
  if (!name || busy) return;
  let question = CONFIRM[what](name);
  if (question && CRITICAL.test(name)) {
    question += "\n\nAchtung: Über diesen Container läuft evtl. dein Zugriff (VPN/Proxy) oder das DNS im Heimnetz.";
  }
  if (question && !window.confirm(question)) return;

  busy = true;
  const btn = $("d-actions").querySelector(`[data-action="${what}"]`);
  const label = btn.lastChild.textContent;
  btn.lastChild.textContent = what === "update" ? "Aktualisiere …" : "Bitte warten …";
  for (const b of $("d-actions").querySelectorAll("button")) b.disabled = true;

  try {
    const res = await api(`/api/containers/${encodeURIComponent(name)}/${what}`, { method: "POST" });
    if (what === "update") {
      toast(res.result === "updated" ? `„${name}“ wurde aktualisiert.` : `„${name}“ ist bereits aktuell.`);
      if (res.name && res.name !== name) location.hash = "#/c/" + encodeURIComponent(res.name);
    } else {
      toast(`„${name}“ wurde ${DONE[what]}.`);
    }
  } catch (err) {
    toast("Fehlgeschlagen: " + err.message);
    if (err.output) $("d-logs").textContent = "Ausgabe von docker compose:\n\n" + err.output;
  } finally {
    btn.lastChild.textContent = label;
    busy = false;
    await loadDetail(current, false);
  }
}

// ---------- Navigation (#/ = Übersicht, #/c/<name> = Details) ----------

function route() {
  const m = location.hash.match(/^#\/c\/(.+)$/);
  if (m) {
    current = decodeURIComponent(m[1]);
    $("view-list").hidden = true;
    $("view-detail").hidden = false;
    $("d-name").textContent = current;
    window.scrollTo(0, 0);
    loadDetail(current, true);
  } else {
    current = null;
    document.title = "Docker Frutiges Management";
    $("view-detail").hidden = true;
    $("view-list").hidden = false;
    loadList();
  }
}

function refresh() {
  if (document.hidden || busy) return;
  if (current) loadDetail(current, false);
  else loadList();
}

// ---------- Design-Auswahl ----------

const THEMES = ["aero", "skeuo", "metro", "glass"];
const themeSelect = $("theme");
themeSelect.value = document.documentElement.dataset.theme || "aero";
themeSelect.addEventListener("change", () => {
  const t = THEMES.includes(themeSelect.value) ? themeSelect.value : "aero";
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem("dfm-theme", t); } catch (e) { /* z. B. privater Modus */ }
});

// ---------- Start ----------

$("refresh").addEventListener("click", () => { if (current) loadDetail(current, true); else loadList(); });
$("logout").addEventListener("click", async () => {
  try { await api("/api/logout", { method: "POST" }); } catch (e) { /* egal */ }
  location.replace("/login");
});
$("d-logs-refresh").addEventListener("click", () => current && loadLogs(current));
for (const btn of $("d-actions").querySelectorAll("button")) {
  btn.addEventListener("click", () => runAction(btn.dataset.action));
}
window.addEventListener("hashchange", route);
document.addEventListener("visibilitychange", refresh);
setInterval(refresh, REFRESH_MS);
route();
