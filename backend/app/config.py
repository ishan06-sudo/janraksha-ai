import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from typing import Self

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]


def local_session_secret(database: Path) -> str:
    path = database.with_suffix(".session-secret")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="ascii") as handle:
            handle.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    return path.read_text(encoding="ascii").strip()


@dataclass(frozen=True)
class Settings:
    production: bool = False
    store: str = "sqlite"
    local_db: Path = ROOT / ".data" / "janraksha.db"
    static: Path = ROOT / "frontend" / "dist"
    project: str = ""
    database: str = "(default)"
    session_secret: str = field(default="", repr=False)
    gemini_key: str = field(default="", repr=False)
    model: str = "gemini-3.5-flash-lite"
    daily_limit: int = 100
    session_limit: int = 6
    concurrency: int = 4
    live_alerts: bool = True

    @classmethod
    def from_env(cls) -> Self:
        load_dotenv(ROOT / ".env")
        production = bool(os.getenv("K_SERVICE")) or os.getenv("APP_ENV") == "production"
        local_db = Path(os.getenv("LOCAL_DB", ROOT / ".data" / "janraksha.db"))
        session_secret = os.getenv("SESSION_SECRET", "")
        if not production and not session_secret:
            session_secret = local_session_secret(local_db)
        cfg = cls(
            production=production, store=os.getenv("STORE", "sqlite"),
            local_db=local_db,
            project=os.getenv("GOOGLE_CLOUD_PROJECT", ""), database=os.getenv("FIRESTORE_DATABASE", "(default)"),
            session_secret=session_secret, gemini_key=os.getenv("GEMINI_API_KEY", ""),
            model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            daily_limit=int(os.getenv("AI_DAILY_LIMIT", "100")),
            session_limit=int(os.getenv("AI_HOURLY_SESSION_LIMIT", "6")),
            concurrency=int(os.getenv("AI_CONCURRENCY_LIMIT", "4")),
            live_alerts=os.getenv("OFFICIAL_ALERTS", "1") == "1",
        )
        if cfg.store not in ("sqlite", "firestore") or not 1 <= cfg.concurrency <= 20:
            raise ValueError("Invalid storage or concurrency configuration.")
        if min(cfg.daily_limit, cfg.session_limit) < 1 or cfg.daily_limit > 1000:
            raise ValueError("Invalid AI request limits.")
        if production and (cfg.store != "firestore" or not cfg.project or len(cfg.session_secret) < 32):
            raise ValueError("Production requires Firestore, a project ID and an independent session secret.")
        return cfg
