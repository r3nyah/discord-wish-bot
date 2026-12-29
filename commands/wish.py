from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from approval.handler import build_approval_embed, build_approval_view, is_admin
from config import MAX_WISH_LENGTH
from storage.db import (
    count_wishes_by_status,
    create_wish,
    get_wishes_by_sender,
    load_config,
    load_wishes,
)


class WishCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="wish", description="Send an anonymous New Year wish to another member.")
    @app_commands.describe(
        receiver="Member who will receive your wish",
        message=f"Your wish message (max {MAX_WISH_LENGTH} characters)",
    )
    async def wish(
        self,
        interaction: discord.Interaction,
        receiver: discord.Member,
        message: str,
    ) -> None:
        message = message.strip()

        if receiver.id == interaction.user.id:
            await interaction.response.send_message(
                "You cannot send a wish to yourself.",
                ephemeral=True,
            )
            return

        if receiver.bot:
            await interaction.response.send_message(
                "You cannot send a wish to a bot.",
                ephemeral=True,
            )
            return

        if not message:
            await interaction.response.send_message(
                "Your message cannot be empty.",
                ephemeral=True,
            )
            return

        if len(message) > MAX_WISH_LENGTH:
            await interaction.response.send_message(
                f"Your message is too long ({len(message)} characters). Maximum is {MAX_WISH_LENGTH} characters.",
                ephemeral=True,
            )
            return

        cfg = load_config()
        approval_channel_id = cfg.get("approval_channel_id")
        if not approval_channel_id:
            await interaction.response.send_message(
                "The approval channel has not been configured yet. Please try again later.",
                ephemeral=True,
            )
            return

        approval_channel = self.bot.get_channel(int(approval_channel_id))
        if approval_channel is None:
            try:
                approval_channel = await self.bot.fetch_channel(int(approval_channel_id))
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                approval_channel = None

        if not isinstance(approval_channel, discord.abc.Messageable):
            await interaction.response.send_message(
                "The bot cannot access the approval channel. Please contact the server owner.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)

        wish = await create_wish(
            sender_id=interaction.user.id,
            receiver_id=receiver.id,
            message=message,
        )

        embed = build_approval_embed(wish)
        view = build_approval_view(wish["id"])
        try:
            await approval_channel.send(embed=embed, view=view)
        except (discord.Forbidden, discord.HTTPException):
            await interaction.followup.send(
                "Your wish was saved, but the bot failed to post it to the approval channel. Please contact the server owner.",
                ephemeral=True,
            )
            return

        await interaction.followup.send(
            f"Your wish (`{wish['id']}`) has been submitted and is waiting for admin approval. "
            "If approved, it will be delivered anonymously at the scheduled time! ✨",
            ephemeral=True,
        )

    @app_commands.command(name="wishstatus", description="Check the status of wishes you have submitted.")
    async def wishstatus(self, interaction: discord.Interaction) -> None:
        wishes = get_wishes_by_sender(interaction.user.id)
        if not wishes:
            await interaction.response.send_message(
                "You have not submitted any wishes yet.",
                ephemeral=True,
            )
            return

        status_labels = {
            "pending": "⏳ Pending Approval",
            "approved": "✅ Approved (Queued)",
            "rejected": "❌ Not Approved",
            "sent": "📨 Sent",
            "failed": "⚠️ Failed (DMs Closed)",
        }

        embed = discord.Embed(
            title="📋 Your Wish Status",
            color=discord.Color.blurple(),
        )
        for w in wishes[-15:]:
            preview = w["message"] if len(w["message"]) <= 80 else w["message"][:77] + "..."
            label = status_labels.get(w.get("status", "pending"), w.get("status", "pending"))
            embed.add_field(
                name=f"{w['id']} → to <@{w['receiver_id']}>",
                value=f"{label}\n> {preview}",
                inline=False,
            )

        if len(wishes) > 15:
            embed.set_footer(text=f"Showing the latest 15 of {len(wishes)} wishes.")

        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(
        name="wishlist",
        description="View submitted wishes (Admin & Owner only).",
    )
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.describe(status="Filter wishes by status (optional)")
    @app_commands.choices(
        status=[
            app_commands.Choice(name="All", value="all"),
            app_commands.Choice(name="Pending", value="pending"),
            app_commands.Choice(name="Approved", value="approved"),
            app_commands.Choice(name="Rejected", value="rejected"),
            app_commands.Choice(name="Sent", value="sent"),
            app_commands.Choice(name="Failed", value="failed"),
        ]
    )
    async def wishlist(
        self,
        interaction: discord.Interaction,
        status: app_commands.Choice[str] | None = None,
    ) -> None:
        cfg = load_config()
        if not is_admin(interaction.user, cfg):
            await interaction.response.send_message(
                "You do not have permission to use this command.",
                ephemeral=True,
            )
            return

        selected = status.value if status else "all"
        wishes = load_wishes()
        if selected != "all":
            wishes = [w for w in wishes if w.get("status") == selected]

        if not wishes:
            await interaction.response.send_message(
                f"No wishes found with status `{selected}`.",
                ephemeral=True,
            )
            return

        status_labels = {
            "pending": "⏳ Pending",
            "approved": "✅ Approved",
            "rejected": "❌ Rejected",
            "sent": "📨 Sent",
            "failed": "⚠️ Failed",
        }

        title_suffix = f" ({selected.title()})" if selected != "all" else " (All)"
        embed = discord.Embed(
            title=f"📥 Submitted Wishes{title_suffix}",
            color=discord.Color.gold(),
        )
        for w in wishes[-15:]:
            preview = w["message"] if len(w["message"]) <= 120 else w["message"][:117] + "..."
            label = status_labels.get(w.get("status", "pending"), w.get("status", "pending"))
            embed.add_field(
                name=f"{w['id']} • {label}",
                value=f"From <@{w['sender_id']}> → To <@{w['receiver_id']}>\n> {preview}",
                inline=False,
            )

        counts = count_wishes_by_status()
        footer = (
            f"Showing latest {min(len(wishes), 15)} of {len(wishes)} results | "
            f"P:{counts.get('pending', 0)} A:{counts.get('approved', 0)} "
            f"R:{counts.get('rejected', 0)} S:{counts.get('sent', 0)} F:{counts.get('failed', 0)}"
        )
        embed.set_footer(text=footer)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(
        name="admininfo",
        description="View active channels and wish summary (Admin & Owner only).",
    )
    @app_commands.default_permissions(manage_messages=True)
    async def admininfo(self, interaction: discord.Interaction) -> None:
        cfg = load_config()
        if not is_admin(interaction.user, cfg):
            await interaction.response.send_message(
                "You do not have permission to use this command.",
                ephemeral=True,
            )
            return

        counts = count_wishes_by_status()
        approval = f"<#{cfg['approval_channel_id']}>" if cfg.get("approval_channel_id") else "*(not set)*"
        report = f"<#{cfg['report_channel_id']}>" if cfg.get("report_channel_id") else "*(not set)*"
        admin_role = f"<@&{cfg['admin_role_id']}>" if cfg.get("admin_role_id") else "*(not set)*"
        scrape_ch = (
            ", ".join(f"<#{cid}>" for cid in cfg.get("scrape_channel_ids", []))
            if cfg.get("scrape_channel_ids")
            else "*(not set)*"
        )
        event_dt = cfg.get("event_datetime") or "*(not set)*"
        sent_flag = "Already sent" if cfg.get("event_sent") else "Not sent yet"

        embed = discord.Embed(
            title="🛠️ Admin Overview",
            color=discord.Color.teal(),
        )
        embed.add_field(name="Approval Channel", value=approval, inline=True)
        embed.add_field(name="Report Channel", value=report, inline=True)
        embed.add_field(name="Admin Role", value=admin_role, inline=True)
        embed.add_field(name="Scrape Channels", value=scrape_ch, inline=True)
        embed.add_field(name="Event Time (WIB)", value=f"`{event_dt}`\n({sent_flag})", inline=True)
        embed.add_field(
            name="Wish Summary",
            value=(
                f"Pending: **{counts.get('pending', 0)}**\n"
                f"Approved: **{counts.get('approved', 0)}**\n"
                f"Rejected: **{counts.get('rejected', 0)}**\n"
                f"Sent: **{counts.get('sent', 0)}**\n"
                f"Failed: **{counts.get('failed', 0)}**"
            ),
            inline=False,
        )
        if cfg.get("last_sent_at"):
            embed.set_footer(text=f"Last sent: {cfg['last_sent_at']}")

        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(WishCog(bot))
