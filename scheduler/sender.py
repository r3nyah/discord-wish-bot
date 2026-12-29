from __future__ import annotations

import asyncio
import logging
import random
from datetime import datetime

import discord
from discord.ext import commands, tasks

from config import DM_SEND_DELAY_SECONDS, SCHEDULER_INTERVAL_SECONDS, WIB
from storage.db import (
    get_approved_wishes,
    load_config,
    now_wib,
    now_wib_iso,
    update_config,
    update_wish_status,
)

logger = logging.getLogger(__name__)
_send_lock = asyncio.Lock()


def parse_event_datetime(raw: str | None) -> datetime | None:
    if not raw:
        return None
    text = raw.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            dt = datetime.strptime(text, fmt)
            return dt.replace(tzinfo=WIB)
        except ValueError:
            continue
    try:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=WIB)
        return dt.astimezone(WIB)
    except ValueError:
        return None


def _build_dm_embed(message: str) -> discord.Embed:
    embed = discord.Embed(
        title="🎆 Happy New Year! You Received an Anonymous Wish ✨",
        description=f">>> {message}",
        color=discord.Color.gold(),
    )
    embed.set_footer(text="Sent anonymously via New Year Wish Bot")
    return embed


async def _fetch_text_channel(bot: commands.Bot, channel_id: int | None) -> discord.abc.Messageable | None:
    if not channel_id:
        return None
    channel = bot.get_channel(int(channel_id))
    if channel is None:
        try:
            channel = await bot.fetch_channel(int(channel_id))
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            return None
    return channel if isinstance(channel, discord.abc.Messageable) else None


async def dispatch_approved_wishes(bot: commands.Bot, *, force: bool = False) -> dict[str, int]:
    """Shuffle and send all approved wishes via DM, then post recap to report channel."""
    if _send_lock.locked():
        return {"sent": 0, "failed": 0, "total": 0, "skipped_busy": 1}

    async with _send_lock:
        wishes = get_approved_wishes()
        if not wishes:
            if not force:
                await update_config(event_sent=True, last_sent_at=now_wib_iso())
            return {"sent": 0, "failed": 0, "total": 0}

        random.shuffle(wishes)

        sent_count = 0
        failed_count = 0

        for idx, wish in enumerate(wishes):
            receiver_id = int(wish["receiver_id"])
            embed = _build_dm_embed(wish["message"])
            try:
                user = bot.get_user(receiver_id) or await bot.fetch_user(receiver_id)
                await user.send(embed=embed)
                await update_wish_status(
                    wish["id"],
                    "sent",
                    sent_at=now_wib_iso(),
                )
                sent_count += 1
            except discord.Forbidden:
                await update_wish_status(
                    wish["id"],
                    "failed",
                    fail_reason="DMs closed / bot blocked",
                )
                failed_count += 1
            except discord.HTTPException as exc:
                await update_wish_status(
                    wish["id"],
                    "failed",
                    fail_reason=f"HTTP error: {exc.status}",
                )
                failed_count += 1

            # Respect Discord rate limits between DMs
            if idx < len(wishes) - 1:
                await asyncio.sleep(DM_SEND_DELAY_SECONDS)

        await update_config(event_sent=True, last_sent_at=now_wib_iso())

        cfg = load_config()
        report_channel = await _fetch_text_channel(bot, cfg.get("report_channel_id"))
        if report_channel is not None:
            recap = (
                f"✅ The New Year Wishes event is complete! "
                f"**{sent_count}** wishes were delivered successfully, "
                f"**{failed_count}** failed to deliver (DMs closed). "
                f"Thank you for participating! 🎆"
            )
            try:
                await report_channel.send(recap)
            except (discord.Forbidden, discord.HTTPException) as exc:
                logger.warning("Failed to post recap to report channel: %s", exc)

        return {"sent": sent_count, "failed": failed_count, "total": len(wishes)}


class WishSchedulerCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.check_schedule.start()

    def cog_unload(self) -> None:
        self.check_schedule.cancel()

    @tasks.loop(seconds=SCHEDULER_INTERVAL_SECONDS)
    async def check_schedule(self) -> None:
        cfg = load_config()
        if cfg.get("event_sent"):
            return

        target_dt = parse_event_datetime(cfg.get("event_datetime"))
        if target_dt is None:
            return

        if now_wib() >= target_dt:
            logger.info("Event time reached (%s WIB). Starting wish delivery...", target_dt.isoformat())
            result = await dispatch_approved_wishes(self.bot, force=False)
            logger.info("Wish delivery completed: %s", result)

    @check_schedule.before_loop
    async def before_check_schedule(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(WishSchedulerCog(bot))
