// Docker Frutiges Management – Frontend v0.1.1 (nur lesen)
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
const rtf = new Intl.RelativeTimeFormat("de", { numeric: "auto" });

const $ = (id) => document.getElementById(id);

// "vor 6 Tagen" usw.; Docker liefert für nie gestartete Container das Jahr 0001.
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

function orbFor(name) {
  let h = 0;
  for (const ch of name) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return ORBS[h % ORBS.length];
}

function render(containers) {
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
    const s = STATUS[c.status] || STATUS.stopped;
    const row = tpl.content.firstElementChild.cloneNode(true);
    if (c.status === "unhealthy") row.classList.add("is-unhealthy");

    const orb = row.querySelector(".orb");
    orb.classList.add(orbFor(c.name));
    orb.textContent = c.name.charAt(0).toUpperCase();

    row.querySelector(".name").textContent = c.name;
    const img = row.querySelector(".image");
    img.textContent = c.image;
    img.title = c.image;

    const status = row.querySelector(".status");
    status.classList.add(s.cls);
    row.querySelector(".slabel").textContent = s.label;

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

async function load() {
  try {
    const res = await fetch("/api/containers", { cache: "no-store" });
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw new Error(body.detail || `Fehler ${res.status}`);
    }
    render(await res.json());
    $("error").hidden = true;
    $("updated").textContent = "Aktualisiert " + new Date().toLocaleTimeString("de-DE");
  } catch (err) {
    $("error").textContent = "Container konnten nicht geladen werden: " + err.message;
    $("error").hidden = false;
  }
}

// Design-Auswahl: im Browser gespeichert (localStorage), Standard ist Frutiger Aero.
const THEMES = ["aero", "skeuo", "metro", "glass"];
const themeSelect = $("theme");
themeSelect.value = document.documentElement.dataset.theme || "aero";
themeSelect.addEventListener("change", () => {
  const t = THEMES.includes(themeSelect.value) ? themeSelect.value : "aero";
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem("dfm-theme", t); } catch (e) { /* z. B. privater Modus */ }
});

$("refresh").addEventListener("click", load);
// Nur aktualisieren, wenn der Tab sichtbar ist.
setInterval(() => { if (!document.hidden) load(); }, REFRESH_MS);
document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });
load();
