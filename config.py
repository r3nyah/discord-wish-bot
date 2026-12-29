from __future__ import annotations

import os
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
WISHES_FILE = DATA_DIR / "wishes.json"
CONFIG_FILE = DATA_DIR / "config.json"
SCRAPED_STATS_FILE = DATA_DIR / "scraped_stats.json"
WRAPPED_GIF_FILE = DATA_DIR / "server_wrapped.gif"

WIB = ZoneInfo("Asia/Jakarta")

MAX_WISH_LENGTH = 300
DM_SEND_DELAY_SECONDS = 1.5
SCHEDULER_INTERVAL_SECONDS = 30


def _parse_int_env(name: str) -> int | None:
    raw = os.getenv(name, "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def _parse_int_list_env(name: str) -> list[int]:
    raw = os.getenv(name, "").strip()
    if not raw:
        return []
    result: list[int] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            result.append(int(part))
        except ValueError:
            continue
    return result


DISCORD_BOT_TOKEN: str = os.getenv("DISCORD_BOT_TOKEN", "").strip()
OWNER_USER_ID: int | None = _parse_int_env("OWNER_USER_ID")
GUILD_ID: int | None = _parse_int_env("GUILD_ID")

DEFAULT_CONFIG: dict = {
    "approval_channel_id": _parse_int_env("APPROVAL_CHANNEL_ID"),
    "report_channel_id": _parse_int_env("REPORT_CHANNEL_ID"),
    "admin_role_id": _parse_int_env("ADMIN_ROLE_ID"),
    "admin_user_ids": _parse_int_list_env("ADMIN_USER_IDS"),
    "event_datetime": os.getenv("EVENT_DATETIME", "2027-01-01 00:00:00").strip() or None,
    "scrape_channel_ids": [],
    "event_sent": False,
    "last_sent_at": None,
}
