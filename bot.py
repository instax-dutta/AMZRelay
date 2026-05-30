#!/usr/bin/env python3
import os
import sys
import signal
import logging
import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("amz_nrt.bot")

TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN or TOKEN == "your_discord_bot_token_here":
    log.error("DISCORD_TOKEN is not set in .env")
    sys.exit(1)

bot = commands.Bot(intents=discord.Intents.default())


@bot.event
async def on_ready():
    log.info("logged in as %s (ID: %s)", bot.user, bot.user.id)
    await bot.change_presence(
        activity=discord.Activity(
            type=discord.ActivityType.watching,
            name="Searching Amazon deals"
        )
    )
    url = f"https://discord.com/api/oauth2/authorize?client_id={bot.user.id}&permissions=0&scope=bot%20applications.commands"
    log.info("invite URL: %s", url)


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
        await ctx.respond(f"An unexpected error occurred.", ephemeral=True)


for ext in ["cogs.search", "cogs.info"]:
    bot.load_extension(ext)

if __name__ == "__main__":
    loop = bot.loop
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, lambda: loop.create_task(bot.close()))
        except NotImplementedError:
            pass
    bot.run(TOKEN)
