import re
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse
import logging
from bs4 import BeautifulSoup, Comment

from ..models.crawl_data import CrawlResult
from ..utils.helpers import normalize_url, is_valid_url, extract_text_from_html


class ContentParser:
    """Parses HTML content to extract links, text, and metadata."""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def parse(self, crawl_result: CrawlResult) -> CrawlResult:
        """Parse crawl result and extract all relevant information."""
        if not crawl_result.is_html or not crawl_result.content:
            return crawl_result
        
        try:
            soup = BeautifulSoup(crawl_result.content, 'html.parser')
            
            # Extract links
            crawl_result.links = self._extract_links(soup, crawl_result.url)
            
            # Extract metadata
            crawl_result.metadata = self._extract_metadata(soup)
            
            self.logger.debug(f"Parsed {len(crawl_result.links)} links from {crawl_result.url}")
            
        except Exception as e:
            self.logger.error(f"Error parsing content from {crawl_result.url}: {e}")
        
        return crawl_result
    
    def _extract_links(self, soup: BeautifulSoup, base_url: str) -> List[str]:
        """Extract all valid links from HTML content."""
        links = []
        
        # Extract from <a> tags
        for tag in soup.find_all('a', href=True):
            href = tag['href'].strip()
            if href:
                absolute_url = urljoin(base_url, href)
                normalized_url = normalize_url(absolute_url)
                if is_valid_url(normalized_url) and normalized_url not in links:
                    links.append(normalized_url)
        
        # Extract from <link> tags (for discovery)
        for tag in soup.find_all('link', href=True):
            # Only include certain rel types
            rel = tag.get('rel', [])
            if isinstance(rel, str):
                rel = [rel]
            
            if any(r in ['alternate', 'canonical', 'next', 'prev'] for r in rel):
                href = tag['href'].strip()
                if href:
                    absolute_url = urljoin(base_url, href)
                    normalized_url = normalize_url(absolute_url)
                    if is_valid_url(normalized_url) and normalized_url not in links:
                        links.append(normalized_url)
        
        # Extract from <area> tags (image maps)
        for tag in soup.find_all('area', href=True):
            href = tag['href'].strip()
            if href:
                absolute_url = urljoin(base_url, href)
                normalized_url = normalize_url(absolute_url)
                if is_valid_url(normalized_url) and normalized_url not in links:
                    links.append(normalized_url)
        
        return links
    
    def _extract_metadata(self, soup: BeautifulSoup) -> Dict[str, str]:
        """Extract metadata from HTML content."""
        metadata = {}
        
        # Title
        title_tag = soup.find('title')
        if title_tag:
            metadata['title'] = title_tag.get_text().strip()
        
        # Meta description
        desc_tag = soup.find('meta', attrs={'name': 'description'})
        if desc_tag:
            metadata['description'] = desc_tag.get('content', '').strip()
        
        # Meta keywords
        keywords_tag = soup.find('meta', attrs={'name': 'keywords'})
        if keywords_tag:
            metadata['keywords'] = keywords_tag.get('content', '').strip()
        
        # Author
        author_tag = soup.find('meta', attrs={'name': 'author'})
        if author_tag:
            metadata['author'] = author_tag.get('content', '').strip()
        
        # Language
        html_tag = soup.find('html')
        if html_tag and html_tag.get('lang'):
            metadata['language'] = html_tag['lang']
        else:
            lang_tag = soup.find('meta', attrs={'http-equiv': 'content-language'})
            if lang_tag:
                metadata['language'] = lang_tag.get('content', '').strip()
        
        # Canonical URL
        canonical_tag = soup.find('link', attrs={'rel': 'canonical'})
        if canonical_tag:
            metadata['canonical'] = canonical_tag.get('href', '').strip()
        
        # Open Graph metadata
        og_metadata = self._extract_open_graph(soup)
        metadata.update(og_metadata)
        
        # Twitter Card metadata
        twitter_metadata = self._extract_twitter_cards(soup)
        metadata.update(twitter_metadata)
        
        # Extract headings structure
        headings = self._extract_headings(soup)
        if headings:
            metadata['headings'] = '; '.join(headings[:10])  # Limit to first 10 headings
        
        # Extract main content text (cleaned)
        main_text = self._extract_main_text(soup)
        if main_text:
            metadata['main_text'] = main_text[:500]  # First 500 characters
        
        # Page structure info
        metadata['link_count'] = str(len(soup.find_all('a', href=True)))
        metadata['image_count'] = str(len(soup.find_all('img')))
        metadata['form_count'] = str(len(soup.find_all('form')))
        
        return metadata
    
    def _extract_open_graph(self, soup: BeautifulSoup) -> Dict[str, str]:
        """Extract Open Graph metadata."""
        og_data = {}
        
        og_tags = soup.find_all('meta', property=re.compile(r'^og:'))
        for tag in og_tags:
            property_name = tag.get('property', '')
            content = tag.get('content', '').strip()
            if property_name and content:
                # Remove 'og:' prefix and use as key
                key = f"og_{property_name[3:]}"
                og_data[key] = content
        
        return og_data
    
    def _extract_twitter_cards(self, soup: BeautifulSoup) -> Dict[str, str]:
        """Extract Twitter Card metadata."""
        twitter_data = {}
        
        twitter_tags = soup.find_all('meta', name=re.compile(r'^twitter:'))
        for tag in twitter_tags:
            name = tag.get('name', '')
            content = tag.get('content', '').strip()
            if name and content:
                # Remove 'twitter:' prefix and use as key
                key = f"twitter_{name[8:]}"
                twitter_data[key] = content
        
        return twitter_data
    
    def _extract_headings(self, soup: BeautifulSoup) -> List[str]:
        """Extract heading text from h1-h6 tags."""
        headings = []
        
        for level in range(1, 7):  # h1 through h6
            for heading in soup.find_all(f'h{level}'):
                text = heading.get_text().strip()
                if text and len(text) <= 200:  # Reasonable heading length
                    headings.append(f"H{level}: {text}")
        
        return headings
    
    def _extract_main_text(self, soup: BeautifulSoup) -> str:
        """Extract main content text, filtering out navigation, ads, etc."""
        # Remove unwanted elements
        for element in soup(['script', 'style', 'nav', 'footer', 'header', 'aside']):
            element.decompose()
        
        # Remove comments
        for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
            comment.extract()
        
        # Try to find main content areas
        main_selectors = [
            'main', 'article', '[role="main"]', '.content', '.main-content',
            '.post-content', '.entry-content', '.article-content'
        ]
        
        main_content = None
        for selector in main_selectors:
            main_content = soup.select_one(selector)
            if main_content:
                break
        
        # If no main content found, use body
        if not main_content:
            main_content = soup.find('body') or soup
        
        # Extract text
        text = main_content.get_text(separator=' ', strip=True)
        
        # Clean up whitespace
        text = re.sub(r'\s+', ' ', text).strip()
        
        return text
    
    def extract_emails(self, content: str) -> List[str]:
        """Extract email addresses from content."""
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        emails = re.findall(email_pattern, content)
        return list(set(emails))  # Remove duplicates
    
    def extract_phone_numbers(self, content: str) -> List[str]:
        """Extract phone numbers from content."""
        # Simple phone number patterns
        phone_patterns = [
            r'\b\d{3}-\d{3}-\d{4}\b',  # 123-456-7890
            r'\b\(\d{3}\)\s*\d{3}-\d{4}\b',  # (123) 456-7890
            r'\b\d{3}\.\d{3}\.\d{4}\b',  # 123.456.7890
            r'\b\d{10}\b',  # 1234567890
        ]
        
        phones = []
        for pattern in phone_patterns:
            phones.extend(re.findall(pattern, content))
        
        return list(set(phones))  # Remove duplicates
    
    def get_content_quality_score(self, crawl_result: CrawlResult) -> float:
        """Calculate a quality score for the content (0-1)."""
        if not crawl_result.is_html or not crawl_result.content:
            return 0.0
        
        score = 0.0
        
        # Base score for having content
        score += 0.1
        
        # Title bonus
        if crawl_result.metadata.get('title'):
            score += 0.2
        
        # Description bonus
        if crawl_result.metadata.get('description'):
            score += 0.1
        
        # Content length bonus
        content_length = len(crawl_result.content)
        if content_length > 500:
            score += 0.1
        if content_length > 2000:
            score += 0.1
        
        # Links bonus (but not too many)
        link_count = len(crawl_result.links)
        if 5 <= link_count <= 50:
            score += 0.1
        elif link_count > 50:
            score -= 0.1  # Penalty for too many links
        
        # Headings bonus
        if crawl_result.metadata.get('headings'):
            score += 0.1
        
        # Language detection bonus
        if crawl_result.metadata.get('language'):
            score += 0.05
        
        # Main text bonus
        main_text = crawl_result.metadata.get('main_text', '')
        if len(main_text) > 200:
            score += 0.15
        
        return min(score, 1.0)  # Cap at 1.0