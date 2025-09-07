"""
Configuration settings for the web crawler.
"""

from typing import Set, Optional
from .models.crawl_data import CrawlConfig


def create_default_config() -> CrawlConfig:
    """Create default crawler configuration."""
    return CrawlConfig(
        max_workers=10,
        max_depth=3,
        delay_between_requests=1.0,
        request_timeout=30,
        max_retries=3,
        user_agent="SearchEngineBot/1.0 (+http://example.com/bot)",
        respect_robots_txt=True,
        allowed_domains=None,  # None means all domains allowed
        blocked_domains=None,  # None means no domains blocked
        max_pages_per_domain=1000,
        content_size_limit=10 * 1024 * 1024  # 10MB
    )


def create_aggressive_config() -> CrawlConfig:
    """Create configuration for aggressive crawling."""
    return CrawlConfig(
        max_workers=20,
        max_depth=5,
        delay_between_requests=0.5,
        request_timeout=15,
        max_retries=2,
        user_agent="FastCrawler/1.0",
        respect_robots_txt=False,  # Aggressive mode ignores robots.txt
        allowed_domains=None,
        blocked_domains=None,
        max_pages_per_domain=5000,
        content_size_limit=5 * 1024 * 1024  # 5MB
    )


def create_polite_config() -> CrawlConfig:
    """Create configuration for polite/respectful crawling."""
    return CrawlConfig(
        max_workers=5,
        max_depth=2,
        delay_between_requests=2.0,
        request_timeout=60,
        max_retries=5,
        user_agent="PoliteCrawler/1.0 (+http://example.com/crawler-info)",
        respect_robots_txt=True,
        allowed_domains=None,
        blocked_domains={
            # Common social media and user-generated content sites
            'facebook.com', 'twitter.com', 'instagram.com', 'tiktok.com',
            'youtube.com', 'reddit.com', 'pinterest.com', 'linkedin.com',
            # URL shorteners
            'bit.ly', 'tinyurl.com', 'goo.gl', 't.co', 'ow.ly',
            # File hosting
            'dropbox.com', 'drive.google.com', 'onedrive.com',
        },
        max_pages_per_domain=500,
        content_size_limit=2 * 1024 * 1024  # 2MB
    )


def create_focused_config(allowed_domains: Set[str]) -> CrawlConfig:
    """Create configuration for focused crawling on specific domains."""
    return CrawlConfig(
        max_workers=15,
        max_depth=10,  # Can go deeper on focused domains
        delay_between_requests=0.8,
        request_timeout=45,
        max_retries=3,
        user_agent="FocusedCrawler/1.0",
        respect_robots_txt=True,
        allowed_domains=allowed_domains,
        blocked_domains=None,
        max_pages_per_domain=10000,  # Higher limit for focused crawling
        content_size_limit=15 * 1024 * 1024  # 15MB
    )


def create_news_config() -> CrawlConfig:
    """Create configuration optimized for news sites."""
    news_domains = {
        'bbc.com', 'cnn.com', 'reuters.com', 'ap.org', 'npr.org',
        'nytimes.com', 'washingtonpost.com', 'theguardian.com',
        'wsj.com', 'bloomberg.com', 'forbes.com'
    }
    
    return CrawlConfig(
        max_workers=12,
        max_depth=4,
        delay_between_requests=1.5,
        request_timeout=30,
        max_retries=3,
        user_agent="NewsCrawler/1.0 (+http://example.com/news-crawler)",
        respect_robots_txt=True,
        allowed_domains=news_domains,
        blocked_domains={
            # Block social and multimedia to focus on articles
            'facebook.com', 'twitter.com', 'youtube.com', 'instagram.com'
        },
        max_pages_per_domain=2000,
        content_size_limit=8 * 1024 * 1024  # 8MB
    )


def create_ecommerce_config() -> CrawlConfig:
    """Create configuration for e-commerce sites."""
    return CrawlConfig(
        max_workers=8,
        max_depth=6,  # Product pages can be nested deep
        delay_between_requests=1.2,
        request_timeout=45,
        max_retries=4,
        user_agent="EcommerceCrawler/1.0",
        respect_robots_txt=True,
        allowed_domains=None,
        blocked_domains={
            # Block review and social sites to focus on products
            'yelp.com', 'trustpilot.com', 'facebook.com', 'twitter.com'
        },
        max_pages_per_domain=3000,
        content_size_limit=12 * 1024 * 1024  # 12MB for product images/descriptions
    )


# Configuration presets mapping
CONFIG_PRESETS = {
    'default': create_default_config,
    'aggressive': create_aggressive_config,
    'polite': create_polite_config,
    'news': create_news_config,
    'ecommerce': create_ecommerce_config
}


def get_config(preset: str = 'default', **overrides) -> CrawlConfig:
    """
    Get configuration by preset name with optional overrides.
    
    Args:
        preset: Configuration preset name
        **overrides: Configuration parameters to override
    
    Returns:
        CrawlConfig: Configured crawler settings
    """
    if preset not in CONFIG_PRESETS:
        raise ValueError(f"Unknown preset: {preset}. Available: {list(CONFIG_PRESETS.keys())}")
    
    config = CONFIG_PRESETS[preset]()
    
    # Apply overrides
    for key, value in overrides.items():
        if hasattr(config, key):
            setattr(config, key, value)
        else:
            raise ValueError(f"Unknown configuration parameter: {key}")
    
    return config


# Common domain sets for convenience
SOCIAL_MEDIA_DOMAINS = {
    'facebook.com', 'twitter.com', 'instagram.com', 'linkedin.com',
    'tiktok.com', 'snapchat.com', 'pinterest.com', 'reddit.com',
    'tumblr.com', 'discord.com', 'telegram.org'
}

MEDIA_DOMAINS = {
    'youtube.com', 'vimeo.com', 'dailymotion.com', 'twitch.tv',
    'soundcloud.com', 'spotify.com', 'netflix.com', 'hulu.com'
}

TECH_NEWS_DOMAINS = {
    'techcrunch.com', 'arstechnica.com', 'theverge.com', 'wired.com',
    'engadget.com', 'gizmodo.com', 'cnet.com', 'zdnet.com',
    'techmeme.com', 'slashdot.org'
}

ACADEMIC_DOMAINS = {
    'arxiv.org', 'scholar.google.com', 'pubmed.ncbi.nlm.nih.gov',
    'ieee.org', 'acm.org', 'springer.com', 'elsevier.com',
    'nature.com', 'science.org'
}

ECOMMERCE_DOMAINS = {
    'amazon.com', 'ebay.com', 'etsy.com', 'shopify.com',
    'walmart.com', 'target.com', 'bestbuy.com', 'newegg.com',
    'alibaba.com', 'aliexpress.com'
}