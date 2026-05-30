import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    BROWSER_TIMEOUT: int = int(os.getenv('BROWSER_TIMEOUT', '30'))
    MAX_PRODUCTS_TO_ANALYZE: int = int(os.getenv('MAX_PRODUCTS_TO_ANALYZE', '120'))
    AMAZON_BASE_URL: str = os.getenv('AMAZON_BASE_URL', 'https://www.amazon.in')
    OUTPUT_DIR: str = os.getenv('OUTPUT_DIR', 'results')
    OUTPUT_FILE_PREFIX: str = os.getenv('OUTPUT_FILE_PREFIX', 'non_returnable_products')
    REQUEST_CONCURRENCY: int = int(os.getenv('REQUEST_CONCURRENCY', '5'))
    CACHE_TTL_MINUTES: int = int(os.getenv('CACHE_TTL_MINUTES', '60'))
    REQUEST_DELAY: float = float(os.getenv('REQUEST_DELAY', '0.3'))
