"""Utility functions for the web crawler."""

from .helpers import (
    normalize_url, is_valid_url, extract_domain, resolve_relative_urls,
    url_hash, extract_text_from_html, is_binary_content, 
    should_crawl_url, setup_logging
)

__all__ = [
    'normalize_url',
    'is_valid_url', 
    'extract_domain',
    'resolve_relative_urls',
    'url_hash',
    'extract_text_from_html',
    'is_binary_content',
    'should_crawl_url',
    'setup_logging'
]