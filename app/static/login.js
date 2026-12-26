// Docker Frutiges Management – Anmeldung
"use strict";

const form = document.getElementById("login-form");
const errorBox = document.getElementById("login-error");
const button = document.getElementById("login-btn");

function showError(msg) {
  errorBox.textContent = msg;
  errorBox.hidden = false;
}

// Hinweis anzeigen, falls der Login in der .env noch nicht eingerichtet ist.
fetch("/api/login-status", { cache: "no-store" })
  .then((r) => r.json())
  .then((s) => {
    if (s.logged_in) location.replace("/");
    else if (!s.configured) showError("Login ist noch nicht eingerichtet: DFM_USERNAME und DFM_PASSWORD_HASH in der .env setzen.");
  })
  .catch(() => {});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  errorBox.hidden = true;
  const username = form.username.value.trim();
  const password = form.password.value;
  if (!username || !password) {
    showError("Bitte Benutzername und Passwort eingeben.");
    return;
  }
  button.disabled = true;
  button.textContent = "Anmelden …";
  try {
    const res = await fetch("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    if (res.ok) {
      location.replace("/");
      return;
    }
    const body = await res.json().catch(() => ({}));
    showError(body.detail || `Anmeldung fehlgeschlagen (${res.status}).`);
    form.password.value = "";
    form.password.focus();
  } catch (err) {
    showError("Server nicht erreichbar.");
  } finally {
    button.disabled = false;
    button.textContent = "Anmelden";
  }
});
