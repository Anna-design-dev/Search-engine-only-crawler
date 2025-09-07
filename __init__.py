"""
Web Crawler for Search Engine

A comprehensive web crawler system with the following components:
- Crawler Manager: Orchestrates crawling operations and resource allocation
- URL Queue System: Priority queues for URLs to be crawled (FIFO, priority-based)
- Fetcher Pool: Multiple worker threads/processes for parallel page fetching
- Content Parser: Extracts links, text, and metadata from fetched pages
- Politeness Controller: Enforces crawling delays and robots.txt compliance
- State Manager: Tracks crawl status, errors, and retry logic
- Content Filter: Filters unwanted content types and spam
"""

from .core.crawler_manager import CrawlerManager
from .models.crawl_data import CrawlConfig, URLPriority, CrawlResult
from .config import get_config, CONFIG_PRESETS

__version__ = '1.0.0'
__author__ = 'Web Crawler Team'

__all__ = [
    'CrawlerManager',
    'CrawlConfig', 
    'URLPriority',
    'CrawlResult',
    'get_config',
    'CONFIG_PRESETS'
]