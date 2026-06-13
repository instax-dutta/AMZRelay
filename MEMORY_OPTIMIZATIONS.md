# Memory Leak Fixes - AmzRelay Discord Bot

## Issues Identified and Fixed

### 1. Unbounded HTML Cache in AmazonScraper
**Problem**: The `_cache` dictionary stored HTML content indefinitely with no size limit, causing RAM to grow continuously.

**Fix**: 
- Changed from `Dict` to `OrderedDict` for LRU behavior
- Added `MAX_CACHE_SIZE = 50` limit
- Implemented `_cache_set()` method that evicts oldest entries when limit exceeded
- Added `move_to_end()` on cache hits to maintain LRU ordering
- Added `_evict_expired_cache()` to remove TTL-expired entries

**Files**: `amazon_scraper.py:34-36, 42-68`

### 2. Persistent Search Content Storage
**Problem**: `_last_search_content` stored entire HTML search pages in memory without cleanup.

**Fix**:
- Added explicit deletion of `_last_search_content` after `extract_product_info()` completes
- Added cleanup in `close()` method

**Files**: `amazon_scraper.py:178, 349`

### 3. BeautifulSoup Memory Retention
**Problem**: BeautifulSoup objects hold large parsed HTML trees in memory. Without explicit cleanup, they persist.

**Fix**:
- Added `soup.decompose()` calls after parsing in `search_amazon()`
- Added `soup.decompose()` after extraction in `extract_product_info()`
- Added `finally` block with `soup.decompose()` in `get_product_details()`

**Files**: `amazon_scraper.py:84, 178, 253`

### 4. Unbounded ProductCache Index
**Problem**: The `ProductCache.index` dictionary grew indefinitely as more searches were cached.

**Fix**:
- Added `MAX_CACHE_ENTRIES = 100` limit
- Implemented `_cleanup_old_entries()` that:
  - Removes expired entries based on TTL
  - Evicts oldest entries when size exceeds limit
  - Deletes corresponding cache files from disk
- Automatic cleanup on load and after new entries

**Files**: `product_cache.py:12, 19-56, 67`

### 5. Service-Level Scraper Instance Reuse
**Problem**: Global `service` instance in `search.py` accumulated state across all searches.

**Fix**:
- Removed global `service = AmazonScraperService()` 
- Create fresh `AmazonScraperService()` instance per search command
- Added explicit cleanup with `del service` and `gc.collect()` in finally block

**Files**: `cogs/search.py:9, 27, 99-102`

### 6. Session Cleanup Enhancement
**Problem**: The scraper's `close()` method only closed the aiohttp session, not the cache.

**Fix**:
- Enhanced `close()` to clear the `_cache` dictionary
- Remove `_last_search_content` if it exists

**Files**: `amazon_scraper.py:346-349`

## Memory Usage Improvements

**Before**:
- Unbounded cache growth
- HTML content accumulated indefinitely
- BeautifulSoup trees retained in memory
- Service instances never released

**After**:
- LRU cache with 50-entry limit
- Automatic eviction of expired entries
- Explicit cleanup of parsed HTML trees
- Fresh service instances per request
- Periodic cache maintenance

## Testing Recommendations

1. Monitor RAM usage over multiple search operations
2. Verify cache size stays under limits
3. Check that old cache files are deleted from disk
4. Ensure no memory growth after repeated searches
5. Test with high-volume concurrent searches

## Configuration

Adjust these constants if needed:
- `AmazonScraper.MAX_CACHE_SIZE = 50` (HTML cache entries)
- `ProductCache.MAX_CACHE_ENTRIES = 100` (search result cache)
- `ProductCache.ttl_hours = 24` (cache expiration time)
