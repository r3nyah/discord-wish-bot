from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from approval.handler import is_owner
from scheduler.sender import dispatch_approved_wishes, parse_event_datetime
from storage.db import add_admin_user, count_wishes_by_status, load_config, update_config

NO_ACCESS_MSG = "You do not have permission to use this command."


class OwnerConfigCog(commands.Cog):
    config_group = app_commands.Group(
        name="config",
        description="System settings for New Year Wish Bot (Owner only).",
        default_permissions=discord.Permissions(administrator=True),
    )

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def _require_owner(self, interaction: discord.Interaction) -> bool:
        if not is_owner(interaction.user.id):
            await interaction.response.send_message(NO_ACCESS_MSG, ephemeral=True)
            return False
        return True

    @config_group.command(name="set_approval_channel", description="Set the wish approval channel.")
    @app_commands.describe(channel="Channel where admins review wishes")
    async def set_approval_channel(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel,
    ) -> None:
        if not await self._require_owner(interaction):
            return
        await update_config(approval_channel_id=channel.id)
        await interaction.response.send_message(
            f"✅ Approval channel set to {channel.mention} (`{channel.id}`).",
            ephemeral=True,
        )

    @config_group.command(name="set_report_channel", description="Set the public channel for final recap & Wrapped.")
    @app_commands.describe(channel="Channel where the final recap will be posted")
    async def set_report_channel(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel,
    ) -> None:
        if not await self._require_owner(interaction):
            return
        await update_config(report_channel_id=channel.id)
        await interaction.response.send_message(
            f"✅ Report channel set to {channel.mention} (`{channel.id}`).",
            ephemeral=True,
        )

    @config_group.command(name="set_admin_role", description="Set the role allowed to approve/reject wishes.")
    @app_commands.describe(role="Discord admin role")
    async def set_admin_role(
        self,
        interaction: discord.Interaction,
        role: discord.Role,
    ) -> None:
        if not await self._require_owner(interaction):
            return
        await update_config(admin_role_id=role.id)
        await interaction.response.send_message(
            f"✅ Admin role set to {role.mention} (`{role.id}`).",
            ephemeral=True,
        )

    @config_group.command(name="set_admin_user", description="Add a specific user allowed to approve/reject wishes.")
    @app_commands.describe(user="Discord member to grant approval access")
    async def set_admin_user(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
    ) -> None:
        if not await self._require_owner(interaction):
            return
        cfg = await add_admin_user(user.id)
        await interaction.response.send_message(
            f"✅ Added {user.mention} to the approval admin list.\n"
            f"Total admin user IDs: `{len(cfg['admin_user_ids'])}`",
            ephemeral=True,
        )

    @config_group.command(name="set_event_time", description="Set the wish delivery date & time (WIB).")
    @app_commands.describe(datetime_str="Format: YYYY-MM-DD HH:MM:SS (example: 2027-01-01 00:00:00)")
    async def set_event_time(
        self,
        interaction: discord.Interaction,
        datetime_str: str,
    ) -> None:
        if not await self._require_owner(interaction):
            return
        parsed = parse_event_datetime(datetime_str)
        if parsed is None:
            await interaction.response.send_message(
                "Invalid date/time format. Use `YYYY-MM-DD HH:MM:SS` (example: `2027-01-01 00:00:00`).",
                ephemeral=True,
            )
            return
        formatted = parsed.strftime("%Y-%m-%d %H:%M:%S")
        await update_config(event_datetime=formatted, event_sent=False)
        await interaction.response.send_message(
            f"✅ Event time set to **{formatted} WIB** (delivery status reset to not sent yet).",
            ephemeral=True,
        )

    @config_group.command(
        name="set_scrape_channels",
        description="Set Dyno & Carl-bot log channels for Server Wrapped.",
    )
    @app_commands.describe(
        channel1="First log channel (e.g. Dyno)",
        channel2="Second log channel (e.g. Carl-bot, optional)",
    )
    async def set_scrape_channels(
        self,
        interaction: discord.Interaction,
        channel1: discord.TextChannel,
        channel2: discord.TextChannel | None = None,
    ) -> None:
        if not await self._require_owner(interaction):
            return
        ids = [channel1.id]
        mentions = [channel1.mention]
        if channel2 is not None and channel2.id != channel1.id:
            ids.append(channel2.id)
            mentions.append(channel2.mention)
        await update_config(scrape_channel_ids=ids)
        await interaction.response.send_message(
            f"✅ Scrape channels set to: {', '.join(mentions)}",
            ephemeral=True,
        )

    @config_group.command(name="show", description="Show active bot configuration (ephemeral).")
    async def show(self, interaction: discord.Interaction) -> None:
        if not await self._require_owner(interaction):
            return
        cfg = load_config()
        counts = count_wishes_by_status()

        approval = f"<#{cfg['approval_channel_id']}>" if cfg.get("approval_channel_id") else "*(not set)*"
        report = f"<#{cfg['report_channel_id']}>" if cfg.get("report_channel_id") else "*(not set)*"
        admin_role = f"<@&{cfg['admin_role_id']}>" if cfg.get("admin_role_id") else "*(not set)*"
        admin_users = (
            ", ".join(f"<@{uid}>" for uid in cfg.get("admin_user_ids", []))
            if cfg.get("admin_user_ids")
            else "*(none)*"
        )
        scrape_ch = (
            ", ".join(f"<#{cid}>" for cid in cfg.get("scrape_channel_ids", []))
            if cfg.get("scrape_channel_ids")
            else "*(not set)*"
        )
        event_dt = cfg.get("event_datetime") or "*(not set)*"
        sent_flag = "Already sent" if cfg.get("event_sent") else "Not sent yet"

        embed = discord.Embed(
            title="⚙️ Active Bot Configuration",
            color=discord.Color.teal(),
        )
        embed.add_field(name="Approval Channel", value=approval, inline=True)
        embed.add_field(name="Report Channel", value=report, inline=True)
        embed.add_field(name="Admin Role", value=admin_role, inline=True)
        embed.add_field(name="Admin User IDs", value=admin_users, inline=False)
        embed.add_field(name="Event Time (WIB)", value=f"`{event_dt}` ({sent_flag})", inline=True)
        embed.add_field(name="Scrape Channels", value=scrape_ch, inline=True)
        embed.add_field(
            name="Wish Data Summary",
            value=(
                f"Pending: **{counts.get('pending', 0)}** | "
                f"Approved: **{counts.get('approved', 0)}** | "
                f"Rejected: **{counts.get('rejected', 0)}** | "
                f"Sent: **{counts.get('sent', 0)}** | "
                f"Failed: **{counts.get('failed', 0)}**"
            ),
            inline=False,
        )
        if cfg.get("last_sent_at"):
            embed.set_footer(text=f"Last sent: {cfg['last_sent_at']}")

        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(
        name="forcesend",
        description="Send all approved wishes immediately (Owner only, for testing).",
    )
    @app_commands.default_permissions(administrator=True)
    async def forcesend(self, interaction: discord.Interaction) -> None:
        if not await self._require_owner(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        result = await dispatch_approved_wishes(self.bot, force=True)
        if result.get("skipped_busy"):
            await interaction.followup.send(
                "Wish delivery is already in progress. Please wait until it finishes.",
                ephemeral=True,
            )
            return
        if result["total"] == 0:
            await interaction.followup.send(
                "There are no `approved` wishes to send.",
                ephemeral=True,
            )
            return
        await interaction.followup.send(
            f"✅ Forcesend complete! Sent: **{result['sent']}**, "
            f"Failed: **{result['failed']}**, Total: **{result['total']}**.",
            ephemeral=True,
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(OwnerConfigCog(bot))
