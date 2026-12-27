"""Settings and the three keys. Keys live in server/.env, which git ignores."""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parents[1]
KEYS = ("A11Y_READER_TOKEN", "A11Y_WRITER_TOKEN", "A11Y_OWNER_TOKEN")


def read_env_file(path: Path) -> dict[str, str]:
    values = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip("\"'")
    return values


@dataclass
class Config:
    reader: str
    writer: str
    owner: str
    data_file: Path
    host: str = "127.0.0.1"
    port: int = 8000

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"


def load_config(env_file: Path | None = None) -> Config:
    env_file = env_file or Path(os.getenv("A11Y_ENV_FILE", SERVER_DIR / ".env"))
    stored = read_env_file(env_file)
    for key, value in stored.items():
        if key.startswith("A11Y_"):
            os.environ.setdefault(key, value)
    missing = [k for k in KEYS if not os.getenv(k)]
    if missing:
        with env_file.open("a", encoding="utf-8") as f:
            for key in missing:
                value = secrets.token_urlsafe(24)
                os.environ[key] = value
                f.write(f"\n{key}={value}")
            f.write("\n")
        try:
            env_file.chmod(0o600)
        except OSError:
            pass
    tokens = [os.environ[k] for k in KEYS]
    if len(set(tokens)) != 3 or any(len(t) < 16 or not t.isascii() for t in tokens):
        raise SystemExit("The three A11Y_*_TOKEN keys must be different, ASCII and at least 16 characters. Delete server/.env to make new ones.")
    try:
        port = int(os.getenv("A11Y_PORT", "8000"))
        assert 0 < port < 65536
    except (ValueError, AssertionError):
        raise SystemExit("A11Y_PORT must be a number between 1 and 65535.") from None
    return Config(*tokens, data_file=Path(os.getenv("A11Y_DATA_FILE", SERVER_DIR / "data" / "reports.json")), port=port)
