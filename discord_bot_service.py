import asyncio
import time
import logging
from typing import Optional, List
from dataclasses import dataclass, field
from amazon_scraper import AmazonScraper
from product_cache import ProductCache

log = logging.getLogger("amz_nrt.service")


@dataclass
class SearchResult:
    term: str
    total_analyzed: int
    non_returnable_count: int
    duration: float = 0.0
    products: List[dict] = field(default_factory=list)
    error: Optional[str] = None
    filepath: Optional[str] = None
    from_cache: bool = False


class AmazonScraperService:
    def __init__(self):
        self.scraper = AmazonScraper()
        self.cache = ProductCache()

    async def search(self, term: str, max_products: int = 20) -> SearchResult:
        start = time.monotonic()
        try:
            # Check cache first
            cached = self.cache.get_search_results(term)
            if cached:
                products = cached.get('products', [])[:max_products]
                return SearchResult(
                    term=term,
                    total_analyzed=len(products),
                    non_returnable_count=len(products),
                    duration=time.monotonic() - start,
                    products=products,
                    from_cache=True
                )

            if not await self.scraper.search_amazon(term):
                return SearchResult(
                    term=term,
                    total_analyzed=0,
                    non_returnable_count=0,
                    duration=time.monotonic() - start,
                    error=self.scraper.last_error or "Search request to Amazon failed"
                )

            products = self.scraper.extract_product_info(max_products)
            if not products:
                return SearchResult(
                    term=term,
                    total_analyzed=0,
                    non_returnable_count=0,
                    duration=time.monotonic() - start,
                    error="No product listings found on Amazon"
                )

            non_ret = await self.scraper.analyze_products(products)
            filepath = self.scraper.save_results(non_ret, term) if non_ret else None

            # Save to cache
            self.cache.save_search_results(term, non_ret, {
                'total_analyzed': len(products),
                'duration': time.monotonic() - start
            })

            return SearchResult(
                term=term,
                total_analyzed=len(products),
                non_returnable_count=len(non_ret),
                duration=time.monotonic() - start,
                products=non_ret,
                filepath=filepath,
                from_cache=False
            )
        except Exception as e:
            log.exception("unexpected error in search")
            return SearchResult(
                term=term,
                total_analyzed=0,
                non_returnable_count=0,
                duration=time.monotonic() - start,
                error=str(e)
            )
        finally:
            await self.scraper.close()

    def get_cache_stats(self) -> dict:
        return self.cache.get_cache_stats()

    def search_cache(self, query: str, limit: int = 50) -> List[dict]:
        return self.cache.search_products(query, limit)

    def clear_cache(self, term: Optional[str] = None) -> bool:
        return self.cache.clear_cache(term)

