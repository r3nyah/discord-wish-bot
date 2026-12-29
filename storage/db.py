from __future__ import annotations

import asyncio
import copy
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from config import (
    CONFIG_FILE,
    DATA_DIR,
    DEFAULT_CONFIG,
    SCRAPED_STATS_FILE,
    WIB,
    WISHES_FILE,
)

_lock = asyncio.Lock()


def ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def now_wib() -> datetime:
    return datetime.now(WIB)


def now_wib_iso() -> str:
    return now_wib().isoformat(timespec="seconds")


def _atomic_write_json(path: Path, data: Any) -> None:
    ensure_data_dir()
    fd, tmp_path = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return copy.deepcopy(default)
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return copy.deepcopy(default)


# ---------------------------------------------------------------------------
# Config storage
# ---------------------------------------------------------------------------

def load_config() -> dict[str, Any]:
    stored = _read_json(CONFIG_FILE, {})
    merged = copy.deepcopy(DEFAULT_CONFIG)
    if isinstance(stored, dict):
        merged.update(stored)
    if not isinstance(merged.get("admin_user_ids"), list):
        merged["admin_user_ids"] = []
    if not isinstance(merged.get("scrape_channel_ids"), list):
        merged["scrape_channel_ids"] = []
    return merged


async def update_config(**updates: Any) -> dict[str, Any]:
    async with _lock:
        cfg = load_config()
        cfg.update(updates)
        _atomic_write_json(CONFIG_FILE, cfg)
        return cfg


async def add_admin_user(user_id: int) -> dict[str, Any]:
    async with _lock:
        cfg = load_config()
        ids: list[int] = list(cfg.get("admin_user_ids", []))
        if user_id not in ids:
            ids.append(user_id)
        cfg["admin_user_ids"] = ids
        _atomic_write_json(CONFIG_FILE, cfg)
        return cfg


# ---------------------------------------------------------------------------
# Wishes storage
# ---------------------------------------------------------------------------

def load_wishes() -> list[dict[str, Any]]:
    data = _read_json(WISHES_FILE, [])
    return data if isinstance(data, list) else []


def _next_wish_id(wishes: list[dict[str, Any]]) -> str:
    max_num = 0
    for w in wishes:
        wid = str(w.get("id", ""))
        if wid.startswith("wish_"):
            try:
                max_num = max(max_num, int(wid.split("_", 1)[1]))
            except ValueError:
                continue
    return f"wish_{max_num + 1:04d}"


async def create_wish(sender_id: int, receiver_id: int, message: str) -> dict[str, Any]:
    async with _lock:
        wishes = load_wishes()
        wish = {
            "id": _next_wish_id(wishes),
            "sender_id": str(sender_id),
            "receiver_id": str(receiver_id),
            "message": message,
            "status": "pending",
            "submitted_at": now_wib_iso(),
            "reviewed_by": None,
            "reviewed_at": None,
            "sent_at": None,
            "fail_reason": None,
        }
        wishes.append(wish)
        _atomic_write_json(WISHES_FILE, wishes)
        return wish


async def get_wish(wish_id: str) -> dict[str, Any] | None:
    for w in load_wishes():
        if w.get("id") == wish_id:
            return w
    return None


async def update_wish_status(
    wish_id: str,
    status: str,
    *,
    reviewed_by: int | None = None,
    sent_at: str | None = None,
    fail_reason: str | None = None,
) -> dict[str, Any] | None:
    async with _lock:
        wishes = load_wishes()
        target: dict[str, Any] | None = None
        for w in wishes:
            if w.get("id") == wish_id:
                w["status"] = status
                if reviewed_by is not None:
                    w["reviewed_by"] = str(reviewed_by)
                    w["reviewed_at"] = now_wib_iso()
                if sent_at is not None:
                    w["sent_at"] = sent_at
                if fail_reason is not None:
                    w["fail_reason"] = fail_reason
                target = copy.deepcopy(w)
                break
        if target is not None:
            _atomic_write_json(WISHES_FILE, wishes)
        return target


def get_wishes_by_sender(sender_id: int) -> list[dict[str, Any]]:
    sid = str(sender_id)
    return [w for w in load_wishes() if w.get("sender_id") == sid]


def get_approved_wishes() -> list[dict[str, Any]]:
    return [w for w in load_wishes() if w.get("status") == "approved"]


def count_wishes_by_status() -> dict[str, int]:
    counts: dict[str, int] = {
        "pending": 0,
        "approved": 0,
        "rejected": 0,
        "sent": 0,
        "failed": 0,
    }
    for w in load_wishes():
        status = str(w.get("status", "pending"))
        counts[status] = counts.get(status, 0) + 1
    return counts


# ---------------------------------------------------------------------------
# Scraped stats storage
# ---------------------------------------------------------------------------

def load_scraped_stats() -> dict[str, Any]:
    return _read_json(SCRAPED_STATS_FILE, {})


async def save_scraped_stats(stats: dict[str, Any]) -> None:
    async with _lock:
        _atomic_write_json(SCRAPED_STATS_FILE, stats)
