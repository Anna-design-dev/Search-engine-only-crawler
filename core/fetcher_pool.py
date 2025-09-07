import asyncio
import aiohttp
from typing import Optional, Callable, Any
import logging
from datetime import datetime
import ssl

from ..models.crawl_data import URLItem, CrawlResult, CrawlConfig
from ..utils.helpers import is_binary_content
from .politeness_controller import PolitenessController


class FetcherPool:
    """Pool of worker tasks for parallel page fetching."""
    
    def __init__(self, config: CrawlConfig, politeness_controller: PolitenessController):
        self.config = config
        self.politeness_controller = politeness_controller
        self.session: Optional[aiohttp.ClientSession] = None
        self.workers: list = []
        self.is_running = False
        
        # Callback functions
        self.on_success_callback: Optional[Callable[[CrawlResult], Any]] = None
        self.on_error_callback: Optional[Callable[[URLItem, Exception], Any]] = None
        self.get_next_url_callback: Optional[Callable[[], Optional[URLItem]]] = None
        
        self.logger = logging.getLogger(__name__)
    
    def set_callbacks(self, 
                     on_success: Callable[[CrawlResult], Any],
                     on_error: Callable[[URLItem, Exception], Any],
                     get_next_url: Callable[[], Optional[URLItem]]) -> None:
        """Set callback functions for handling crawl results."""
        self.on_success_callback = on_success
        self.on_error_callback = on_error
        self.get_next_url_callback = get_next_url
    
    async def start(self) -> None:
        """Start the fetcher pool with worker tasks."""
        if self.is_running:
            return
        
        # Create SSL context that's more permissive for crawling
        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = False
        ssl_context.verify_mode = ssl.CERT_NONE
        
        # Create connector with appropriate settings
        connector = aiohttp.TCPConnector(
            limit=self.config.max_workers * 2,  # Total connection pool size
            limit_per_host=10,  # Max connections per host
            ssl=ssl_context,
            ttl_dns_cache=300,  # DNS cache TTL
            use_dns_cache=True,
        )
        
        # Create session with timeout and headers
        timeout = aiohttp.ClientTimeout(total=self.config.request_timeout)
        headers = {
            'User-Agent': self.config.user_agent,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        }
        
        self.session = aiohttp.ClientSession(
            connector=connector,
            timeout=timeout,
            headers=headers
        )
        
        # Start worker tasks
        self.is_running = True
        self.workers = [
            asyncio.create_task(self._worker(f"worker-{i}"))
            for i in range(self.config.max_workers)
        ]
        
        self.logger.info(f"Started fetcher pool with {self.config.max_workers} workers")
    
    async def stop(self) -> None:
        """Stop the fetcher pool and cleanup resources."""
        if not self.is_running:
            return
        
        self.is_running = False
        
        # Cancel all worker tasks
        for worker in self.workers:
            worker.cancel()
        
        # Wait for workers to finish
        await asyncio.gather(*self.workers, return_exceptions=True)
        
        # Close session
        if self.session:
            await self.session.close()
            self.session = None
        
        self.workers.clear()
        self.logger.info("Fetcher pool stopped")
    
    async def _worker(self, worker_name: str) -> None:
        """Worker task that fetches URLs from the queue."""
        self.logger.debug(f"Worker {worker_name} started")
        
        while self.is_running:
            try:
                # Get next URL to crawl
                if not self.get_next_url_callback:
                    await asyncio.sleep(0.1)
                    continue
                
                url_item = self.get_next_url_callback()
                if url_item is None:
                    # No URLs available, wait a bit
                    await asyncio.sleep(0.1)
                    continue
                
                # Check if URL can be crawled (robots.txt)
                if not await self.politeness_controller.can_crawl_url(url_item.url, self.session):
                    self.logger.debug(f"URL blocked by robots.txt: {url_item.url}")
                    if self.on_error_callback:
                        self.on_error_callback(url_item, Exception("Blocked by robots.txt"))
                    continue
                
                # Wait for politeness delay
                await self.politeness_controller.wait_if_needed(url_item.url, self.session)
                
                # Fetch the URL
                crawl_result = await self._fetch_url(url_item)
                
                # Call success callback
                if self.on_success_callback:
                    self.on_success_callback(crawl_result)
                
                self.logger.debug(f"Successfully crawled: {url_item.url}")
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                self.logger.error(f"Worker {worker_name} error: {e}")
                if 'url_item' in locals() and self.on_error_callback:
                    self.on_error_callback(url_item, e)
                await asyncio.sleep(1)  # Brief pause on error
        
        self.logger.debug(f"Worker {worker_name} stopped")
    
    async def _fetch_url(self, url_item: URLItem) -> CrawlResult:
        """Fetch a single URL and return the result."""
        start_time = datetime.now()
        
        try:
            async with self.session.get(url_item.url) as response:
                # Check content type
                content_type = response.headers.get('Content-Type', '')
                
                # Skip binary content
                if is_binary_content(content_type):
                    self.logger.debug(f"Skipping binary content: {url_item.url}")
                    return CrawlResult(
                        url=url_item.url,
                        status_code=response.status,
                        content="",
                        headers=dict(response.headers),
                        content_type=content_type,
                        fetch_time=start_time,
                        robots_txt_allowed=True
                    )
                
                # Check content size
                content_length = response.headers.get('Content-Length')
                if content_length and int(content_length) > self.config.content_size_limit:
                    self.logger.debug(f"Content too large: {url_item.url}")
                    return CrawlResult(
                        url=url_item.url,
                        status_code=response.status,
                        content="",
                        headers=dict(response.headers),
                        content_type=content_type,
                        fetch_time=start_time,
                        robots_txt_allowed=True
                    )
                
                # Read content
                content = await response.text()
                
                # Check actual content size
                if len(content) > self.config.content_size_limit:
                    content = content[:self.config.content_size_limit]
                    self.logger.debug(f"Content truncated: {url_item.url}")
                
                return CrawlResult(
                    url=url_item.url,
                    status_code=response.status,
                    content=content,
                    headers=dict(response.headers),
                    content_type=content_type,
                    encoding=response.get_encoding(),
                    fetch_time=start_time,
                    robots_txt_allowed=True
                )
                
        except asyncio.TimeoutError:
            raise Exception(f"Timeout fetching {url_item.url}")
        except aiohttp.ClientError as e:
            raise Exception(f"Client error fetching {url_item.url}: {e}")
        except Exception as e:
            raise Exception(f"Unexpected error fetching {url_item.url}: {e}")
    
    def get_worker_count(self) -> int:
        """Get number of active workers."""
        return len([w for w in self.workers if not w.done()])
    
    def is_active(self) -> bool:
        """Check if fetcher pool is active."""
        return self.is_running and any(not w.done() for w in self.workers)