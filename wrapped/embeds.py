from __future__ import annotations

import asyncio
import logging
from typing import Any

import discord

logger = logging.getLogger(__name__)

# Track active auto-rotate background tasks keyed by Discord message ID.
_active_rotators: dict[int, asyncio.Task[None]] = {}


def _progress_bar(value: float, max_value: float, length: int = 8) -> str:
    if max_value <= 0:
        return "░" * length
    filled = max(1, round((value / max_value) * length)) if value > 0 else 0
    return "█" * filled + "░" * (length - filled)


def _format_minutes(minutes: float) -> str:
    total = int(round(minutes))
    hours, mins = divmod(total, 60)
    if hours > 0:
        return f"{hours:,}h {mins}m"
    return f"{mins}m"


def _resolve_emoji(raw: str, guild: discord.Guild | None) -> str:
    """Resolve ':emoji_name:' to a renderable Discord custom emoji tag when available."""
    if guild and raw.startswith(":") and raw.endswith(":") and len(raw) > 2:
        name = raw[1:-1]
        for emoji in guild.emojis:
            if emoji.name == name:
                return str(emoji)
    return raw


def _format_channel(ref: str, guild: discord.Guild | None) -> str:
    if ref.isdigit():
        if guild is not None:
            ch = guild.get_channel(int(ref))
            if ch is not None:
                return ch.mention
        return f"<#{ref}>"
    return ref if ref.startswith("#") else f"#{ref}"


def build_wrapped_pages(
    stats: dict[str, Any],
    *,
    server_name: str,
    year: str,
    guild: discord.Guild | None = None,
) -> list[discord.Embed]:
    summary = stats.get("summary", {})
    users: list[dict[str, Any]] = stats.get("users", [])
    top_channels: list[dict[str, Any]] = stats.get("top_channels", [])
    top_emojis: list[dict[str, Any]] = stats.get("top_emojis", [])

    try:
        next_year = str(int(year) + 1)
    except ValueError:
        next_year = "New Year"

    top_chatters = [
        u for u in sorted(users, key=lambda x: x["total_messages"], reverse=True)[:10]
        if u["total_messages"] > 0
    ]
    top_voice = [
        u for u in sorted(users, key=lambda x: x["total_voice_minutes"], reverse=True)[:10]
        if u["total_voice_minutes"] > 0
    ]

    pages: list[discord.Embed] = []

    # Page 1: Cover
    cover = discord.Embed(
        title=f"🎉 Server Wrapped {year} — {server_name}",
        description=(
            "A look back at our server's year together! ✨\n"
            "Pages switch automatically every **30 seconds**, or use **Prev / Next** below."
        ),
        color=discord.Color.gold(),
    )
    cover.add_field(name="Total Activities", value=f"**{summary.get('total_events', 0):,}**", inline=True)
    cover.add_field(name="Active Members", value=f"**{summary.get('total_users', 0):,}**", inline=True)
    cover.add_field(name="Deleted Messages", value=f"**{summary.get('total_deleted_messages', 0):,}**", inline=True)
    if guild and guild.icon:
        cover.set_thumbnail(url=guild.icon.url)
    pages.append(cover)

    # Page 2: Top Active Members
    if top_chatters:
        max_msg = float(top_chatters[0]["total_messages"])
        lines = []
        for idx, u in enumerate(top_chatters, start=1):
            bar = _progress_bar(float(u["total_messages"]), max_msg)
            medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(idx, f"`#{idx}`")
            lines.append(f"{medal} <@{u['user_id']}> — **{u['total_messages']:,}** activities\n{bar}")
        chat_desc = "\n".join(lines)
    else:
        chat_desc = "No activity data recorded."
    pages.append(
        discord.Embed(
            title=f"🏆 Top Active Members ({year})",
            description=chat_desc,
            color=discord.Color.blue(),
        )
    )

    # Page 3 (optional): Voice King & Queen
    if top_voice:
        max_v = float(top_voice[0]["total_voice_minutes"])
        lines = []
        for idx, u in enumerate(top_voice, start=1):
            bar = _progress_bar(float(u["total_voice_minutes"]), max_v)
            medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(idx, f"`#{idx}`")
            lines.append(f"{medal} <@{u['user_id']}> — **{_format_minutes(u['total_voice_minutes'])}**\n{bar}")
        pages.append(
            discord.Embed(
                title=f"🎙️ Voice King & Queen ({year})",
                description="\n".join(lines),
                color=discord.Color.teal(),
            )
        )

    # Page 4: Most Active Channels
    if top_channels:
        max_ch = float(top_channels[0]["count"])
        lines = []
        for idx, c in enumerate(top_channels[:10], start=1):
            bar = _progress_bar(float(c["count"]), max_ch)
            ch_label = _format_channel(str(c["channel_ref"]), guild)
            lines.append(f"`#{idx}` {ch_label} — **{c['count']:,}** events\n{bar}")
        ch_desc = "\n".join(lines)
    else:
        ch_desc = "No channel data recorded."
    pages.append(
        discord.Embed(
            title=f"🔥 Most Active Channels ({year})",
            description=ch_desc,
            color=discord.Color.orange(),
        )
    )

    # Page 5: Year in Numbers & Top Emojis (natively rendered by Discord!)
    snapshot = discord.Embed(
        title=f"📊 Year in Numbers ({year})",
        color=discord.Color.magenta(),
    )
    snapshot.add_field(
        name="Deleted Messages",
        value=f"**{summary.get('total_deleted_messages', 0):,}**",
        inline=True,
    )
    snapshot.add_field(
        name="Edited Messages",
        value=f"**{summary.get('total_edited_messages', 0):,}**",
        inline=True,
    )
    snapshot.add_field(
        name="Total Voice Time",
        value=f"**{_format_minutes(summary.get('total_voice_minutes', 0))}**",
        inline=True,
    )
    snapshot.add_field(
        name="Members Joined",
        value=f"**{summary.get('member_joins', 0):,}**",
        inline=True,
    )
    snapshot.add_field(
        name="Members Left",
        value=f"**{summary.get('member_leaves', 0):,}**",
        inline=True,
    )
    if top_emojis:
        emoji_lines = [
            f"`#{idx}` {_resolve_emoji(e['emoji'], guild)} — **{e['count']:,}**"
            for idx, e in enumerate(top_emojis[:10], start=1)
        ]
        snapshot.add_field(
            name="Top Emojis",
            value="\n".join(emoji_lines),
            inline=False,
        )
    pages.append(snapshot)

    # Page 6: Outro
    outro = discord.Embed(
        title=f"🎆 Happy New Year {next_year}!",
        description=(
            f"Thank you for being part of **{server_name}**.\n"
            "Wishing everyone more great stories and unforgettable moments ahead! ✨"
        ),
        color=discord.Color.gold(),
    )
    pages.append(outro)

    total = len(pages)
    for i, embed in enumerate(pages, start=1):
        embed.set_footer(text=f"Server Wrapped {year} • Page {i} / {total} • Auto-slides every 30s")

    return pages


class WrappedGlobalView(discord.ui.View):
    """Shared public paginator: one click updates the embed for everyone and resets the 30s timer."""

    def __init__(self, pages: list[discord.Embed], interval_seconds: float = 30.0) -> None:
        super().__init__(timeout=None)
        self.pages = pages
        self.index = 0
        self.interval_seconds = interval_seconds
        self._reset_event = asyncio.Event()
        self.message: discord.Message | None = None
        self._sync_buttons()

    def _sync_buttons(self) -> None:
        self.page_indicator.label = f"{self.index + 1} / {len(self.pages)}"

    def start_auto_rotate(self, message: discord.Message) -> None:
        self.message = message
        existing = _active_rotators.pop(message.id, None)
        if existing is not None:
            existing.cancel()

        async def _loop() -> None:
            try:
                while True:
                    self._reset_event.clear()
                    try:
                        await asyncio.wait_for(self._reset_event.wait(), timeout=self.interval_seconds)
                        # Timer was reset by a manual button click; restart countdown.
                        continue
                    except asyncio.TimeoutError:
                        pass

                    self.index = (self.index + 1) % len(self.pages)
                    self._sync_buttons()
                    try:
                        await message.edit(embed=self.pages[self.index], view=self)
                    except discord.NotFound:
                        # Message was deleted; stop rotating.
                        break
                    except discord.HTTPException as exc:
                        logger.warning("Failed to auto-rotate Wrapped embed %s: %s", message.id, exc)
            except asyncio.CancelledError:
                pass
            finally:
                _active_rotators.pop(message.id, None)

        _active_rotators[message.id] = asyncio.create_task(_loop())

    @discord.ui.button(label="Prev", emoji="◀️", style=discord.ButtonStyle.secondary)
    async def prev_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.index = (self.index - 1) % len(self.pages)
        self._sync_buttons()
        self._reset_event.set()
        await interaction.response.edit_message(embed=self.pages[self.index], view=self)

    @discord.ui.button(label="1 / 1", style=discord.ButtonStyle.secondary, disabled=True)
    async def page_indicator(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        pass

    @discord.ui.button(label="Next", emoji="▶️", style=discord.ButtonStyle.primary)
    async def next_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.index = (self.index + 1) % len(self.pages)
        self._sync_buttons()
        self._reset_event.set()
        await interaction.response.edit_message(embed=self.pages[self.index], view=self)
