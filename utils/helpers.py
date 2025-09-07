import hashlib
import re
from urllib.parse import urljoin, urlparse, urlunparse
from typing import List, Set, Optional
import logging


def normalize_url(url: str) -> str:
    """Normalize URL by removing fragments and unnecessary parameters."""
    parsed = urlparse(url)
    # Remove fragment
    normalized = urlunparse((
        parsed.scheme.lower(),
        parsed.netloc.lower(),
        parsed.path,
        parsed.params,
        parsed.query,
        ''  # Remove fragment
    ))
    
    # Remove trailing slash for consistency
    if normalized.endswith('/') and len(normalized) > 1:
        normalized = normalized[:-1]
    
    return normalized


def is_valid_url(url: str) -> bool:
    """Check if URL is valid and crawlable."""
    try:
        parsed = urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            return False
        if parsed.scheme not in ('http', 'https'):
            return False
        return True
    except Exception:
        return False


def extract_domain(url: str) -> str:
    """Extract domain from URL."""
    return urlparse(url).netloc.lower()


def resolve_relative_urls(base_url: str, urls: List[str]) -> List[str]:
    """Convert relative URLs to absolute URLs."""
    resolved = []
    for url in urls:
        try:
            absolute_url = urljoin(base_url, url)
            if is_valid_url(absolute_url):
                resolved.append(normalize_url(absolute_url))
        except Exception as e:
            logging.warning(f"Failed to resolve URL {url}: {e}")
    return resolved


def url_hash(url: str) -> str:
    """Generate hash for URL to use as unique identifier."""
    return hashlib.md5(url.encode('utf-8')).hexdigest()


def extract_text_from_html(html_content: str) -> str:
    """Extract clean text from HTML content."""
    # Remove script and style elements
    clean_html = re.sub(r'<script[^>]*>.*?</script>', '', html_content, flags=re.DOTALL | re.IGNORECASE)
    clean_html = re.sub(r'<style[^>]*>.*?</style>', '', clean_html, flags=re.DOTALL | re.IGNORECASE)
    
    # Remove HTML tags
    text = re.sub(r'<[^>]+>', '', clean_html)
    
    # Clean up whitespace
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


def is_binary_content(content_type: str) -> bool:
    """Check if content type represents binary data."""
    binary_types = [
        'image/', 'video/', 'audio/', 'application/pdf',
        'application/zip', 'application/octet-stream',
        'application/x-', 'font/'
    ]
    content_type_lower = content_type.lower()
    return any(binary_type in content_type_lower for binary_type in binary_types)


def should_crawl_url(url: str, allowed_domains: Optional[Set[str]] = None, 
                    blocked_domains: Optional[Set[str]] = None) -> bool:
    """Determine if URL should be crawled based on domain rules."""
    domain = extract_domain(url)
    
    if blocked_domains and domain in blocked_domains:
        return False
    
    if allowed_domains and domain not in allowed_domains:
        return False
    
    return True


def setup_logging(level: str = "INFO") -> None:
    """Setup logging configuration for the crawler."""
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )