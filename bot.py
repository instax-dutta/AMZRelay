#!/usr/bin/env python3
import os
import sys
import signal
import logging
from logging.handlers import RotatingFileHandler
import discord
from discord.ext import commands, tasks
from dotenv import load_dotenv

load_dotenv()

# Setup logging with rotation
log_formatter = logging.Formatter(
    "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

# Console handler
console_handler = logging.StreamHandler(sys.stdout)
console_handler.setFormatter(log_formatter)
console_handler.setLevel(logging.INFO)

# File handler with rotation (10MB per file, keep 5 backups)
file_handler = RotatingFileHandler(
    "bot.log",
    maxBytes=10*1024*1024,
    backupCount=5,
    encoding='utf-8'
)
file_handler.setFormatter(log_formatter)
file_handler.setLevel(logging.DEBUG)

# Root logger setup
root_logger = logging.getLogger()
root_logger.setLevel(logging.DEBUG)
root_logger.addHandler(console_handler)
root_logger.addHandler(file_handler)

log = logging.getLogger("amz_nrt.bot")

TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN or TOKEN == "your_discord_bot_token_here":
    log.error("DISCORD_TOKEN is not set in .env")
    sys.exit(1)

bot = commands.Bot(intents=discord.Intents.default())


@tasks.loop(minutes=30)
async def update_presence():
    try:
        await bot.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name="Searching Amazon deals"
            )
        )
        log.info("Status updated: Watching 'Searching Amazon deals'")
    except Exception as e:
        log.error("Failed to update presence: %s", e)


@bot.event
async def on_ready():
    log.info("=" * 60)
    log.info("BOT STARTUP COMPLETE")
    log.info("=" * 60)
    log.info("Logged in as: %s (ID: %s)", bot.user, bot.user.id)
    log.info("Guilds: %d", len(bot.guilds))

    if not update_presence.is_running():
        update_presence.start()

    # Sync commands with Discord
    try:
        await bot.sync_commands()
        log.info("✓ Commands synced successfully")
    except Exception as e:
        log.error("✗ Failed to sync commands: %s", e)

    url = f"https://discord.com/api/oauth2/authorize?client_id={bot.user.id}&permissions=0&scope=bot%20applications.commands"
    log.info("Invite URL: %s", url)
    log.info("=" * 60)
    log.info("BOT IS READY AND RUNNING")
    log.info("=" * 60)


@bot.event
async def on_application_command_error(ctx: discord.ApplicationContext, error):
    if isinstance(error, commands.CommandOnCooldown):
        await ctx.respond(
            f"That command is on cooldown. Try again in **{error.retry_after:.0f}s**.",
            ephemeral=True,
        )
    elif isinstance(error, commands.MissingPermissions):
        await ctx.respond("You don't have permission to use this command.", ephemeral=True)
    else:
        log.exception("command error in %s", ctx.command)
        await ctx.respond("An unexpected error occurred.", ephemeral=True)


# Load cogs
log.info("Loading cogs...")
for ext in ["cogs.search", "cogs.info"]:
    try:
        bot.load_extension(ext)
        log.info("✓ Loaded cog: %s", ext)
    except Exception as e:
        log.error("✗ Failed to load cog %s: %s", ext, e)
        sys.exit(1)

log.info("All cogs loaded successfully")

if __name__ == "__main__":
    log.info("Starting bot...")
    loop = bot.loop
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, lambda: loop.create_task(bot.close()))
        except NotImplementedError:
            pass

    try:
        bot.run(TOKEN)
    except Exception as e:
        log.critical("Bot crashed: %s", e, exc_info=True)
        sys.exit(1)

