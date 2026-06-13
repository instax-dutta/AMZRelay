import asyncio
import logging
import urllib.parse
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from dataclasses import dataclass, field
from collections import OrderedDict
import aiohttp
from bs4 import BeautifulSoup
from config import Config

log = logging.getLogger("amz_nrt.scraper")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "Accept-Language": "en-IN,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Referer": "https://www.amazon.in/",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Cache-Control": "max-age=0",
}

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/121.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2.1 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36 Edg/121.0.0.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
]

@dataclass
class CacheEntry:
    content: str
    timestamp: datetime

class AmazonScraper:
    MAX_CACHE_SIZE = 50

    def __init__(self):
        self.config = Config()
        self.session: Optional[aiohttp.ClientSession] = None
        self._cache: OrderedDict[str, CacheEntry] = OrderedDict()
        self._semaphore = asyncio.Semaphore(self.config.REQUEST_CONCURRENCY)
        self.last_error: Optional[str] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession(headers=HEADERS)
        return self.session

    async def _fetch_cached_or_new(self, url: str) -> Optional[str]:
        cache_entry = self._cache.get(url)
        if cache_entry:
            if datetime.now() - cache_entry.timestamp < timedelta(minutes=self.config.CACHE_TTL_MINUTES):
                log.debug(f"cache hit: {url[:60]}")
                self._cache.move_to_end(url)
                return cache_entry.content
            else:
                del self._cache[url]

        return await self._fetch_url(url)

    def _cache_set(self, url: str, content: str):
        self._cache[url] = CacheEntry(content=content, timestamp=datetime.now())
        self._cache.move_to_end(url)
        while len(self._cache) > self.MAX_CACHE_SIZE:
            self._cache.popitem(last=False)

    def _evict_expired_cache(self):
        ttl = timedelta(minutes=self.config.CACHE_TTL_MINUTES)
        now = datetime.now()
        expired = [k for k, v in self._cache.items() if now - v.timestamp >= ttl]
        for k in expired:
            del self._cache[k]

    async def _fetch_url(self, url: str) -> Optional[str]:
        async with self._semaphore:
            try:
                session = await self._get_session()
                # Rotate user agent per request to reduce block rate
                headers = HEADERS.copy()
                import random
                headers["User-Agent"] = random.choice(USER_AGENTS)
                async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                    if resp.status == 200:
                        content = await resp.text()
                        self._cache_set(url, content)
                        return content
                    else:
                        log.warning(f"fetch failed [{resp.status}]: {url[:60]}")
                        return None
            except asyncio.TimeoutError:
                log.warning(f"timeout fetching {url[:60]}")
                return None
            except Exception as e:
                log.warning(f"fetch error {url[:60]}: {e}")
                return None

    async def search_amazon(self, term: str) -> bool:
        self.last_error = None
        try:
            log.info(f"searching Amazon for '{term}'")
            search_url = f"{self.config.AMAZON_BASE_URL}/s?k={urllib.parse.quote(term)}"
            content = await self._fetch_url(search_url)
            if not content:
                log.error("search page fetch failed")
                self.last_error = "Failed to fetch Amazon search page (network error or timeout)"
                return False
            
            # Check for CAPTCHA/Block
            content_lower = content.lower()
            if "captcha" in content_lower or "robot check" in content_lower or "api-services-support@amazon.com" in content_lower:
                log.error("Amazon CAPTCHA / bot detection page encountered")
                self.last_error = "Amazon blocked the request (CAPTCHA / Robot check encountered)"
                return False

            soup = BeautifulSoup(content, 'lxml')
            if not soup.find_all('div', {'data-component-type': 's-search-result'}):
                soup.decompose()
                log.error("no search results found in page")
                self.last_error = "No search results found on the Amazon page"
                return False
            soup.decompose()
            self._last_search_content = content
            return True
        except Exception as e:
            log.error(f"search failed: {e}")
            self.last_error = f"Unexpected error during search: {e}"
            return False

    @staticmethod
    def _extract_first(container, selectors: List[str], attr: str = 'text') -> Optional[str]:
        for sel in selectors:
            try:
                el = container.select_one(sel)
                if el:
                    val = el.get_text(strip=True) if attr == 'text' else el.get(attr)
                    if val:
                        return val
            except Exception:
                continue
        return None

    @staticmethod
    def _extract_url(container, seen: set) -> Optional[str]:
        def clean_url(url: str) -> Optional[str]:
            if '/dp/' not in url:
                return None
            try:
                parsed = urllib.parse.urlparse(url if url.startswith('http') else 'https://www.amazon.in' + url)
                path_parts = parsed.path.split('/')
                if 'dp' in path_parts:
                    dp_idx = path_parts.index('dp')
                    if dp_idx + 1 < len(path_parts):
                        asin = path_parts[dp_idx + 1]
                        clean = f"https://www.amazon.in/dp/{asin}"
                        return clean if clean not in seen else None
            except Exception:
                pass
            return None

        for sel in ["h2 a[href*='/dp/']", "a[href*='/dp/']", "h2 a", ".s-link-style"]:
            try:
                for el in container.select(sel):
                    href = el.get('href')
                    if not href:
                        continue
                    if 'sspa/click' in href and 'url=' in href:
                        qs = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
                        actual = urllib.parse.unquote(qs.get('url', [''])[0])
                        clean = clean_url(actual)
                        if clean:
                            seen.add(clean)
                            return clean
                    else:
                        clean = clean_url(href)
                        if clean:
                            seen.add(clean)
                            return clean
            except Exception:
                continue
        return None

    def extract_product_info(self, max_products: int = None) -> List[Dict]:
        if max_products is None:
            max_products = self.config.MAX_PRODUCTS_TO_ANALYZE

        results, seen = [], set()
        try:
            content = getattr(self, '_last_search_content', None)
            if not content:
                log.error("no cached search content")
                return results

            soup = BeautifulSoup(content, 'lxml')
            for container in soup.find_all('div', {'data-component-type': 's-search-result'}):
                if len(results) >= max_products:
                    break
                info = {'url': None, 'title': None, 'price': None, 'rating': None}
                info['title'] = self._extract_first(container, [
                    "h2 a span", "h2 span", ".s-size-mini .s-color-base",
                    "[data-cy='title-recipe-title'] span", "h2"
                ])
                info['price'] = self._extract_first(container, [
                    ".a-price-whole", ".a-price .a-offscreen",
                    ".a-price-range .a-offscreen", "[data-cy='price-recipe'] .a-offscreen"
                ])
                rating = self._extract_first(container, [
                    ".a-icon-alt", "[data-cy='title-recipe-title'] .a-icon-alt",
                    ".a-icon-star-small .a-icon-alt"
                ], attr='textContent')
                if rating and 'out of' in rating:
                    info['rating'] = rating
                info['url'] = self._extract_url(container, seen)
                if info['title'] or info['url']:
                    results.append(info)

            soup.decompose()
            del self._last_search_content
            log.info(f"extracted {len(results)} products from search")
        except Exception as e:
            log.error(f"extraction error: {e}")

        return results

    async def get_product_details(self, url: str) -> Dict:
        soup = None
        try:
            content = await self._fetch_cached_or_new(url)
            if not content:
                return {'url': url, 'error': 'Failed to fetch product page'}

            soup = BeautifulSoup(content, 'lxml')
            data = {
                'url': url,
                'title': '',
                'description': '',
                'price': '',
                'rating': '',
                'return_policy': '',
                'availability': '',
                'non_returnable_badge': False,
                'service_replacement_badge': False,
                'replacement_badge': False
            }

            try:
                data['title'] = soup.find(id="productTitle").get_text(strip=True)
            except Exception:
                pass

            try:
                price_elem = soup.select_one(".a-price-whole, .a-price .a-offscreen")
                if price_elem:
                    data['price'] = price_elem.get_text(strip=True)
            except Exception:
                pass

            try:
                rating_elem = soup.select_one(".a-icon-alt")
                if rating_elem:
                    data['rating'] = rating_elem.get('textContent', '').strip()
            except Exception:
                pass

            try:
                desc_elems = soup.select("#feature-bullets ul li span, #productDescription p")
                data['description'] = ' '.join(e.get_text(strip=True) for e in desc_elems if e.get_text(strip=True))
            except Exception:
                pass

            try:
                policy_elems = soup.find_all(string=lambda s: s and any(k in s.lower() for k in ['return', 'exchange']))
                data['return_policy'] = ' '.join(e.get_text(strip=True) for e in policy_elems if e.get_text(strip=True))
            except Exception:
                pass

            try:
                avail_elem = soup.select_one("#availability span")
                if avail_elem:
                    data['availability'] = avail_elem.get_text(strip=True)
            except Exception:
                pass

            data['non_returnable_badge'] = self._check_badge_in_html(soup, "non-returnable", "non returnable", "nonreturnable")
            data['service_replacement_badge'] = self._check_badge_in_html(soup, "service centre replacement", "service center replacement", "days service centre replacement", "days service center replacement")
            data['replacement_badge'] = self._check_badge_in_html(soup, "replacement")

            for label, key in [("Non-Returnable", 'non_returnable_badge'), ("Service Centre Replacement", 'service_replacement_badge'), ("Replacement", 'replacement_badge')]:
                if data[key]:
                    data['return_policy'] += f' {label} badge detected.'

            return data
        except Exception as e:
            log.warning(f"failed to get details for {url[:60]}: {e}")
            return {'url': url, 'error': str(e)}
        finally:
            if soup is not None:
                soup.decompose()

    def _check_badge_in_html(self, soup, *text_values: str) -> bool:
        if not text_values:
            return False

        for value in text_values:
            value_lower = value.lower()

            for elem in soup.find_all(string=lambda s: s and value_lower in (s.lower() if isinstance(s, str) else '')):
                if elem:
                    return True

            for attr_val in ['aria-label', 'alt', 'title', 'data-a-badge-label']:
                for elem in soup.find_all(attrs={attr_val: lambda x: x and value_lower in x.lower()}):
                    if elem:
                        return True

            for elem in soup.find_all(['span', 'div', 'img'], class_=lambda x: x and 'badge' in (x.lower() if isinstance(x, str) else '')):
                if elem and value_lower in (elem.get_text().lower() if elem.get_text() else ''):
                    return True

        return False

    @staticmethod
    def has_non_returnable_keywords(data: Dict) -> bool:
        text = f"{data.get('title','')} {data.get('description','')} {data.get('return_policy','')}".lower()
        return any(k in text for k in [
            'non-returnable', 'non returnable', 'no returns', 'final sale',
            'cannot be returned', 'non-refundable', 'exchange only', 'defective'
        ])

    async def analyze_products(self, products: List[Dict]) -> List[Dict]:
        hits = []
        log.info(f"analyzing {len(products)} products concurrently")

        products_with_urls = [p for p in products if p.get('url')]
        tasks = [self.get_product_details(p['url']) for p in products_with_urls]

        details_list = await asyncio.gather(*tasks, return_exceptions=True)

        for i, info in enumerate(products):
            data = {
                'url': info.get('url'),
                'title': info.get('title', 'Unknown'),
                'price': info.get('price', 'N/A'),
                'rating': info.get('rating', 'N/A'),
                'description': '',
                'return_policy': '',
                'availability': ''
            }

            if info.get('url'):
                url_index = next((idx for idx, p in enumerate(products_with_urls) if p['url'] == info['url']), None)
                if url_index is not None and url_index < len(details_list) and isinstance(details_list[url_index], dict):
                    d = details_list[url_index]
                    if 'error' not in d:
                        data.update(d)

            has_replacement = data.get('service_replacement_badge')
            text = f"{data.get('title','')} {data.get('description','')} {data.get('return_policy','')}".lower()
            is_nr = (data.get('non_returnable_badge') or 'non-returnable' in text or 'non returnable' in text) and not has_replacement
            data['is_non_returnable'] = is_nr
            if is_nr:
                hits.append(data)
            log.debug(f"[{i+1}/{len(products)}] {data['title'][:60]} -> {'NR' if is_nr else 'RET'}")

        log.info(f"found {len(hits)} non-returnable products")
        return hits

    def save_results(self, products: List[Dict], term: str) -> Optional[str]:
        try:
            import os
            os.makedirs(self.config.OUTPUT_DIR, exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.config.OUTPUT_DIR,
                                f"{self.config.OUTPUT_FILE_PREFIX}_{term.replace(' ', '_')}_{ts}.txt")
            with open(path, 'w', encoding='utf-8') as f:
                f.write(f"Search: {term}\nDate: {datetime.now():%Y-%m-%d %H:%M:%S}\nFound: {len(products)}\n" + "=" * 80 + "\n\n")
                for i, p in enumerate(products, 1):
                    f.write(f"{i}. {p.get('title','Unknown')}\n   URL: {p.get('url','N/A')}\n   Price: {p.get('price','N/A')}\n   Rating: {p.get('rating','N/A')}\n")
                    desc = p.get('description', '')
                    f.write(f"   Description: {desc[:200] + '...' if desc else 'N/A'}\n" + "-" * 80 + "\n\n")
            log.info(f"results saved to {path}")
            return path
        except Exception as e:
            log.error(f"failed to save results: {e}")
            return None

    async def close(self):
        if self.session and not self.session.closed:
            await self.session.close()
        self._cache.clear()
        if hasattr(self, '_last_search_content'):
            del self._last_search_content
