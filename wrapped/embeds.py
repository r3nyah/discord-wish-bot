from __future__ import annotations

import re
from typing import Any

import discord

from storage.db import load_scraped_stats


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
            "A look back at our server's year from log analytics.\n"
            "Click **Browse Wrapped** below to explore your own private slideshow "
            "(each member browses independently without affecting others)!"
        ),
        color=discord.Color.gold(),
    )
    cover.add_field(name="Total Log Events", value=f"**{summary.get('total_events', 0):,}**", inline=True)
    cover.add_field(name="Unique Members", value=f"**{summary.get('total_users', 0):,}**", inline=True)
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
            lines.append(f"{medal} <@{u['user_id']}> — **{u['total_messages']:,}** logs\n{bar}")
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
            name="Top Logged Emojis",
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
        embed.set_footer(text=f"Server Wrapped {year} • Page {i} / {total}")

    return pages


class WrappedPaginatorView(discord.ui.View):
    """Per-user ephemeral paginator so every member browses independently."""

    def __init__(self, pages: list[discord.Embed], start_index: int = 0) -> None:
        super().__init__(timeout=300)
        self.pages = pages
        self.index = max(0, min(start_index, len(pages) - 1))
        self._sync_buttons()

    def _sync_buttons(self) -> None:
        self.prev_button.disabled = self.index <= 0
        self.next_button.disabled = self.index >= len(self.pages) - 1
        self.page_indicator.label = f"{self.index + 1} / {len(self.pages)}"

    @discord.ui.button(label="Prev", emoji="◀️", style=discord.ButtonStyle.secondary)
    async def prev_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.index = max(0, self.index - 1)
        self._sync_buttons()
        await interaction.response.edit_message(embed=self.pages[self.index], view=self)

    @discord.ui.button(label="1 / 1", style=discord.ButtonStyle.secondary, disabled=True)
    async def page_indicator(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        pass

    @discord.ui.button(label="Next", emoji="▶️", style=discord.ButtonStyle.primary)
    async def next_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.index = min(len(self.pages) - 1, self.index + 1)
        self._sync_buttons()
        await interaction.response.edit_message(embed=self.pages[self.index], view=self)


def build_wrapped_launcher_view(year: str) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(
        discord.ui.Button(
            label="Browse Wrapped",
            emoji="📖",
            style=discord.ButtonStyle.primary,
            custom_id=f"wrapped_open:{year}",
        )
    )
    return view


class WrappedOpenButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"wrapped_open:(?P<year>[A-Za-z0-9_-]+)",
):
    def __init__(self, year: str) -> None:
        super().__init__(
            discord.ui.Button(
                label="Browse Wrapped",
                emoji="📖",
                style=discord.ButtonStyle.primary,
                custom_id=f"wrapped_open:{year}",
            )
        )
        self.year = year

    @classmethod
    async def from_custom_id(
        cls,
        interaction: discord.Interaction,
        item: discord.ui.Button,
        match: re.Match[str],
    ) -> WrappedOpenButton:
        return cls(match.group("year"))

    async def callback(self, interaction: discord.Interaction) -> None:
        stats = load_scraped_stats()
        if not stats or not stats.get("summary"):
            await interaction.response.send_message(
                "No scraped data is available right now.",
                ephemeral=True,
            )
            return

        guild = interaction.guild
        server_name = guild.name if guild else "Our Discord Server"
        pages = build_wrapped_pages(
            stats,
            server_name=server_name,
            year=self.year,
            guild=guild,
        )
        # Start on page 2 (index 1) so clicking "Browse Wrapped" shows content immediately.
        start_idx = 1 if len(pages) > 1 else 0
        view = WrappedPaginatorView(pages, start_index=start_idx)
        await interaction.response.send_message(
            embed=pages[start_idx],
            view=view,
            ephemeral=True,
        )
