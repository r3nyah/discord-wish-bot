from __future__ import annotations

import re

import discord

from config import OWNER_USER_ID
from storage.db import get_wish, load_config, update_wish_status


def is_owner(user_id: int) -> bool:
    return OWNER_USER_ID is not None and user_id == OWNER_USER_ID


def is_admin(member: discord.Member | discord.User, cfg: dict | None = None) -> bool:
    if is_owner(member.id):
        return True
    if cfg is None:
        cfg = load_config()
    admin_user_ids: list[int] = cfg.get("admin_user_ids", [])
    if member.id in admin_user_ids:
        return True
    admin_role_id = cfg.get("admin_role_id")
    if admin_role_id and isinstance(member, discord.Member):
        return any(role.id == admin_role_id for role in member.roles)
    return False


def build_approval_embed(
    wish: dict,
    status_override: str | None = None,
    reviewer_mention: str | None = None,
) -> discord.Embed:
    status = status_override or wish.get("status", "pending")
    color_map = {
        "pending": discord.Color.gold(),
        "approved": discord.Color.green(),
        "rejected": discord.Color.red(),
        "sent": discord.Color.blurple(),
        "failed": discord.Color.dark_gray(),
    }
    label_map = {
        "pending": "⏳ Pending Review",
        "approved": "✅ Approved (Queued)",
        "rejected": "❌ Rejected (Silent)",
        "sent": "📨 Sent",
        "failed": "⚠️ Failed (DMs Closed)",
    }

    embed = discord.Embed(
        title=f"✨ New Year Wish — {wish['id']}",
        color=color_map.get(status, discord.Color.gold()),
    )
    embed.add_field(name="From", value=f"<@{wish['sender_id']}> (`{wish['sender_id']}`)", inline=True)
    embed.add_field(name="To", value=f"<@{wish['receiver_id']}> (`{wish['receiver_id']}`)", inline=True)
    embed.add_field(name="Message", value=wish["message"], inline=False)
    embed.add_field(name="Status", value=label_map.get(status, status), inline=True)
    if reviewer_mention:
        embed.add_field(name="Reviewed by", value=reviewer_mention, inline=True)
    embed.set_footer(text=f"Submitted: {wish.get('submitted_at', '-')}")
    return embed


def build_approval_view(wish_id: str, disabled: bool = False) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(
        discord.ui.Button(
            label="Approve",
            emoji="✅",
            style=discord.ButtonStyle.success,
            custom_id=f"wish_approve:{wish_id}",
            disabled=disabled,
        )
    )
    view.add_item(
        discord.ui.Button(
            label="Reject",
            emoji="❌",
            style=discord.ButtonStyle.danger,
            custom_id=f"wish_reject:{wish_id}",
            disabled=disabled,
        )
    )
    return view


async def _handle_review_click(
    interaction: discord.Interaction,
    wish_id: str,
    decision: str,
) -> None:
    cfg = load_config()
    if not is_admin(interaction.user, cfg):
        await interaction.response.send_message(
            "You do not have permission to review wishes.",
            ephemeral=True,
        )
        return

    wish = await get_wish(wish_id)
    if wish is None:
        await interaction.response.send_message(
            f"Wish `{wish_id}` was not found.",
            ephemeral=True,
        )
        return

    if wish.get("status") != "pending":
        await interaction.response.send_message(
            f"Wish `{wish_id}` has already been reviewed (status: `{wish.get('status')}`).",
            ephemeral=True,
        )
        return

    updated = await update_wish_status(
        wish_id,
        decision,
        reviewed_by=interaction.user.id,
    )
    if updated is None:
        await interaction.response.send_message(
            "Failed to update wish status.",
            ephemeral=True,
        )
        return

    embed = build_approval_embed(
        updated,
        status_override=decision,
        reviewer_mention=interaction.user.mention,
    )
    disabled_view = build_approval_view(wish_id, disabled=True)
    await interaction.response.edit_message(embed=embed, view=disabled_view)

    # Note: Silent reject — sender is intentionally NEVER notified.


class ApproveWishButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"wish_approve:(?P<wish_id>wish_\d+)",
):
    def __init__(self, wish_id: str) -> None:
        super().__init__(
            discord.ui.Button(
                label="Approve",
                emoji="✅",
                style=discord.ButtonStyle.success,
                custom_id=f"wish_approve:{wish_id}",
            )
        )
        self.wish_id = wish_id

    @classmethod
    async def from_custom_id(
        cls,
        interaction: discord.Interaction,
        item: discord.ui.Button,
        match: re.Match[str],
    ) -> ApproveWishButton:
        return cls(match.group("wish_id"))

    async def callback(self, interaction: discord.Interaction) -> None:
        await _handle_review_click(interaction, self.wish_id, "approved")


class RejectWishButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"wish_reject:(?P<wish_id>wish_\d+)",
):
    def __init__(self, wish_id: str) -> None:
        super().__init__(
            discord.ui.Button(
                label="Reject",
                emoji="❌",
                style=discord.ButtonStyle.danger,
                custom_id=f"wish_reject:{wish_id}",
            )
        )
        self.wish_id = wish_id

    @classmethod
    async def from_custom_id(
        cls,
        interaction: discord.Interaction,
        item: discord.ui.Button,
        match: re.Match[str],
    ) -> RejectWishButton:
        return cls(match.group("wish_id"))

    async def callback(self, interaction: discord.Interaction) -> None:
        await _handle_review_click(interaction, self.wish_id, "rejected")
