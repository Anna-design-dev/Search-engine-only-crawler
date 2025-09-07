import sqlite3
import json
import threading
from datetime import datetime
from typing import Dict, List, Optional, Any
import logging
from pathlib import Path

from ..models.crawl_data import URLItem, CrawlResult, CrawlStats, CrawlStatus, URLPriority
from ..utils.helpers import url_hash, normalize_url


class StateManager:
    """Manages crawl state persistence, error tracking, and recovery."""
    
    def __init__(self, db_path: str = "crawler_state.db"):
        self.db_path = db_path
        self.connection: Optional[sqlite3.Connection] = None
        self.lock = threading.RLock()
        self.logger = logging.getLogger(__name__)
        
        # In-memory stats for fast access
        self.stats = CrawlStats()
        
        self._initialize_database()
    
    def _initialize_database(self) -> None:
        """Initialize SQLite database with required tables."""
        try:
            with self.lock:
                self.connection = sqlite3.connect(
                    self.db_path,
                    check_same_thread=False,
                    timeout=30.0
                )
                self.connection.execute("PRAGMA journal_mode=WAL")
                self.connection.execute("PRAGMA synchronous=NORMAL")
                
                # Create tables
                self._create_tables()
                
                # Load existing stats
                self._load_stats()
                
                self.logger.info(f"State manager initialized with database: {self.db_path}")
                
        except Exception as e:
            self.logger.error(f"Failed to initialize database: {e}")
            raise
    
    def _create_tables(self) -> None:
        """Create database tables."""
        cursor = self.connection.cursor()
        
        # URLs table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS urls (
                url_hash TEXT PRIMARY KEY,
                url TEXT NOT NULL,
                status TEXT NOT NULL,
                priority INTEGER NOT NULL,
                depth INTEGER NOT NULL,
                parent_url TEXT,
                retry_count INTEGER DEFAULT 0,
                first_seen TIMESTAMP NOT NULL,
                last_crawled TIMESTAMP,
                last_error TEXT,
                domain TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Crawl results table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS crawl_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url_hash TEXT NOT NULL,
                url TEXT NOT NULL,
                status_code INTEGER NOT NULL,
                content_type TEXT,
                content_length INTEGER,
                fetch_time TIMESTAMP NOT NULL,
                response_headers TEXT,
                metadata TEXT,
                links_count INTEGER DEFAULT 0,
                quality_score REAL DEFAULT 0.0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (url_hash) REFERENCES urls (url_hash)
            )
        ''')
        
        # Errors table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS errors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url_hash TEXT NOT NULL,
                url TEXT NOT NULL,
                error_type TEXT NOT NULL,
                error_message TEXT,
                retry_count INTEGER DEFAULT 0,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (url_hash) REFERENCES urls (url_hash)
            )
        ''')
        
        # Stats table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS crawl_stats (
                id INTEGER PRIMARY KEY,
                total_urls_discovered INTEGER DEFAULT 0,
                total_urls_crawled INTEGER DEFAULT 0,
                total_urls_failed INTEGER DEFAULT 0,
                total_urls_filtered INTEGER DEFAULT 0,
                start_time TIMESTAMP,
                end_time TIMESTAMP,
                domains_crawled TEXT,
                last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Create indexes for better performance
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_urls_status ON urls (status)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_urls_domain ON urls (domain)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_urls_priority ON urls (priority)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_crawl_results_url ON crawl_results (url_hash)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_errors_url ON errors (url_hash)')
        
        self.connection.commit()
    
    def _load_stats(self) -> None:
        """Load existing crawl stats from database."""
        cursor = self.connection.cursor()
        cursor.execute('SELECT * FROM crawl_stats WHERE id = 1')
        row = cursor.fetchone()
        
        if row:
            self.stats = CrawlStats(
                total_urls_discovered=row[1],
                total_urls_crawled=row[2],
                total_urls_failed=row[3],
                total_urls_filtered=row[4],
                start_time=datetime.fromisoformat(row[5]) if row[5] else None,
                end_time=datetime.fromisoformat(row[6]) if row[6] else None,
                domains_crawled=set(json.loads(row[7])) if row[7] else set()
            )
    
    def save_url_item(self, url_item: URLItem) -> None:
        """Save or update a URL item in the database."""
        with self.lock:
            cursor = self.connection.cursor()
            url_id = url_hash(url_item.url)
            
            cursor.execute('''
                INSERT OR REPLACE INTO urls 
                (url_hash, url, status, priority, depth, parent_url, retry_count, 
                 first_seen, last_crawled, domain, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ''', (
                url_id,
                url_item.url,
                url_item.status.value,
                url_item.priority.value,
                url_item.depth,
                url_item.parent_url,
                url_item.retry_count,
                url_item.timestamp.isoformat(),
                url_item.last_crawled.isoformat() if url_item.last_crawled else None,
                url_item.domain
            ))
            
            self.connection.commit()
    
    def save_crawl_result(self, crawl_result: CrawlResult, quality_score: float = 0.0) -> None:
        """Save crawl result to database."""
        with self.lock:
            cursor = self.connection.cursor()
            url_id = url_hash(crawl_result.url)
            
            cursor.execute('''
                INSERT INTO crawl_results 
                (url_hash, url, status_code, content_type, content_length, 
                 fetch_time, response_headers, metadata, links_count, quality_score)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                url_id,
                crawl_result.url,
                crawl_result.status_code,
                crawl_result.content_type,
                len(crawl_result.content),
                crawl_result.fetch_time.isoformat(),
                json.dumps(crawl_result.headers),
                json.dumps(crawl_result.metadata),
                len(crawl_result.links),
                quality_score
            ))
            
            self.connection.commit()
    
    def save_error(self, url: str, error_type: str, error_message: str, retry_count: int = 0) -> None:
        """Save error information to database."""
        with self.lock:
            cursor = self.connection.cursor()
            url_id = url_hash(url)
            
            cursor.execute('''
                INSERT INTO errors (url_hash, url, error_type, error_message, retry_count)
                VALUES (?, ?, ?, ?, ?)
            ''', (url_id, url, error_type, str(error_message), retry_count))
            
            # Update URL with error info
            cursor.execute('''
                UPDATE urls SET last_error = ?, updated_at = CURRENT_TIMESTAMP
                WHERE url_hash = ?
            ''', (str(error_message), url_id))
            
            self.connection.commit()
    
    def get_url_item(self, url: str) -> Optional[URLItem]:
        """Retrieve URL item from database."""
        with self.lock:
            cursor = self.connection.cursor()
            url_id = url_hash(normalize_url(url))
            
            cursor.execute('SELECT * FROM urls WHERE url_hash = ?', (url_id,))
            row = cursor.fetchone()
            
            if not row:
                return None
            
            return URLItem(
                url=row[1],
                priority=URLPriority(row[3]),
                depth=row[4],
                parent_url=row[5],
                retry_count=row[6],
                timestamp=datetime.fromisoformat(row[7]),
                last_crawled=datetime.fromisoformat(row[8]) if row[8] else None,
                status=CrawlStatus(row[2])
            )
    
    def get_urls_by_status(self, status: CrawlStatus, limit: int = 100) -> List[URLItem]:
        """Get URLs with specific status."""
        with self.lock:
            cursor = self.connection.cursor()
            cursor.execute('''
                SELECT * FROM urls WHERE status = ? 
                ORDER BY priority DESC, first_seen ASC LIMIT ?
            ''', (status.value, limit))
            
            urls = []
            for row in cursor.fetchall():
                urls.append(URLItem(
                    url=row[1],
                    priority=URLPriority(row[3]),
                    depth=row[4],
                    parent_url=row[5],
                    retry_count=row[6],
                    timestamp=datetime.fromisoformat(row[7]),
                    last_crawled=datetime.fromisoformat(row[8]) if row[8] else None,
                    status=CrawlStatus(row[2])
                ))
            
            return urls
    
    def get_failed_urls(self, max_retries: int = 3) -> List[URLItem]:
        """Get URLs that failed but can be retried."""
        with self.lock:
            cursor = self.connection.cursor()
            cursor.execute('''
                SELECT * FROM urls 
                WHERE status = ? AND retry_count < ?
                ORDER BY priority DESC, last_crawled ASC
            ''', (CrawlStatus.FAILED.value, max_retries))
            
            urls = []
            for row in cursor.fetchall():
                urls.append(URLItem(
                    url=row[1],
                    priority=URLPriority(row[3]),
                    depth=row[4],
                    parent_url=row[5],
                    retry_count=row[6],
                    timestamp=datetime.fromisoformat(row[7]),
                    last_crawled=datetime.fromisoformat(row[8]) if row[8] else None,
                    status=CrawlStatus(row[2])
                ))
            
            return urls
    
    def update_stats(self, **kwargs) -> None:
        """Update crawl statistics."""
        with self.lock:
            for key, value in kwargs.items():
                if hasattr(self.stats, key):
                    if key == 'domains_crawled' and isinstance(value, str):
                        self.stats.domains_crawled.add(value)
                    else:
                        setattr(self.stats, key, value)
            
            # Save to database
            cursor = self.connection.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO crawl_stats 
                (id, total_urls_discovered, total_urls_crawled, total_urls_failed, 
                 total_urls_filtered, start_time, end_time, domains_crawled, last_updated)
                VALUES (1, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ''', (
                self.stats.total_urls_discovered,
                self.stats.total_urls_crawled,
                self.stats.total_urls_failed,
                self.stats.total_urls_filtered,
                self.stats.start_time.isoformat() if self.stats.start_time else None,
                self.stats.end_time.isoformat() if self.stats.end_time else None,
                json.dumps(list(self.stats.domains_crawled))
            ))
            
            self.connection.commit()
    
    def get_stats(self) -> CrawlStats:
        """Get current crawl statistics."""
        return self.stats
    
    def get_domain_stats(self) -> Dict[str, Dict[str, int]]:
        """Get statistics grouped by domain."""
        with self.lock:
            cursor = self.connection.cursor()
            cursor.execute('''
                SELECT domain, status, COUNT(*) as count
                FROM urls
                GROUP BY domain, status
                ORDER BY domain
            ''')
            
            domain_stats = {}
            for row in cursor.fetchall():
                domain, status, count = row
                if domain not in domain_stats:
                    domain_stats[domain] = {}
                domain_stats[domain][status] = count
            
            return domain_stats
    
    def get_error_summary(self) -> Dict[str, Any]:
        """Get summary of errors."""
        with self.lock:
            cursor = self.connection.cursor()
            cursor.execute('''
                SELECT error_type, COUNT(*) as count, 
                       MAX(timestamp) as latest_error
                FROM errors
                GROUP BY error_type
                ORDER BY count DESC
            ''')
            
            error_summary = {}
            for row in cursor.fetchall():
                error_type, count, latest = row
                error_summary[error_type] = {
                    'count': count,
                    'latest': latest
                }
            
            return error_summary
    
    def cleanup_old_data(self, days: int = 30) -> None:
        """Remove old data from database."""
        with self.lock:
            cursor = self.connection.cursor()
            
            # Remove old errors
            cursor.execute('''
                DELETE FROM errors 
                WHERE timestamp < datetime('now', '-{} days')
            '''.format(days))
            
            # Remove old failed URLs that exceeded retry limit
            cursor.execute('''
                DELETE FROM urls 
                WHERE status = 'failed' AND retry_count >= 3
                AND updated_at < datetime('now', '-{} days')
            '''.format(days))
            
            self.connection.commit()
            self.logger.info(f"Cleaned up data older than {days} days")
    
    def export_data(self, file_path: str, format: str = 'json') -> None:
        """Export crawl data to file."""
        with self.lock:
            cursor = self.connection.cursor()
            
            if format.lower() == 'json':
                # Export to JSON
                data = {
                    'stats': {
                        'total_urls_discovered': self.stats.total_urls_discovered,
                        'total_urls_crawled': self.stats.total_urls_crawled,
                        'total_urls_failed': self.stats.total_urls_failed,
                        'total_urls_filtered': self.stats.total_urls_filtered,
                        'domains_crawled': list(self.stats.domains_crawled)
                    },
                    'urls': [],
                    'errors': []
                }
                
                # Get all URLs
                cursor.execute('SELECT * FROM urls')
                for row in cursor.fetchall():
                    data['urls'].append({
                        'url': row[1],
                        'status': row[2],
                        'priority': row[3],
                        'depth': row[4],
                        'retry_count': row[6],
                        'domain': row[9]
                    })
                
                # Get recent errors
                cursor.execute('''
                    SELECT url, error_type, error_message, timestamp 
                    FROM errors 
                    WHERE timestamp > datetime('now', '-7 days')
                    ORDER BY timestamp DESC
                ''')
                for row in cursor.fetchall():
                    data['errors'].append({
                        'url': row[0],
                        'error_type': row[1],
                        'error_message': row[2],
                        'timestamp': row[3]
                    })
                
                # Write to file
                with open(file_path, 'w', encoding='utf-8') as f:
                    json.dump(data, f, indent=2, ensure_ascii=False)
                
                self.logger.info(f"Data exported to {file_path}")
    
    def close(self) -> None:
        """Close database connection."""
        with self.lock:
            if self.connection:
                self.connection.close()
                self.connection = None
                self.logger.info("State manager connection closed")