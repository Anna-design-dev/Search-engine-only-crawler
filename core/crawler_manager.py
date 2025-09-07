import asyncio
import signal
import logging
from datetime import datetime
from typing import List, Optional, Callable, Set
from urllib.parse import urlparse

from ..models.crawl_data import CrawlConfig, URLPriority, CrawlResult, URLItem
from ..utils.helpers import normalize_url, extract_domain, should_crawl_url
from .url_queue import URLQueue
from .fetcher_pool import FetcherPool
from .content_parser import ContentParser
from .politeness_controller import PolitenessController
from .state_manager import StateManager
from .content_filter import ContentFilter


class CrawlerManager:
    """Main crawler manager that orchestrates all crawling operations."""
    
    def __init__(self, config: CrawlConfig):
        self.config = config
        self.is_running = False
        self.is_paused = False
        
        # Initialize components
        self.url_queue = URLQueue(max_urls_per_domain=config.max_pages_per_domain)
        self.politeness_controller = PolitenessController(
            user_agent=config.user_agent,
            default_delay=config.delay_between_requests,
            respect_robots_txt=config.respect_robots_txt
        )
        self.fetcher_pool = FetcherPool(config, self.politeness_controller)
        self.content_parser = ContentParser()
        self.state_manager = StateManager()
        self.content_filter = ContentFilter()
        
        # Set up callbacks
        self.fetcher_pool.set_callbacks(
            on_success=self._handle_crawl_success,
            on_error=self._handle_crawl_error,
            get_next_url=self._get_next_url
        )
        
        # Custom callback hooks
        self.on_page_crawled: Optional[Callable[[CrawlResult], None]] = None
        self.on_link_found: Optional[Callable[[str, str, int], None]] = None  # url, parent, depth
        self.on_error: Optional[Callable[[str, Exception], None]] = None
        
        self.logger = logging.getLogger(__name__)
        
        # Setup signal handlers for graceful shutdown
        self._setup_signal_handlers()
    
    def _setup_signal_handlers(self) -> None:
        """Setup signal handlers for graceful shutdown."""
        def signal_handler(sig, frame):
            self.logger.info(f"Received signal {sig}, stopping crawler...")
            asyncio.create_task(self.stop())
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
    
    def add_seed_urls(self, urls: List[str], priority: URLPriority = URLPriority.HIGH) -> int:
        """Add seed URLs to start crawling."""
        added_count = 0
        
        for url in urls:
            normalized_url = normalize_url(url)
            
            if not self._should_crawl_url(normalized_url):
                self.logger.debug(f"Seed URL filtered: {url}")
                continue
            
            if self.url_queue.add_url(normalized_url, priority=priority, depth=0):
                added_count += 1
                self.state_manager.update_stats(total_urls_discovered=self.state_manager.stats.total_urls_discovered + 1)
                self.logger.info(f"Added seed URL: {normalized_url}")
        
        return added_count
    
    async def start(self) -> None:
        """Start the crawler."""
        if self.is_running:
            self.logger.warning("Crawler is already running")
            return
        
        self.logger.info("Starting web crawler...")
        self.is_running = True
        
        # Update stats
        self.state_manager.update_stats(start_time=datetime.now())
        
        # Start fetcher pool
        await self.fetcher_pool.start()
        
        # Start monitoring task
        asyncio.create_task(self._monitor_progress())
        
        self.logger.info(f"Crawler started with {self.config.max_workers} workers")
    
    async def stop(self) -> None:
        """Stop the crawler gracefully."""
        if not self.is_running:
            return
        
        self.logger.info("Stopping crawler...")
        self.is_running = False
        
        # Stop fetcher pool
        await self.fetcher_pool.stop()
        
        # Update stats
        self.state_manager.update_stats(end_time=datetime.now())
        
        # Close state manager
        self.state_manager.close()
        
        self.logger.info("Crawler stopped")
    
    def pause(self) -> None:
        """Pause crawling (fetchers will finish current requests but not start new ones)."""
        self.is_paused = True
        self.logger.info("Crawler paused")
    
    def resume(self) -> None:
        """Resume crawling."""
        self.is_paused = False
        self.logger.info("Crawler resumed")
    
    def _get_next_url(self) -> Optional[URLItem]:
        """Get next URL for fetching (callback for fetcher pool)."""
        if self.is_paused or not self.is_running:
            return None
        
        url_item = self.url_queue.get_next_url()
        if url_item:
            # Save URL state
            self.state_manager.save_url_item(url_item)
        
        return url_item
    
    def _handle_crawl_success(self, crawl_result: CrawlResult) -> None:
        """Handle successful crawl (callback for fetcher pool)."""
        try:
            # Check if content should be processed
            if not self.content_filter.should_process_content(crawl_result):
                self.url_queue.mark_filtered(crawl_result.url)
                self.state_manager.update_stats(total_urls_filtered=self.state_manager.stats.total_urls_filtered + 1)
                return
            
            # Parse content
            crawl_result = self.content_parser.parse(crawl_result)
            
            # Calculate quality score
            quality_score = self.content_parser.get_content_quality_score(crawl_result)
            
            # Save results
            self.state_manager.save_crawl_result(crawl_result, quality_score)
            
            # Mark as completed
            self.url_queue.mark_completed(crawl_result.url)
            
            # Update stats
            self.state_manager.update_stats(
                total_urls_crawled=self.state_manager.stats.total_urls_crawled + 1,
                domains_crawled=extract_domain(crawl_result.url)
            )
            
            # Process discovered links
            self._process_discovered_links(crawl_result)
            
            # Call custom callback
            if self.on_page_crawled:
                self.on_page_crawled(crawl_result)
            
            self.logger.debug(f"Successfully processed: {crawl_result.url}")
            
        except Exception as e:
            self.logger.error(f"Error processing crawl result for {crawl_result.url}: {e}")
            self._handle_crawl_error_internal(crawl_result.url, e)
    
    def _handle_crawl_error(self, url_item: URLItem, error: Exception) -> None:
        """Handle crawl error (callback for fetcher pool)."""
        self._handle_crawl_error_internal(url_item.url, error)
    
    def _handle_crawl_error_internal(self, url: str, error: Exception) -> None:
        """Internal error handling."""
        self.logger.warning(f"Crawl error for {url}: {error}")
        
        # Save error
        error_type = type(error).__name__
        url_item = self.url_queue.get_url_item(url)
        retry_count = url_item.retry_count if url_item else 0
        
        self.state_manager.save_error(url, error_type, str(error), retry_count)
        
        # Mark for retry or as failed
        should_retry = retry_count < self.config.max_retries
        self.url_queue.mark_failed(url, retry=should_retry)
        
        if not should_retry:
            self.state_manager.update_stats(total_urls_failed=self.state_manager.stats.total_urls_failed + 1)
        
        # Call custom error callback
        if self.on_error:
            self.on_error(url, error)
    
    def _process_discovered_links(self, crawl_result: CrawlResult) -> None:
        """Process links discovered from a crawled page."""
        parent_url = crawl_result.url
        parent_item = self.url_queue.get_url_item(parent_url)
        
        if not parent_item:
            return
        
        parent_depth = parent_item.depth
        new_depth = parent_depth + 1
        
        # Check depth limit
        if new_depth > self.config.max_depth:
            return
        
        links_added = 0
        for link in crawl_result.links:
            if self._should_crawl_url(link):
                # Determine priority based on various factors
                priority = self._calculate_link_priority(link, parent_url, crawl_result)
                
                if self.url_queue.add_url(link, priority=priority, depth=new_depth, parent_url=parent_url):
                    links_added += 1
                    self.state_manager.update_stats(
                        total_urls_discovered=self.state_manager.stats.total_urls_discovered + 1
                    )
                    
                    # Call custom link callback
                    if self.on_link_found:
                        self.on_link_found(link, parent_url, new_depth)
        
        if links_added > 0:
            self.logger.debug(f"Added {links_added} new URLs from {parent_url}")
    
    def _should_crawl_url(self, url: str) -> bool:
        """Determine if URL should be crawled."""
        # Basic URL validation
        if not url or len(url) > 500:
            return False
        
        # Domain filtering
        domain = extract_domain(url)
        if not should_crawl_url(url, self.config.allowed_domains, self.config.blocked_domains):
            return False
        
        # Content filter check
        url_item = URLItem(url=url)  # Temporary item for filtering
        if not self.content_filter.should_crawl_url(url_item):
            return False
        
        return True
    
    def _calculate_link_priority(self, link: str, parent_url: str, crawl_result: CrawlResult) -> URLPriority:
        """Calculate priority for discovered links."""
        # Default priority
        priority = URLPriority.NORMAL
        
        # Same domain gets higher priority
        if extract_domain(link) == extract_domain(parent_url):
            priority = URLPriority.HIGH
        
        # Links from high-quality pages get higher priority
        quality_score = self.content_parser.get_content_quality_score(crawl_result)
        if quality_score > 0.7:
            priority = URLPriority.HIGH
        elif quality_score < 0.3:
            priority = URLPriority.LOW
        
        # Homepage and important page patterns
        parsed = urlparse(link)
        path = parsed.path.lower()
        
        if path in ['/', '/index.html', '/home', '/about', '/contact']:
            priority = URLPriority.HIGH
        elif any(pattern in path for pattern in ['/blog/', '/news/', '/article/']):
            priority = URLPriority.NORMAL
        elif any(pattern in path for pattern in ['/tag/', '/category/', '/archive/']):
            priority = URLPriority.LOW
        
        return priority
    
    async def _monitor_progress(self) -> None:
        """Monitor crawling progress and log statistics."""
        while self.is_running:
            await asyncio.sleep(30)  # Log every 30 seconds
            
            if not self.is_running:
                break
            
            stats = self.state_manager.get_stats()
            queue_stats = {
                'pending': self.url_queue.pending_count(),
                'total': len(self.url_queue)
            }
            
            self.logger.info(
                f"Progress - Discovered: {stats.total_urls_discovered}, "
                f"Crawled: {stats.total_urls_crawled}, "
                f"Failed: {stats.total_urls_failed}, "
                f"Filtered: {stats.total_urls_filtered}, "
                f"Pending: {queue_stats['pending']}, "
                f"Success Rate: {stats.success_rate:.2%}"
            )
    
    def get_status(self) -> dict:
        """Get current crawler status."""
        stats = self.state_manager.get_stats()
        
        return {
            'is_running': self.is_running,
            'is_paused': self.is_paused,
            'stats': {
                'total_urls_discovered': stats.total_urls_discovered,
                'total_urls_crawled': stats.total_urls_crawled,
                'total_urls_failed': stats.total_urls_failed,
                'total_urls_filtered': stats.total_urls_filtered,
                'success_rate': stats.success_rate,
                'crawl_duration': stats.crawl_duration
            },
            'queue': {
                'pending': self.url_queue.pending_count(),
                'total': len(self.url_queue)
            },
            'workers': {
                'active': self.fetcher_pool.get_worker_count(),
                'configured': self.config.max_workers
            },
            'domains': len(stats.domains_crawled)
        }
    
    def export_results(self, file_path: str, format: str = 'json') -> None:
        """Export crawl results to file."""
        self.state_manager.export_data(file_path, format)
        self.logger.info(f"Results exported to {file_path}")
    
    async def crawl_until_complete(self, max_pages: Optional[int] = None) -> None:
        """Crawl until queue is empty or max pages reached."""
        if not self.is_running:
            await self.start()
        
        pages_crawled = 0
        
        while self.is_running and self.url_queue.pending_count() > 0:
            if max_pages and pages_crawled >= max_pages:
                self.logger.info(f"Reached maximum pages limit: {max_pages}")
                break
            
            await asyncio.sleep(1)  # Check every second
            
            current_crawled = self.state_manager.stats.total_urls_crawled
            if current_crawled > pages_crawled:
                pages_crawled = current_crawled
        
        self.logger.info("Crawling completed")
        await self.stop()