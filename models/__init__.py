"""Data models for the web crawler."""

from .crawl_data import (
    URLItem, CrawlResult, CrawlConfig, CrawlStats, 
    URLPriority, CrawlStatus, RobotsInfo
)

__all__ = [
    'URLItem',
    'CrawlResult', 
    'CrawlConfig',
    'CrawlStats',
    'URLPriority',
    'CrawlStatus',
    'RobotsInfo'
]