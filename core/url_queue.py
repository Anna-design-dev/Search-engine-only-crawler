import heapq
import threading
from collections import defaultdict, deque
from typing import Dict, Optional, Set
import logging
from datetime import datetime

from ..models.crawl_data import URLItem, URLPriority, CrawlStatus
from ..utils.helpers import extract_domain, normalize_url, url_hash


class URLQueue:
    """Thread-safe priority queue system for URLs to be crawled."""
    
    def __init__(self, max_urls_per_domain: int = 1000):
        self._priority_queue = []
        self._fifo_queue = deque()
        self._seen_urls: Set[str] = set()
        self._url_items: Dict[str, URLItem] = {}
        self._domain_counts: Dict[str, int] = defaultdict(int)
        self._max_urls_per_domain = max_urls_per_domain
        self._lock = threading.RLock()
        self._counter = 0  # For stable sorting in priority queue
        
        self.logger = logging.getLogger(__name__)
    
    def add_url(self, url: str, priority: URLPriority = URLPriority.NORMAL, 
                depth: int = 0, parent_url: Optional[str] = None) -> bool:
        """Add a URL to the queue if not already seen."""
        with self._lock:
            normalized_url = normalize_url(url)
            url_id = url_hash(normalized_url)
            
            if url_id in self._seen_urls:
                return False
            
            domain = extract_domain(normalized_url)
            
            # Check domain limits
            if self._domain_counts[domain] >= self._max_urls_per_domain:
                self.logger.debug(f"Domain {domain} has reached URL limit")
                return False
            
            # Create URL item
            url_item = URLItem(
                url=normalized_url,
                priority=priority,
                depth=depth,
                parent_url=parent_url,
                timestamp=datetime.now(),
                status=CrawlStatus.PENDING
            )
            
            # Add to data structures
            self._seen_urls.add(url_id)
            self._url_items[url_id] = url_item
            self._domain_counts[domain] += 1
            
            # Add to appropriate queue
            if priority == URLPriority.NORMAL:
                self._fifo_queue.append(url_id)
            else:
                # For priority queue, use negative priority value for max-heap behavior
                # and counter for stable sorting
                self._counter += 1
                heapq.heappush(self._priority_queue, 
                              (-priority.value, self._counter, url_id))
            
            self.logger.debug(f"Added URL: {normalized_url} (priority: {priority.name})")
            return True
    
    def get_next_url(self) -> Optional[URLItem]:
        """Get the next URL to crawl, prioritizing high-priority items."""
        with self._lock:
            url_id = None
            
            # First check priority queue
            while self._priority_queue and url_id is None:
                _, _, candidate_id = heapq.heappop(self._priority_queue)
                if candidate_id in self._url_items:
                    url_item = self._url_items[candidate_id]
                    if url_item.status == CrawlStatus.PENDING:
                        url_id = candidate_id
                        break
            
            # If no priority items, check FIFO queue
            if url_id is None:
                while self._fifo_queue and url_id is None:
                    candidate_id = self._fifo_queue.popleft()
                    if candidate_id in self._url_items:
                        url_item = self._url_items[candidate_id]
                        if url_item.status == CrawlStatus.PENDING:
                            url_id = candidate_id
                            break
            
            if url_id is None:
                return None
            
            # Mark as in progress
            url_item = self._url_items[url_id]
            url_item.status = CrawlStatus.IN_PROGRESS
            return url_item
    
    def mark_completed(self, url: str) -> None:
        """Mark a URL as completed."""
        with self._lock:
            url_id = url_hash(normalize_url(url))
            if url_id in self._url_items:
                self._url_items[url_id].status = CrawlStatus.COMPLETED
                self._url_items[url_id].last_crawled = datetime.now()
    
    def mark_failed(self, url: str, retry: bool = True) -> None:
        """Mark a URL as failed and optionally retry."""
        with self._lock:
            url_id = url_hash(normalize_url(url))
            if url_id not in self._url_items:
                return
            
            url_item = self._url_items[url_id]
            url_item.retry_count += 1
            
            if retry and url_item.retry_count <= 3:  # Max 3 retries
                url_item.status = CrawlStatus.RETRYING
                # Re-add to priority queue for retry
                self._counter += 1
                heapq.heappush(self._priority_queue, 
                              (-url_item.priority.value, self._counter, url_id))
                self.logger.info(f"Retrying URL: {url} (attempt {url_item.retry_count})")
            else:
                url_item.status = CrawlStatus.FAILED
                self.logger.warning(f"URL failed permanently: {url}")
    
    def mark_filtered(self, url: str) -> None:
        """Mark a URL as filtered (blocked by content filter)."""
        with self._lock:
            url_id = url_hash(normalize_url(url))
            if url_id in self._url_items:
                self._url_items[url_id].status = CrawlStatus.FILTERED
    
    def is_empty(self) -> bool:
        """Check if queue is empty (no pending URLs)."""
        with self._lock:
            # Check if there are any pending URLs
            pending_count = sum(1 for item in self._url_items.values() 
                              if item.status == CrawlStatus.PENDING)
            return pending_count == 0
    
    def size(self) -> int:
        """Get total number of URLs in the queue."""
        with self._lock:
            return len(self._url_items)
    
    def pending_count(self) -> int:
        """Get number of pending URLs."""
        with self._lock:
            return sum(1 for item in self._url_items.values() 
                      if item.status == CrawlStatus.PENDING)
    
    def get_domain_stats(self) -> Dict[str, Dict[str, int]]:
        """Get statistics per domain."""
        with self._lock:
            domain_stats = defaultdict(lambda: defaultdict(int))
            
            for url_item in self._url_items.values():
                domain = extract_domain(url_item.url)
                domain_stats[domain][url_item.status.value] += 1
                domain_stats[domain]['total'] += 1
            
            return dict(domain_stats)
    
    def get_url_item(self, url: str) -> Optional[URLItem]:
        """Get URL item by URL."""
        with self._lock:
            url_id = url_hash(normalize_url(url))
            return self._url_items.get(url_id)
    
    def clear(self) -> None:
        """Clear all URLs from the queue."""
        with self._lock:
            self._priority_queue.clear()
            self._fifo_queue.clear()
            self._seen_urls.clear()
            self._url_items.clear()
            self._domain_counts.clear()
            self._counter = 0
            self.logger.info("URL queue cleared")
    
    def __len__(self) -> int:
        return self.size()
    
    def __bool__(self) -> bool:
        return not self.is_empty()