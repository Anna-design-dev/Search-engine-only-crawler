import asyncio
import time
import urllib.robotparser
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Dict, Optional
import logging
import aiohttp
from urllib.parse import urljoin, urlparse

from ..models.crawl_data import RobotsInfo
from ..utils.helpers import extract_domain


class PolitenessController:
    """Controls crawling politeness including robots.txt compliance and rate limiting."""
    
    def __init__(self, user_agent: str = "WebCrawler/1.0", 
                 default_delay: float = 1.0, respect_robots_txt: bool = True):
        self.user_agent = user_agent
        self.default_delay = default_delay
        self.respect_robots_txt = respect_robots_txt
        
        # Track last request time per domain for rate limiting
        self._last_request_times: Dict[str, float] = {}
        
        # Cache robots.txt info
        self._robots_cache: Dict[str, RobotsInfo] = {}
        self._robots_cache_duration = timedelta(hours=24)  # Cache for 24 hours
        
        # Lock for thread safety
        self._lock = asyncio.Lock()
        
        self.logger = logging.getLogger(__name__)
    
    async def can_crawl_url(self, url: str, session: aiohttp.ClientSession) -> bool:
        """Check if URL can be crawled according to robots.txt."""
        if not self.respect_robots_txt:
            return True
        
        domain = extract_domain(url)
        robots_info = await self._get_robots_info(domain, session)
        
        if robots_info is None:
            # If robots.txt couldn't be fetched, assume crawling is allowed
            return True
        
        # Check cache first
        if url in robots_info.is_allowed_cache:
            return robots_info.is_allowed_cache[url]
        
        # Parse robots.txt and check
        try:
            rp = urllib.robotparser.RobotFileParser()
            rp.set_url(f"https://{domain}/robots.txt")
            rp.feed(robots_info.content)
            
            is_allowed = rp.can_fetch(self.user_agent, url)
            
            # Cache the result
            robots_info.is_allowed_cache[url] = is_allowed
            
            return is_allowed
            
        except Exception as e:
            self.logger.warning(f"Error parsing robots.txt for {domain}: {e}")
            return True  # Default to allowing crawling if parsing fails
    
    async def get_crawl_delay(self, url: str, session: aiohttp.ClientSession) -> float:
        """Get the crawl delay for a domain from robots.txt or use default."""
        if not self.respect_robots_txt:
            return self.default_delay
        
        domain = extract_domain(url)
        robots_info = await self._get_robots_info(domain, session)
        
        if robots_info and robots_info.crawl_delay is not None:
            return max(robots_info.crawl_delay, self.default_delay)
        
        return self.default_delay
    
    async def wait_if_needed(self, url: str, session: aiohttp.ClientSession) -> None:
        """Wait if necessary to respect crawl delays."""
        async with self._lock:
            domain = extract_domain(url)
            current_time = time.time()
            
            # Get the required delay for this domain
            required_delay = await self.get_crawl_delay(url, session)
            
            # Check if we need to wait
            if domain in self._last_request_times:
                time_since_last = current_time - self._last_request_times[domain]
                if time_since_last < required_delay:
                    wait_time = required_delay - time_since_last
                    self.logger.debug(f"Waiting {wait_time:.2f}s for {domain}")
                    await asyncio.sleep(wait_time)
            
            # Update last request time
            self._last_request_times[domain] = time.time()
    
    async def _get_robots_info(self, domain: str, session: aiohttp.ClientSession) -> Optional[RobotsInfo]:
        """Fetch and cache robots.txt information for a domain."""
        # Check cache first
        if domain in self._robots_cache:
            robots_info = self._robots_cache[domain]
            # Check if cache is still valid
            if datetime.now() - robots_info.last_fetched < self._robots_cache_duration:
                return robots_info
        
        # Fetch robots.txt
        robots_url = f"https://{domain}/robots.txt"
        
        try:
            async with session.get(robots_url, timeout=aiohttp.ClientTimeout(total=10)) as response:
                if response.status == 200:
                    content = await response.text()
                    robots_info = RobotsInfo(
                        url=robots_url,
                        content=content,
                        last_fetched=datetime.now()
                    )
                    
                    # Parse crawl delay
                    robots_info.crawl_delay = self._extract_crawl_delay(content)
                    
                    # Cache the result
                    self._robots_cache[domain] = robots_info
                    
                    self.logger.debug(f"Fetched robots.txt for {domain}")
                    return robots_info
                else:
                    self.logger.debug(f"No robots.txt found for {domain} (status: {response.status})")
                    return None
                    
        except Exception as e:
            self.logger.warning(f"Failed to fetch robots.txt for {domain}: {e}")
            return None
    
    def _extract_crawl_delay(self, robots_content: str) -> Optional[float]:
        """Extract crawl delay from robots.txt content."""
        try:
            rp = urllib.robotparser.RobotFileParser()
            rp.feed(robots_content)
            
            # Try to get crawl delay for our user agent
            delay = rp.crawl_delay(self.user_agent)
            if delay is not None:
                return float(delay)
            
            # Try to get default crawl delay
            delay = rp.crawl_delay("*")
            if delay is not None:
                return float(delay)
                
        except Exception as e:
            self.logger.warning(f"Error extracting crawl delay: {e}")
        
        return None
    
    def get_domain_stats(self) -> Dict[str, Dict]:
        """Get statistics about domain crawling."""
        stats = {}
        current_time = time.time()
        
        for domain, last_time in self._last_request_times.items():
            time_since_last = current_time - last_time
            robots_info = self._robots_cache.get(domain)
            
            stats[domain] = {
                'last_crawled_ago': time_since_last,
                'has_robots_txt': robots_info is not None,
                'crawl_delay': robots_info.crawl_delay if robots_info else self.default_delay,
                'robots_cache_age': (datetime.now() - robots_info.last_fetched).total_seconds() 
                                   if robots_info else None
            }
        
        return stats
    
    def clear_cache(self) -> None:
        """Clear robots.txt cache."""
        self._robots_cache.clear()
        self.logger.info("Robots.txt cache cleared")
    
    def is_crawl_allowed_by_time(self, domain: str) -> bool:
        """Check if enough time has passed since last crawl for domain."""
        if domain not in self._last_request_times:
            return True
        
        current_time = time.time()
        time_since_last = current_time - self._last_request_times[domain]
        return time_since_last >= self.default_delay