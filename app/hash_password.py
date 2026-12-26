"""Erzeugt den Passwort-Hash für die .env.

Aufruf auf dem Server (im Ordner der App):
    docker compose run --rm --no-deps app python hash_password.py

Die ausgegebene Zeile in die .env eintragen (DFM_PASSWORD_HASH=...).
"""

import getpass
import sys

from auth import hash_password


def main() -> int:
    pw1 = getpass.getpass("Neues Passwort: ")
    if len(pw1) < 10:
        print("Bitte mindestens 10 Zeichen verwenden.")
        return 1
    pw2 = getpass.getpass("Passwort wiederholen: ")
    if pw1 != pw2:
        print("Die Passwörter stimmen nicht überein.")
        return 1
    print()
    print("In die .env eintragen:")
    print(f"DFM_PASSWORD_HASH={hash_password(pw1)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
