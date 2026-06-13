import json
import os
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from pathlib import Path

log = logging.getLogger("amz_nrt.cache")


class ProductCache:
    MAX_CACHE_ENTRIES = 100

    def __init__(self, cache_dir: str = "product_cache"):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(exist_ok=True)
        self.index_file = self.cache_dir / "index.json"
        self.ttl_hours = 24
        self._load_index()

    def _load_index(self):
        if self.index_file.exists():
            try:
                with open(self.index_file, 'r', encoding='utf-8') as f:
                    self.index = json.load(f)
                self._cleanup_old_entries()
                log.info(f"loaded cache index with {len(self.index)} searches")
            except Exception as e:
                log.warning(f"failed to load index: {e}")
                self.index = {}
        else:
            self.index = {}

    def _cleanup_old_entries(self):
        now = datetime.now()
        expired_keys = []

        for key, entry in self.index.items():
            try:
                timestamp = datetime.fromisoformat(entry['timestamp'])
                if now - timestamp > timedelta(hours=self.ttl_hours):
                    expired_keys.append(key)
                    cache_file = Path(entry.get('file', ''))
                    if cache_file.exists():
                        cache_file.unlink()
            except Exception:
                expired_keys.append(key)

        for key in expired_keys:
            del self.index[key]

        if expired_keys:
            log.info(f"cleaned up {len(expired_keys)} expired cache entries")

        if len(self.index) > self.MAX_CACHE_ENTRIES:
            sorted_entries = sorted(
                self.index.items(),
                key=lambda x: datetime.fromisoformat(x[1]['timestamp'])
            )
            to_remove = len(self.index) - self.MAX_CACHE_ENTRIES
            for key, entry in sorted_entries[:to_remove]:
                cache_file = Path(entry.get('file', ''))
                if cache_file.exists():
                    cache_file.unlink()
                del self.index[key]
            log.info(f"evicted {to_remove} oldest cache entries to maintain size limit")

    def _save_index(self):
        try:
            with open(self.index_file, 'w', encoding='utf-8') as f:
                json.dump(self.index, f, indent=2)
        except Exception as e:
            log.error(f"failed to save index: {e}")

    def _get_search_key(self, term: str) -> str:
        return term.lower().strip().replace(' ', '_')

    def _get_cache_file(self, term: str) -> Path:
        key = self._get_search_key(term)
        return self.cache_dir / f"{key}.json"

    def save_search_results(self, term: str, products: List[Dict], metadata: Dict = None) -> bool:
        try:
            key = self._get_search_key(term)
            cache_file = self._get_cache_file(term)

            data = {
                'term': term,
                'timestamp': datetime.now().isoformat(),
                'total_products': len(products),
                'products': products,
                'metadata': metadata or {}
            }

            with open(cache_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)

            self.index[key] = {
                'term': term,
                'timestamp': datetime.now().isoformat(),
                'file': str(cache_file),
                'product_count': len(products)
            }

            if len(self.index) > self.MAX_CACHE_ENTRIES:
                self._cleanup_old_entries()

            self._save_index()

            log.info(f"cached {len(products)} products for '{term}'")
            return True
        except Exception as e:
            log.error(f"failed to save search results: {e}")
            return False

    def get_search_results(self, term: str) -> Optional[Dict]:
        try:
            cache_file = self._get_cache_file(term)

            with open(cache_file, 'r', encoding='utf-8') as f:
                data = json.load(f)

            timestamp = datetime.fromisoformat(data['timestamp'])
            if datetime.now() - timestamp > timedelta(hours=self.ttl_hours):
                log.info(f"cache expired for '{term}'")
                cache_file.unlink()
                return None

            log.info(f"cache hit for '{term}': {len(data['products'])} products")
            return data
        except FileNotFoundError:
            return None
        except Exception as e:
            log.warning(f"failed to load cache for '{term}': {e}")
            return None

    def add_products_to_search(self, term: str, new_products: List[Dict]) -> bool:
        try:
            existing = self.get_search_results(term)
            if existing:
                existing_urls = {p.get('url') for p in existing['products']}
                new_products = [p for p in new_products if p.get('url') not in existing_urls]
                if new_products:
                    existing['products'].extend(new_products)
                    existing['total_products'] = len(existing['products'])
                    existing['timestamp'] = datetime.now().isoformat()
                    cache_file = self._get_cache_file(term)
                    with open(cache_file, 'w', encoding='utf-8') as f:
                        json.dump(existing, f, indent=2, ensure_ascii=False)
                    log.info(f"added {len(new_products)} new products to '{term}' cache")
                    return True
            return False
        except Exception as e:
            log.error(f"failed to add products: {e}")
            return False

    def search_products(self, query: str, limit: int = 100) -> List[Dict]:
        results = []
        try:
            query_lower = query.lower()
            for cache_file in self.cache_dir.glob("*.json"):
                if cache_file.name == "index.json":
                    continue
                try:
                    with open(cache_file, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    for product in data.get('products', []):
                        if query_lower in product.get('title', '').lower() or query_lower in product.get('url', '').lower():
                            results.append(product)
                            if len(results) >= limit:
                                return results
                except Exception:
                    continue
            log.info(f"found {len(results)} products matching '{query}'")
        except Exception as e:
            log.error(f"search error: {e}")
        return results

    def get_all_searches(self) -> List[Dict]:
        return list(self.index.values())

    def get_cache_stats(self) -> Dict:
        total_products = 0
        for cache_file in self.cache_dir.glob("*.json"):
            if cache_file.name == "index.json":
                continue
            try:
                with open(cache_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                total_products += len(data.get('products', []))
            except Exception:
                continue

        return {
            'total_searches': len(self.index),
            'total_products_cached': total_products,
            'cache_dir': str(self.cache_dir),
            'searches': self.get_all_searches()
        }

    def clear_cache(self, term: Optional[str] = None) -> bool:
        try:
            if term:
                cache_file = self._get_cache_file(term)
                if cache_file.exists():
                    cache_file.unlink()
                    key = self._get_search_key(term)
                    if key in self.index:
                        del self.index[key]
                    self._save_index()
                    log.info(f"cleared cache for '{term}'")
                    return True
            else:
                for cache_file in self.cache_dir.glob("*.json"):
                    if cache_file.name != "index.json":
                        cache_file.unlink()
                self.index = {}
                self._save_index()
                log.info("cleared all cache")
                return True
        except Exception as e:
            log.error(f"failed to clear cache: {e}")
        return False
