"""Login für genau einen Benutzer.

- Passwort wird nur als scrypt-Hash in der .env gespeichert (DFM_PASSWORD_HASH).
- Sitzungen liegen im Arbeitsspeicher: nach einem Neustart der App muss man sich neu anmelden.
- Nach zu vielen Fehlversuchen wird die Anmeldung für eine Weile gesperrt.
"""

import hashlib
import hmac
import os
import secrets
import threading
import time

COOKIE_NAME = "dfm_session"
SESSION_SECONDS = int(os.getenv("DFM_SESSION_HOURS", "12")) * 3600
COOKIE_SECURE = os.getenv("DFM_COOKIE_SECURE", "false").lower() in ("1", "true", "yes")

MAX_FAILS = 5          # Fehlversuche ...
FAIL_WINDOW = 300      # ... innerhalb von 5 Minuten
LOCK_SECONDS = 300     # sperren die Anmeldung für 5 Minuten

_sessions: dict[str, float] = {}
_fails: dict[str, list[float]] = {}
_locked_until: dict[str, float] = {}
_lock = threading.Lock()


# ---------- Passwort-Hash ----------

def hash_password(password: str, n: int = 2**15, r: int = 8, p: int = 1) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, maxmem=64 * 1024 * 1024, dklen=32)
    # Bewusst ohne "$"-Zeichen, damit docker compose den Wert in der .env nicht verändert.
    return f"scrypt:{n}:{r}:{p}:{salt.hex()}:{dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt_hex, hash_hex = stored.split(":")
        if algo != "scrypt":
            return False
        dk = hashlib.scrypt(
            password.encode(), salt=bytes.fromhex(salt_hex),
            n=int(n), r=int(r), p=int(p), maxmem=64 * 1024 * 1024, dklen=len(hash_hex) // 2,
        )
        return hmac.compare_digest(dk.hex(), hash_hex)
    except (ValueError, TypeError):
        return False


# ---------- Konfiguration ----------

def username() -> str:
    return os.getenv("DFM_USERNAME", "").strip()


def password_hash() -> str:
    return os.getenv("DFM_PASSWORD_HASH", "").strip()


def is_configured() -> bool:
    return bool(username()) and password_hash().startswith("scrypt:")


# ---------- Sperre bei Fehlversuchen ----------

def locked_seconds(client: str) -> int:
    with _lock:
        until = _locked_until.get(client, 0)
        return max(0, int(until - time.time()))


def register_failure(client: str) -> None:
    now = time.time()
    with _lock:
        attempts = [t for t in _fails.get(client, []) if now - t < FAIL_WINDOW]
        attempts.append(now)
        _fails[client] = attempts
        if len(attempts) >= MAX_FAILS:
            _locked_until[client] = now + LOCK_SECONDS
            _fails[client] = []


def clear_failures(client: str) -> None:
    with _lock:
        _fails.pop(client, None)
        _locked_until.pop(client, None)


def check_credentials(user: str, password: str) -> bool:
    if not is_configured():
        return False
    user_ok = hmac.compare_digest(user.strip().encode(), username().encode())
    pw_ok = verify_password(password, password_hash())
    return user_ok and pw_ok


# ---------- Sitzungen ----------

def create_session() -> str:
    token = secrets.token_urlsafe(32)
    with _lock:
        _sessions[token] = time.time() + SESSION_SECONDS
    return token


def is_valid_session(token: str | None) -> bool:
    if not token:
        return False
    with _lock:
        expires = _sessions.get(token)
        if expires is None:
            return False
        if expires < time.time():
            _sessions.pop(token, None)
            return False
        return True


def end_session(token: str | None) -> None:
    if token:
        with _lock:
            _sessions.pop(token, None)
