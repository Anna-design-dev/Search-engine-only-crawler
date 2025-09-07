from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Set
from datetime import datetime
from urllib.parse import urlparse


class URLPriority(Enum):
    LOW = 1
    NORMAL = 2
    HIGH = 3
    CRITICAL = 4


class CrawlStatus(Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    RETRYING = "retrying"
    FILTERED = "filtered"


@dataclass
class URLItem:
    url: str
    priority: URLPriority = URLPriority.NORMAL
    depth: int = 0
    parent_url: Optional[str] = None
    timestamp: datetime = field(default_factory=datetime.now)
    retry_count: int = 0
    last_crawled: Optional[datetime] = None
    status: CrawlStatus = CrawlStatus.PENDING
    
    @property
    def domain(self) -> str:
        return urlparse(self.url).netloc
    
    @property
    def scheme(self) -> str:
        return urlparse(self.url).scheme


@dataclass
class CrawlResult:
    url: str
    status_code: int
    content: str
    headers: Dict[str, str]
    links: List[str] = field(default_factory=list)
    metadata: Dict[str, str] = field(default_factory=dict)
    fetch_time: datetime = field(default_factory=datetime.now)
    content_type: str = ""
    encoding: str = "utf-8"
    robots_txt_allowed: bool = True
    
    @property
    def is_html(self) -> bool:
        return 'text/html' in self.content_type.lower()
    
    @property
    def is_successful(self) -> bool:
        return 200 <= self.status_code < 300


@dataclass
class CrawlConfig:
    max_workers: int = 10
    max_depth: int = 3
    delay_between_requests: float = 1.0
    request_timeout: int = 30
    max_retries: int = 3
    user_agent: str = "WebCrawler/1.0"
    respect_robots_txt: bool = True
    allowed_domains: Optional[Set[str]] = None
    blocked_domains: Optional[Set[str]] = None
    max_pages_per_domain: int = 1000
    content_size_limit: int = 10 * 1024 * 1024  # 10MB
    
    def __post_init__(self):
        if self.allowed_domains is None:
            self.allowed_domains = set()
        if self.blocked_domains is None:
            self.blocked_domains = set()


@dataclass
class CrawlStats:
    total_urls_discovered: int = 0
    total_urls_crawled: int = 0
    total_urls_failed: int = 0
    total_urls_filtered: int = 0
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    domains_crawled: Set[str] = field(default_factory=set)
    
    @property
    def crawl_duration(self) -> Optional[float]:
        if self.start_time and self.end_time:
            return (self.end_time - self.start_time).total_seconds()
        return None
    
    @property
    def success_rate(self) -> float:
        if self.total_urls_crawled == 0:
            return 0.0
        return (self.total_urls_crawled - self.total_urls_failed) / self.total_urls_crawled


@dataclass
class RobotsInfo:
    url: str
    content: str
    last_fetched: datetime
    crawl_delay: Optional[float] = None
    is_allowed_cache: Dict[str, bool] = field(default_factory=dict)