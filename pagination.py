import discord
from typing import List, Dict, Optional
import logging

log = logging.getLogger("amz_nrt.pagination")


class ProductPaginator:
    def __init__(self, products: List[Dict], items_per_page: int = 5):
        self.products = products
        self.items_per_page = items_per_page
        self.total_pages = (len(products) + items_per_page - 1) // items_per_page
        self.current_page = 0

    def get_page(self, page_num: int = 0) -> Dict:
        if page_num < 0 or page_num >= self.total_pages:
            page_num = 0
        self.current_page = page_num

        start_idx = page_num * self.items_per_page
        end_idx = start_idx + self.items_per_page
        page_products = self.products[start_idx:end_idx]

        return {
            'page': page_num + 1,
            'total_pages': self.total_pages,
            'products': page_products,
            'start_idx': start_idx + 1,
            'end_idx': min(end_idx, len(self.products)),
            'total_items': len(self.products)
        }

    def create_embed(self, page_num: int = 0, title: str = "Products", color: discord.Color = discord.Color.orange()) -> discord.Embed:
        page_data = self.get_page(page_num)

        embed = discord.Embed(
            title=f"{title} (Page {page_data['page']}/{page_data['total_pages']})",
            description=f"Showing {page_data['start_idx']}-{page_data['end_idx']} of {page_data['total_items']} results",
            color=color,
        )

        for i, product in enumerate(page_data['products'], start=page_data['start_idx']):
            title_text = product.get('title', 'Unknown')[:80]
            price = product.get('price', 'N/A')
            url = product.get('url')
            rating = product.get('rating', 'N/A')

            value = f"**Price:** {price}\n**Rating:** {rating}"
            if url:
                value += f"\n[View on Amazon]({url})"

            embed.add_field(name=f"{i}. {title_text}", value=value, inline=False)

        embed.set_footer(text=f"Page {page_data['page']}/{page_data['total_pages']} • Use buttons to navigate")
        return embed

    def has_previous(self) -> bool:
        return self.current_page > 0

    def has_next(self) -> bool:
        return self.current_page < self.total_pages - 1

    def next_page(self) -> int:
        if self.has_next():
            self.current_page += 1
        return self.current_page

    def previous_page(self) -> int:
        if self.has_previous():
            self.current_page -= 1
        return self.current_page


class PaginationView(discord.ui.View):
    def __init__(self, paginator: ProductPaginator, timeout: int = 300):
        super().__init__(timeout=timeout)
        self.paginator = paginator
        self.message: Optional[discord.Message] = None  # kept for on_timeout cleanup

    @discord.ui.button(label="◀ Previous", style=discord.ButtonStyle.primary)
    async def previous_button(self, button: discord.ui.Button, interaction: discord.Interaction):
        self.paginator.previous_page()
        embed = self.paginator.create_embed(self.paginator.current_page)
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="Next ▶", style=discord.ButtonStyle.primary)
    async def next_button(self, button: discord.ui.Button, interaction: discord.Interaction):
        self.paginator.next_page()
        embed = self.paginator.create_embed(self.paginator.current_page)
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="🏠 Home", style=discord.ButtonStyle.secondary)
    async def home_button(self, button: discord.ui.Button, interaction: discord.Interaction):
        self.paginator.current_page = 0
        embed = self.paginator.create_embed(0)
        await interaction.response.edit_message(embed=embed, view=self)

    async def on_timeout(self):
        if self.message:
            try:
                await self.message.edit(view=None)
            except Exception:
                pass
