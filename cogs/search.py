import logging
import discord
from discord.ext import commands
from discord.commands import Option
from discord_bot_service import AmazonScraperService
from pagination import ProductPaginator, PaginationView

log = logging.getLogger("amz_nrt.cogs.search")


class SearchCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.slash_command(
        name="search",
        description="Find non-returnable products on Amazon India"
    )
    @commands.cooldown(1, 120, commands.BucketType.user)
    async def search(
        self,
        ctx: discord.ApplicationContext,
        term: Option(str, "Product to search for (e.g. watch, perfume)", required=True),
        count: Option(int, "Number of products to analyze (max 120)", required=False, default=50, min_value=1, max_value=120),
    ):
        await ctx.defer(ephemeral=True)
        service = AmazonScraperService()

        try:
            log.info(f"search started: user_id={ctx.author.id} count={count}")
            result = await service.search(term, count)
            log.info(f"search completed: user_id={ctx.author.id} nr={result.non_returnable_count}")

            if result.error:
                embed = discord.Embed(
                    title="❌ Search Failed",
                    description=f"Could not search for **{term}**.\nReason: {result.error}",
                    color=discord.Color.red(),
                )
                await ctx.followup.send(embed=embed, ephemeral=True)
                return

            if result.non_returnable_count == 0:
                embed = discord.Embed(
                    title="✅ No Non-Returnable Products Found",
                    description=(
                        f"Searched **{term}** — analyzed "
                        f"{result.total_analyzed:,} products, none were marked non-returnable."
                    ),
                    color=discord.Color.green(),
                )
                cache_note = " (from cache)" if result.from_cache else ""
                embed.set_footer(text=f"Search took {result.duration:.1f}s{cache_note} • Only products explicitly marked Non-Returnable are flagged.")
                await ctx.followup.send(embed=embed, ephemeral=True)
                return

            # Create paginator for results
            paginator = ProductPaginator(result.products, items_per_page=5)
            view = PaginationView(paginator)

            # Create first page embed
            embed = discord.Embed(
                title=f"🎯 Non-Returnable: {term}",
                description=(
                    f"Found **{result.non_returnable_count:,}** non-returnable products "
                    f"out of {result.total_analyzed:,} analyzed (⏱ {result.duration:.1f}s)"
                ),
                color=discord.Color.orange(),
            )

            first_page = paginator.get_page(0)
            for i, p in enumerate(first_page['products'], start=first_page['start_idx']):
                title = p.get("title", "Unknown")[:80]
                price = p.get("price", "N/A")
                rating = p.get("rating", "N/A")
                url = p.get("url")
                value = f"**Price:** {price}\n**Rating:** {rating}"
                if url:
                    value += f"\n[View on Amazon]({url})"
                embed.add_field(name=f"{i}. {title}", value=value, inline=False)

            cache_note = " (from cache)" if result.from_cache else ""
            embed.set_footer(text=f"Page 1/{paginator.total_pages}{cache_note} • Use buttons to navigate")

            msg = await ctx.followup.send(embed=embed, view=view, ephemeral=True)
            view.message = msg

            log.info(
                "search complete: term=%s analyzed=%d nr=%d duration=%.1fs user=%s from_cache=%s",
                term, result.total_analyzed, result.non_returnable_count,
                result.duration, ctx.author, result.from_cache,
            )
        except Exception as e:
            log.exception("search command error")
            try:
                await ctx.followup.send("An error occurred. Please try again.", ephemeral=True)
            except Exception as e2:
                log.error(f"failed to send error message: {e2}")

def setup(bot):
    bot.add_cog(SearchCog(bot))
