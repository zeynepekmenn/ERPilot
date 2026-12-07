"""Interactively create ERPilot login secrets without printing the password."""

from __future__ import annotations

import getpass
import os
import re
import secrets
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.auth import hash_password


USERNAME = "admin@example.com"


def _set_value(content: str, key: str, value: str) -> str:
    line = f"{key}={value}"
    pattern = re.compile(rf"^{re.escape(key)}=.*$", re.MULTILINE)
    if pattern.search(content):
        return pattern.sub(line, content)
    separator = "" if not content or content.endswith("\n") else "\n"
    return f"{content}{separator}{line}\n"


def main() -> None:
    env_path = Path.cwd() / ".env"
    if not env_path.exists():
        raise SystemExit(
            ".env bulunamadı. Komutu proje ana klasöründe çalıştırın."
        )

    password = getpass.getpass("ERPilot giriş parolası (en az 12 karakter): ")
    if len(password) < 12:
        raise SystemExit("Parola en az 12 karakter olmalıdır.")
    confirmation = getpass.getpass("Parolayı tekrar yazın: ")
    if not secrets.compare_digest(password, confirmation):
        raise SystemExit("Parolalar eşleşmedi; hiçbir değişiklik yapılmadı.")

    content = env_path.read_text(encoding="utf-8")
    content = _set_value(content, "ERPILOT_AUTH_USERNAME", USERNAME)
    content = _set_value(
        content,
        "ERPILOT_AUTH_PASSWORD_HASH",
        hash_password(password),
    )
    content = _set_value(
        content,
        "ERPILOT_SESSION_SECRET",
        secrets.token_urlsafe(48),
    )
    content = _set_value(content, "ERPILOT_SESSION_HOURS", "8")
    content = _set_value(content, "ERPILOT_AUTH_COOKIE_SECURE", "false")

    temporary_path = env_path.with_name(".env.tmp")
    temporary_path.write_text(content, encoding="utf-8")
    os.replace(temporary_path, env_path)
    print("Giriş ayarları .env dosyasına güvenle eklendi.")
    print(f"Kullanıcı adı: {USERNAME}")
    print("Parola ekrana veya kaynak koda yazılmadı.")


if __name__ == "__main__":
    main()
