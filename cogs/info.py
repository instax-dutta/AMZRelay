import discord
from discord.ext import commands


class InfoCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.slash_command(name="ping", description="Check the bot's latency")
    async def ping(self, ctx: discord.ApplicationContext):
        ms = round(self.bot.latency * 1000)
        color = discord.Color.green() if ms < 200 else (discord.Color.orange() if ms < 500 else discord.Color.red())
        embed = discord.Embed(title="Pong", description=f"Gateway latency: **{ms}ms**", color=color)
        await ctx.respond(embed=embed, ephemeral=True)

    @commands.slash_command(name="about", description="About this bot")
    async def about(self, ctx: discord.ApplicationContext):
        embed = discord.Embed(
            title="Amazon Non-Returnable Products Finder",
            description="Finds products on Amazon India explicitly marked as non-returnable.",
            color=discord.Color.blue(),
        )
        embed.add_field(
            name="How it works",
            value="Searches Amazon \u2192 analyzes product pages \u2192 detects Non-Returnable badges \u2192 returns only items without replacement policies",
            inline=False
        )
        embed.add_field(
            name="Commands",
            value="`/search` \u2014 find non-returnable products\n`/ping` \u2014 check bot latency\n`/invite` \u2014 get bot invite link\n`/about` \u2014 this message",
            inline=False
        )
        embed.add_field(
            name="Detection",
            value="Uses badge detection and keyword matching. Only flags products explicitly marked non-returnable without replacement policies.",
            inline=False
        )
        embed.set_footer(text=f"Serving {len(self.bot.guilds):,} server{'s' if len(self.bot.guilds) != 1 else ''}")
        await ctx.respond(embed=embed, ephemeral=True)

    @commands.slash_command(name="invite", description="Get the bot invite link")
    async def invite(self, ctx: discord.ApplicationContext):
        invite_url = f"https://discord.com/api/oauth2/authorize?client_id={self.bot.user.id}&permissions=0&scope=bot%20applications.commands"
        embed = discord.Embed(
            title="Invite Bot",
            description="Click the button below to invite this bot to your server",
            color=discord.Color.green(),
        )
        embed.add_field(
            name="Invite Link",
            value=f"[Click here to invite]({invite_url})",
            inline=False
        )
        embed.set_footer(text="No special permissions required")
        await ctx.respond(embed=embed, ephemeral=True)


def setup(bot):
    bot.add_cog(InfoCog(bot))

