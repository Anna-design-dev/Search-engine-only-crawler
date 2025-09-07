import re
from typing import List, Set, Dict, Optional
from urllib.parse import urlparse
import logging

from ..models.crawl_data import CrawlResult, URLItem
from ..utils.helpers import extract_domain


class ContentFilter:
    """Filters unwanted content types, spam, and low-quality pages."""
    
    def __init__(self):
        # Blocked file extensions
        self.blocked_extensions = {
            # Images
            '.jpg', '.jpeg', '.png', '.gif', '.bmp', '.svg', '.webp', '.ico',
            # Documents
            '.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx',
            # Archives
            '.zip', '.rar', '.tar', '.gz', '.7z',
            # Media
            '.mp3', '.mp4', '.avi', '.mov', '.wmv', '.flv', '.webm',
            # Executables
            '.exe', '.msi', '.dmg', '.deb', '.rpm',
            # Other
            '.css', '.js', '.xml', '.json', '.txt'
        }
        
        # Spam keywords (common in spam URLs and content)
        self.spam_keywords = {
            'casino', 'poker', 'gambling', 'viagra', 'cialis', 'pharmacy',
            'payday', 'loan', 'mortgage', 'insurance', 'dating',
            'adult', 'xxx', 'porn', 'sex', 'escort',
            'replica', 'fake', 'counterfeit', 'cheap',
            'get-rich', 'make-money', 'work-from-home',
            'weight-loss', 'diet-pill', 'supplement'
        }
        
        # Low-quality URL patterns
        self.low_quality_patterns = [
            r'\/\d{4}\/\d{2}\/\d{2}\/',  # Date-based URLs (often blog archives)
            r'\/tag\/', r'\/tags\/',     # Tag pages
            r'\/category\/', r'\/cat\/',  # Category pages
            r'\/author\/', r'\/user\/',   # Author/user pages
            r'\/search\?', r'\/\?search=',  # Search results
            r'\/feed\/', r'\/rss\/', r'\.rss$',  # RSS feeds
            r'\/print\/', r'\/printer\/',  # Print versions
            r'\/mobile\/', r'\/m\.',      # Mobile versions
            r'\/login\/', r'\/signin\/', r'\/register\/',  # Login/register pages
            r'\/404', r'\/error',         # Error pages
        ]
        
        # Blocked domains (common spam/low-quality domains)
        self.blocked_domains = {
            'bit.ly', 'tinyurl.com', 'goo.gl', 't.co',  # URL shorteners
            'facebook.com', 'twitter.com', 'linkedin.com',  # Social media
            'youtube.com', 'vimeo.com',  # Video sites
            'pinterest.com', 'instagram.com',  # Social media
        }
        
        self.logger = logging.getLogger(__name__)
    
    def should_crawl_url(self, url_item: URLItem) -> bool:
        """Determine if URL should be crawled based on various filters."""
        url = url_item.url.lower()
        
        # Check file extension
        if self._has_blocked_extension(url):
            self.logger.debug(f"Blocked by extension: {url_item.url}")
            return False
        
        # Check domain blocklist
        domain = extract_domain(url_item.url)
        if domain in self.blocked_domains:
            self.logger.debug(f"Blocked domain: {domain}")
            return False
        
        # Check spam keywords in URL
        if self._contains_spam_keywords(url):
            self.logger.debug(f"Spam keywords in URL: {url_item.url}")
            return False
        
        # Check low-quality URL patterns
        if self._matches_low_quality_patterns(url):
            self.logger.debug(f"Low-quality URL pattern: {url_item.url}")
            return False
        
        # Check URL depth (avoid going too deep)
        if url_item.depth > 5:  # Configurable depth limit
            self.logger.debug(f"URL too deep: {url_item.url} (depth: {url_item.depth})")
            return False
        
        # Check URL length (very long URLs are often spam)
        if len(url_item.url) > 200:
            self.logger.debug(f"URL too long: {url_item.url}")
            return False
        
        return True
    
    def should_process_content(self, crawl_result: CrawlResult) -> bool:
        """Determine if crawled content should be processed/indexed."""
        # Check HTTP status
        if not crawl_result.is_successful:
            self.logger.debug(f"Failed HTTP status: {crawl_result.status_code}")
            return False
        
        # Check content type
        if not crawl_result.is_html:
            self.logger.debug(f"Non-HTML content: {crawl_result.content_type}")
            return False
        
        # Check content size (too small or too large)
        content_length = len(crawl_result.content)
        if content_length < 100:  # Too small
            self.logger.debug(f"Content too small: {content_length} chars")
            return False
        
        if content_length > 1_000_000:  # Too large (1MB)
            self.logger.debug(f"Content too large: {content_length} chars")
            return False
        
        # Check for spam content
        if self._is_spam_content(crawl_result):
            self.logger.debug(f"Spam content detected: {crawl_result.url}")
            return False
        
        # Check content quality
        if self._is_low_quality_content(crawl_result):
            self.logger.debug(f"Low-quality content: {crawl_result.url}")
            return False
        
        return True
    
    def _has_blocked_extension(self, url: str) -> bool:
        """Check if URL has a blocked file extension."""
        parsed = urlparse(url)
        path = parsed.path.lower()
        
        for ext in self.blocked_extensions:
            if path.endswith(ext):
                return True
        
        return False
    
    def _contains_spam_keywords(self, url: str) -> bool:
        """Check if URL contains spam keywords."""
        url_lower = url.lower()
        
        for keyword in self.spam_keywords:
            if keyword in url_lower:
                return True
        
        return False
    
    def _matches_low_quality_patterns(self, url: str) -> bool:
        """Check if URL matches low-quality patterns."""
        for pattern in self.low_quality_patterns:
            if re.search(pattern, url, re.IGNORECASE):
                return True
        
        return False
    
    def _is_spam_content(self, crawl_result: CrawlResult) -> bool:
        """Detect if content is spam based on various signals."""
        content = crawl_result.content.lower()
        metadata = crawl_result.metadata
        
        # Check for spam keywords in content
        spam_keyword_count = sum(1 for keyword in self.spam_keywords if keyword in content)
        if spam_keyword_count > 3:  # More than 3 spam keywords
            return True
        
        # Check title for spam patterns
        title = metadata.get('title', '').lower()
        if any(keyword in title for keyword in self.spam_keywords):
            return True
        
        # Check for excessive capitalization in title
        if title and title.isupper() and len(title) > 10:
            return True
        
        # Check for excessive exclamation marks or dollar signs
        if content.count('!') > 20 or content.count('$') > 10:
            return True
        
        # Check link-to-content ratio (spam pages often have many links, little content)
        link_count = len(crawl_result.links)
        content_words = len(content.split())
        if content_words > 0 and link_count / content_words > 0.1:  # More than 10% links
            return True
        
        return False
    
    def _is_low_quality_content(self, crawl_result: CrawlResult) -> bool:
        """Detect low-quality content."""
        content = crawl_result.content
        metadata = crawl_result.metadata
        
        # Check if page has very little text content
        main_text = metadata.get('main_text', '')
        if len(main_text.split()) < 50:  # Less than 50 words
            return True
        
        # Check if title is missing or very short
        title = metadata.get('title', '')
        if not title or len(title) < 10:
            return True
        
        # Check for duplicate/repetitive content
        words = content.lower().split()
        if len(words) > 100:
            unique_words = set(words)
            if len(unique_words) / len(words) < 0.3:  # Less than 30% unique words
                return True
        
        # Check for excessive navigation/boilerplate content
        link_count = int(metadata.get('link_count', '0'))
        if link_count > 100:  # Too many links suggests navigation-heavy page
            return True
        
        # Check for missing description
        description = metadata.get('description', '')
        if not description:
            return True
        
        return False
    
    def get_content_category(self, crawl_result: CrawlResult) -> str:
        """Categorize content based on patterns and keywords."""
        content = crawl_result.content.lower()
        title = crawl_result.metadata.get('title', '').lower()
        url = crawl_result.url.lower()
        
        categories = {
            'news': ['news', 'article', 'breaking', 'report', 'story'],
            'blog': ['blog', 'post', 'diary', 'journal', 'thoughts'],
            'ecommerce': ['shop', 'buy', 'price', 'cart', 'product', 'store'],
            'forum': ['forum', 'discussion', 'thread', 'reply', 'post'],
            'documentation': ['docs', 'manual', 'guide', 'tutorial', 'how-to'],
            'social': ['profile', 'timeline', 'friends', 'follow', 'share'],
            'academic': ['research', 'paper', 'study', 'university', 'journal'],
            'corporate': ['about', 'company', 'business', 'services', 'contact'],
        }
        
        for category, keywords in categories.items():
            score = 0
            for keyword in keywords:
                if keyword in title:
                    score += 3
                if keyword in url:
                    score += 2
                if keyword in content:
                    score += 1
            
            if score >= 3:
                return category
        
        return 'general'
    
    def add_blocked_domain(self, domain: str) -> None:
        """Add a domain to the blocklist."""
        self.blocked_domains.add(domain.lower())
        self.logger.info(f"Added blocked domain: {domain}")
    
    def remove_blocked_domain(self, domain: str) -> None:
        """Remove a domain from the blocklist."""
        self.blocked_domains.discard(domain.lower())
        self.logger.info(f"Removed blocked domain: {domain}")
    
    def add_spam_keyword(self, keyword: str) -> None:
        """Add a keyword to the spam list."""
        self.spam_keywords.add(keyword.lower())
        self.logger.info(f"Added spam keyword: {keyword}")
    
    def get_filter_stats(self) -> Dict[str, int]:
        """Get statistics about filtering rules."""
        return {
            'blocked_extensions': len(self.blocked_extensions),
            'blocked_domains': len(self.blocked_domains),
            'spam_keywords': len(self.spam_keywords),
            'low_quality_patterns': len(self.low_quality_patterns)
        }