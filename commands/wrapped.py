from __future__ import annotations

import asyncio
import time

import discord
from discord import app_commands
from discord.ext import commands

from approval.handler import is_owner
from scraping.parser import scrape_channels
from storage.db import load_config, load_scraped_stats, save_scraped_stats
from wrapped.embeds import WrappedGlobalView, build_wrapped_pages
from wrapped.generator import generate_wrapped_gif

NO_ACCESS_MSG = "You do not have permission to use this command."


class WrappedCog(commands.Cog):
    scrape_group = app_commands.Group(
        name="scrape",
        description="Scrape Dyno & Carl-bot logs (Owner only).",
        default_permissions=discord.Permissions(administrator=True),
    )
    wrapped_group = app_commands.Group(
        name="wrapped",
        description="Generate Server Wrapped GIF (Owner only).",
        default_permissions=discord.Permissions(administrator=True),
    )

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def _require_owner(self, interaction: discord.Interaction) -> bool:
        if not is_owner(interaction.user.id):
            await interaction.response.send_message(NO_ACCESS_MSG, ephemeral=True)
            return False
        return True

    @scrape_group.command(name="run", description="Run log scraping on the configured log channels.")
    @app_commands.describe(limit="Max messages per channel (leave empty to scan full history)")
    async def scrape_run(
        self,
        interaction: discord.Interaction,
        limit: int | None = None,
    ) -> None:
        if not await self._require_owner(interaction):
            return

        cfg = load_config()
        channel_ids: list[int] = cfg.get("scrape_channel_ids", [])
        if not channel_ids:
            await interaction.response.send_message(
                "No log channels configured yet. Run `/config set_scrape_channels` first.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        await interaction.edit_original_response(
            content=f"⏳ Starting scrape across `{len(channel_ids)}` channel(s)..."
        )

        last_update = [0.0]

        async def on_progress(channel_name: str, ch_msgs: int, total_msgs: int, events: int) -> None:
            now = time.monotonic()
            # Avoid hitting Discord edit rate limits
            if ch_msgs > 0 and now - last_update[0] < 5.0:
                return
            last_update[0] = now
            try:
                await interaction.edit_original_response(
                    content=(
                        f"⏳ Scraping **{channel_name}**...\n"
                        f"- Messages in this channel: `{ch_msgs:,}`\n"
                        f"- Total messages read: `{total_msgs:,}`\n"
                        f"- Embed events parsed: `{events:,}`"
                    )
                )
            except discord.HTTPException:
                pass

        stats = await scrape_channels(
            self.bot,
            channel_ids,
            limit_per_channel=limit,
            progress_callback=on_progress,
        )
        await save_scraped_stats(stats)

        summary = stats.get("summary", {})
        done_msg = (
            f"✅ Scraping complete!\n"
            f"- Channels scanned: `{len(stats.get('scanned_channels', []))}`\n"
            f"- Messages read: `{stats.get('scanned_messages', 0):,}`\n"
            f"- Embed events parsed: `{summary.get('total_events', 0):,}`\n"
            f"- Unique members: `{summary.get('total_users', 0):,}`\n"
            f"You can now run `/wrapped generate`."
        )
        try:
            await interaction.edit_original_response(content=done_msg)
        except discord.HTTPException:
            # Discord interaction tokens expire after 15 minutes; fall back to channel/DM.
            if interaction.channel is not None and isinstance(interaction.channel, discord.abc.Messageable):
                try:
                    await interaction.channel.send(f"{interaction.user.mention}\n{done_msg}")
                    return
                except discord.HTTPException:
                    pass
            try:
                await interaction.user.send(done_msg)
            except discord.HTTPException:
                pass

    @wrapped_group.command(name="generate", description="Process scraped data into a Server Wrapped GIF.")
    @app_commands.describe(
        channel="Target channel to post the GIF (optional, defaults to report channel)",
        year="Wrapped year (default: 2026)",
        seconds_per_slide="Seconds each slide stays on screen (default: 3.5)",
    )
    async def wrapped_generate(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel | None = None,
        year: str = "2026",
        seconds_per_slide: float = 3.5,
    ) -> None:
        if not await self._require_owner(interaction):
            return

        stats = load_scraped_stats()
        if not stats or not stats.get("summary"):
            await interaction.response.send_message(
                "No scraped data found yet. Run `/scrape run` first.",
                ephemeral=True,
            )
            return

        cfg = load_config()
        target_channel: discord.abc.Messageable | None = channel
        if target_channel is None and cfg.get("report_channel_id"):
            ch_id = int(cfg["report_channel_id"])
            fetched = self.bot.get_channel(ch_id)
            if fetched is None:
                try:
                    fetched = await self.bot.fetch_channel(ch_id)
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    fetched = None
            if isinstance(fetched, discord.abc.Messageable):
                target_channel = fetched

        await interaction.response.defer(ephemeral=True)

        user_names: dict[str, str] = {}
        channel_names: dict[str, str] = {}
        guild = interaction.guild
        server_name = guild.name if guild else "Our Discord Server"
        if guild:
            for member in guild.members:
                user_names[str(member.id)] = member.display_name
            for gch in guild.channels:
                channel_names[str(gch.id)] = gch.name

        duration_ms = max(1000, min(10000, int(seconds_per_slide * 1000)))
        gif_path = await asyncio.to_thread(
            generate_wrapped_gif,
            stats,
            server_name=server_name,
            year=year,
            user_names=user_names,
            channel_names=channel_names,
            frame_duration_ms=duration_ms,
        )

        file = discord.File(fp=str(gif_path), filename=f"server_wrapped_{year}.gif")
        if target_channel is not None:
            try:
                await target_channel.send(
                    content=f"🎉 **Server Wrapped {year} — {server_name}** is here!",
                    file=file,
                )
                await interaction.followup.send(
                    f"✅ Server Wrapped {year} generated and posted to {target_channel.mention}!",
                    ephemeral=True,
                )
                return
            except (discord.Forbidden, discord.HTTPException) as exc:
                await interaction.followup.send(
                    f"Failed to post to the target channel ({exc}). Sending the file here instead:",
                    file=discord.File(fp=str(gif_path), filename=f"server_wrapped_{year}.gif"),
                    ephemeral=True,
                )
                return

        await interaction.followup.send(
            content=f"✅ Server Wrapped {year} generated! (Report channel is not set, so sending it here.)",
            file=file,
            ephemeral=True,
        )

    @wrapped_group.command(
        name="embed",
        description="Post a public auto-sliding Server Wrapped embed (manual trigger, Owner only).",
    )
    @app_commands.describe(
        channel="Target channel to post the Wrapped embed (optional, defaults to report channel)",
        year="Wrapped year (default: 2026)",
        auto_seconds="Seconds before auto-advancing to the next page (default: 30)",
    )
    async def wrapped_embed(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel | None = None,
        year: str = "2026",
        auto_seconds: int = 30,
    ) -> None:
        if not await self._require_owner(interaction):
            return

        stats = load_scraped_stats()
        if not stats or not stats.get("summary"):
            await interaction.response.send_message(
                "No scraped data found yet. Run `/scrape run` first.",
                ephemeral=True,
            )
            return

        cfg = load_config()
        target_channel: discord.abc.Messageable | None = channel
        if target_channel is None and cfg.get("report_channel_id"):
            ch_id = int(cfg["report_channel_id"])
            fetched = self.bot.get_channel(ch_id)
            if fetched is None:
                try:
                    fetched = await self.bot.fetch_channel(ch_id)
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    fetched = None
            if isinstance(fetched, discord.abc.Messageable):
                target_channel = fetched

        guild = interaction.guild
        server_name = guild.name if guild else "Our Discord Server"
        pages = build_wrapped_pages(
            stats,
            server_name=server_name,
            year=year,
            guild=guild,
        )
        interval = max(10, min(300, auto_seconds))
        view = WrappedGlobalView(pages, interval_seconds=float(interval))

        if target_channel is not None:
            try:
                msg = await target_channel.send(embed=pages[0], view=view)
                view.start_auto_rotate(msg)
                await interaction.response.send_message(
                    f"✅ Public Server Wrapped {year} posted to {target_channel.mention} "
                    f"(auto-slides every {interval}s).",
                    ephemeral=True,
                )
                return
            except (discord.Forbidden, discord.HTTPException) as exc:
                await interaction.response.send_message(
                    f"Failed to post to the target channel ({exc}).",
                    ephemeral=True,
                )
                return

        await interaction.response.send_message(embed=pages[0], view=view)
        msg = await interaction.original_response()
        view.start_auto_rotate(msg)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(WrappedCog(bot))
