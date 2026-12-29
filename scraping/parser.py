from __future__ import annotations

import inspect
import logging
import re
from collections import Counter, defaultdict
from datetime import datetime
from typing import Any, Awaitable, Callable

import discord
from discord.ext import commands

from config import WIB

logger = logging.getLogger(__name__)

USER_MENTION_RE = re.compile(r"<@!?(\d{17,20})>")
CHANNEL_MENTION_RE = re.compile(r"<#(\d{17,20})>")
ID_FIELD_RE = re.compile(r"(?:User\s*ID|Member\s*ID|Author\s*ID|ID)\s*[:=]\s*`?(\d{17,20})`?", re.IGNORECASE)
CHANNEL_NAME_RE = re.compile(r"\bin\s+#([a-zA-Z0-9_-]+)", re.IGNORECASE)
CUSTOM_EMOJI_RE = re.compile(r"<a?:([a-zA-Z0-9_]+):\d+>")
UNICODE_EMOJI_RE = re.compile(
    "[\U0001F300-\U0001F6FF\U0001F900-\U0001F9FF\U0001FA70-\U0001FAFF\u2600-\u26FF\u2700-\u27BF]"
)


def _extract_primary_user_id(embed: discord.Embed) -> str | None:
    desc = embed.description or ""
    footer_text = embed.footer.text if embed.footer else ""
    author_name = embed.author.name if embed.author else ""

    # 1. Explicit ID in footer (very common in Dyno & Carl-bot)
    for text in (footer_text, desc):
        m = ID_FIELD_RE.search(text)
        if m:
            return m.group(1)

    # 2. Check embed fields for user/author ID
    for field in embed.fields:
        if any(k in field.name.lower() for k in ("user", "author", "member", "id")):
            m = USER_MENTION_RE.search(field.value) or ID_FIELD_RE.search(field.value)
            if m:
                return m.group(1)

    # 3. First mention in description
    m = USER_MENTION_RE.search(desc)
    if m:
        return m.group(1)

    # 4. Raw snowflake in author line
    m = re.search(r"(\d{17,20})", author_name)
    if m:
        return m.group(1)

    return None


def _extract_channel_ref(embed: discord.Embed) -> str | None:
    desc = embed.description or ""
    m = CHANNEL_MENTION_RE.search(desc)
    if m:
        return m.group(1)
    for field in embed.fields:
        if "channel" in field.name.lower():
            m = CHANNEL_MENTION_RE.search(field.value)
            if m:
                return m.group(1)
            cleaned = field.value.strip().lstrip("#")
            if cleaned:
                return cleaned
    m = CHANNEL_NAME_RE.search(desc)
    if m:
        return m.group(1)
    return None


def _detect_event_type(embed: discord.Embed) -> str:
    combined = " ".join(
        part for part in [
            embed.title or "",
            embed.author.name if embed.author else "",
            embed.description or "",
        ]
        if part
    ).lower()

    if "message deleted" in combined or "deleted in" in combined:
        return "message_delete"
    if "message edited" in combined or "edited in" in combined or "message updated" in combined:
        return "message_edit"
    if "joined voice" in combined or "joined the voice channel" in combined:
        return "voice_join"
    if "left voice" in combined or "left the voice channel" in combined:
        return "voice_leave"
    if "switched voice" in combined or "moved to" in combined and "voice" in combined:
        return "voice_switch"
    if "joined the server" in combined or "member joined" in combined:
        return "member_join"
    if "left the server" in combined or "member left" in combined:
        return "member_leave"
    return "other"


def _extract_emojis(embed: discord.Embed) -> list[str]:
    texts = [embed.description or ""]
    for field in embed.fields:
        texts.append(field.value or "")
    blob = " ".join(texts)
    found: list[str] = []
    for name in CUSTOM_EMOJI_RE.findall(blob):
        found.append(f":{name}:")
    for ch in UNICODE_EMOJI_RE.findall(blob):
        found.append(ch)
    return found


def parse_log_embed(embed: discord.Embed, created_at: datetime) -> dict[str, Any]:
    event_type = _detect_event_type(embed)
    user_id = _extract_primary_user_id(embed)
    channel_ref = _extract_channel_ref(embed)
    desc = embed.description or ""
    mentions = [m for m in USER_MENTION_RE.findall(desc) if m != user_id]
    emojis = _extract_emojis(embed)

    return {
        "event_type": event_type,
        "user_id": user_id,
        "channel_ref": channel_ref,
        "mentions": mentions,
        "emojis": emojis,
        "timestamp": created_at.astimezone(WIB),
    }


def _aggregate_events(events: list[dict[str, Any]]) -> dict[str, Any]:
    users: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "total_messages": 0,
            "total_voice_minutes": 0.0,
            "deleted_messages_count": 0,
            "edited_messages_count": 0,
            "channels": Counter(),
            "emojis": Counter(),
            "mentioned_by": Counter(),
        }
    )
    server_channels: Counter[str] = Counter()
    server_emojis: Counter[str] = Counter()
    voice_open: dict[str, datetime] = {}

    total_deleted = 0
    total_edited = 0
    total_events = 0
    member_joins = 0
    member_leaves = 0

    for ev in events:
        total_events += 1
        etype = ev["event_type"]
        uid = ev["user_id"]
        ch = ev["channel_ref"]
        ts: datetime = ev["timestamp"]

        if etype == "member_join":
            member_joins += 1
        elif etype == "member_leave":
            member_leaves += 1

        if ch:
            server_channels[ch] += 1

        for em in ev["emojis"]:
            server_emojis[em] += 1

        if not uid:
            continue

        u = users[uid]
        if ch:
            u["channels"][ch] += 1
        for em in ev["emojis"]:
            u["emojis"][em] += 1
        for target_id in ev["mentions"]:
            users[target_id]["mentioned_by"][uid] += 1

        if etype == "message_delete":
            u["deleted_messages_count"] += 1
            u["total_messages"] += 1
            total_deleted += 1
        elif etype == "message_edit":
            u["edited_messages_count"] += 1
            u["total_messages"] += 1
            total_edited += 1
        elif etype == "voice_join":
            voice_open[uid] = ts
        elif etype == "voice_leave":
            start = voice_open.pop(uid, None)
            if start is not None:
                minutes = (ts - start).total_seconds() / 60.0
                if 0 < minutes < 24 * 60:
                    u["total_voice_minutes"] += minutes
        elif etype == "other":
            u["total_messages"] += 1

    user_records: list[dict[str, Any]] = []
    for uid, data in users.items():
        most_active_ch = data["channels"].most_common(1)[0][0] if data["channels"] else None
        most_used_emoji = data["emojis"].most_common(1)[0][0] if data["emojis"] else None
        most_mentioned_by = data["mentioned_by"].most_common(1)[0][0] if data["mentioned_by"] else None
        user_records.append(
            {
                "user_id": uid,
                "total_messages": data["total_messages"],
                "total_voice_minutes": round(data["total_voice_minutes"], 1),
                "most_active_channel": most_active_ch,
                "most_used_emoji": most_used_emoji,
                "most_mentioned_by": most_mentioned_by,
                "deleted_messages_count": data["deleted_messages_count"],
                "edited_messages_count": data["edited_messages_count"],
            }
        )

    user_records.sort(key=lambda x: x["total_messages"], reverse=True)

    return {
        "generated_at": datetime.now(WIB).isoformat(timespec="seconds"),
        "summary": {
            "total_events": total_events,
            "total_users": len(user_records),
            "total_deleted_messages": total_deleted,
            "total_edited_messages": total_edited,
            "total_voice_minutes": round(sum(u["total_voice_minutes"] for u in user_records), 1),
            "member_joins": member_joins,
            "member_leaves": member_leaves,
        },
        "top_channels": [
            {"channel_ref": k, "count": v} for k, v in server_channels.most_common(10)
        ],
        "top_emojis": [
            {"emoji": k, "count": v} for k, v in server_emojis.most_common(10)
        ],
        "users": user_records,
    }


async def scrape_channels(
    bot: commands.Bot,
    channel_ids: list[int],
    limit_per_channel: int | None = None,
    progress_callback: Callable[[str, int, int, int], Awaitable[None] | None] | None = None,
) -> dict[str, Any]:
    """Fetch history from configured Dyno & Carl-bot log channels and aggregate stats."""
    all_events: list[dict[str, Any]] = []
    scanned_channels: list[str] = []
    scanned_messages = 0

    for cid in channel_ids:
        channel = bot.get_channel(int(cid))
        if channel is None:
            try:
                channel = await bot.fetch_channel(int(cid))
            except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
                logger.warning("Cannot access log channel %s: %s", cid, exc)
                continue

        if not isinstance(channel, discord.TextChannel):
            continue

        scanned_channels.append(str(channel.id))
        channel_messages = 0
        logger.info("Started scraping #%s (%s)...", channel.name, channel.id)

        if progress_callback is not None:
            res = progress_callback(f"#{channel.name}", channel_messages, scanned_messages, len(all_events))
            if inspect.isawaitable(res):
                await res

        async for msg in channel.history(limit=limit_per_channel, oldest_first=True):
            scanned_messages += 1
            channel_messages += 1
            if msg.embeds:
                for embed in msg.embeds:
                    all_events.append(parse_log_embed(embed, msg.created_at))

            if channel_messages % 500 == 0:
                logger.info(
                    "Scraping #%s: %d msgs in channel | %d total msgs | %d embed events parsed",
                    channel.name,
                    channel_messages,
                    scanned_messages,
                    len(all_events),
                )
                if progress_callback is not None:
                    res = progress_callback(
                        f"#{channel.name}",
                        channel_messages,
                        scanned_messages,
                        len(all_events),
                    )
                    if inspect.isawaitable(res):
                        await res

        logger.info(
            "Finished scraping #%s: %d msgs | %d total embed events",
            channel.name,
            channel_messages,
            len(all_events),
        )

    stats = _aggregate_events(all_events)
    stats["scanned_channels"] = scanned_channels
    stats["scanned_messages"] = scanned_messages
    return stats
