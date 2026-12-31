from __future__ import annotations

import logging

import discord
from discord.ext import commands

from approval.handler import ApproveWishButton, RejectWishButton
from config import DISCORD_BOT_TOKEN, GUILD_ID, OWNER_USER_ID
from storage.db import ensure_data_dir
from wrapped.embeds import WrappedOpenButton

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("discord-wish-bot")

INITIAL_EXTENSIONS = [
    "commands.wish",
    "commands.owner_config",
    "commands.wrapped",
    "scheduler.sender",
]


class NewYearWishBot(commands.Bot):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = True
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self) -> None:
        ensure_data_dir()

        # Register persistent dynamic buttons so buttons survive restarts
        self.add_dynamic_items(ApproveWishButton, RejectWishButton, WrappedOpenButton)

        for ext in INITIAL_EXTENSIONS:
            await self.load_extension(ext)
            logger.info("Loaded extension: %s", ext)

        if GUILD_ID:
            guild = discord.Object(id=GUILD_ID)
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            logger.info("Synced %d slash commands to guild %s", len(synced), GUILD_ID)
        else:
            synced = await self.tree.sync()
            logger.info("Synced %d slash commands globally", len(synced))

    async def on_ready(self) -> None:
        logger.info("Bot online as %s (ID: %s)", self.user, self.user.id if self.user else "?")
        if OWNER_USER_ID is None:
            logger.warning(
                "OWNER_USER_ID is not set in environment/.env! "
                "/config, /scrape, /wrapped, and /forcesend cannot be used."
            )


def main() -> None:
    if not DISCORD_BOT_TOKEN:
        raise RuntimeError(
            "DISCORD_BOT_TOKEN is not set! "
            "Copy .env.example to .env or configure the environment variable on Bot-hosting.net."
        )
    bot = NewYearWishBot()
    bot.run(DISCORD_BOT_TOKEN)


if __name__ == "__main__":
    main()
