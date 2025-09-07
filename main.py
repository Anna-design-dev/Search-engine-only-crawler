"""
Main entry point for the web crawler.
"""

import asyncio
import argparse
import sys
import logging
from typing import List

from .config import get_config, CONFIG_PRESETS
from .core.crawler_manager import CrawlerManager
from .models.crawl_data import URLPriority, CrawlResult
from .utils.helpers import setup_logging


def setup_custom_callbacks(crawler: CrawlerManager):
    """Setup custom callbacks for crawler events."""
    
    def on_page_crawled(crawl_result: CrawlResult):
        """Called when a page is successfully crawled."""
        title = crawl_result.metadata.get('title', 'No Title')
        link_count = len(crawl_result.links)
        print(f"✓ Crawled: {crawl_result.url}")
        print(f"  Title: {title[:100]}...")
        print(f"  Links found: {link_count}")
        print(f"  Status: {crawl_result.status_code}")
        print()
    
    def on_link_found(url: str, parent_url: str, depth: int):
        """Called when a new link is discovered."""
        print(f"→ Found link: {url} (depth: {depth})")
    
    def on_error(url: str, error: Exception):
        """Called when an error occurs."""
        print(f"✗ Error crawling {url}: {error}")
    
    # Set callbacks
    crawler.on_page_crawled = on_page_crawled
    # crawler.on_link_found = on_link_found  # Uncomment for verbose output
    crawler.on_error = on_error


async def crawl_websites(seed_urls: List[str], config_preset: str = 'default', 
                        max_pages: int = None, verbose: bool = False):
    """
    Main crawling function.
    
    Args:
        seed_urls: List of URLs to start crawling from
        config_preset: Configuration preset to use
        max_pages: Maximum number of pages to crawl (None for unlimited)
        verbose: Enable verbose output
    """
    # Get configuration
    config = get_config(config_preset)
    
    # Create crawler
    crawler = CrawlerManager(config)
    
    # Setup callbacks for output
    setup_custom_callbacks(crawler)
    
    try:
        # Add seed URLs
        added_count = crawler.add_seed_urls(seed_urls, priority=URLPriority.CRITICAL)
        print(f"Added {added_count} seed URLs to crawler")
        
        if added_count == 0:
            print("No valid seed URLs provided. Exiting.")
            return
        
        # Start crawling
        print(f"Starting crawler with configuration: {config_preset}")
        print(f"Max workers: {config.max_workers}")
        print(f"Max depth: {config.max_depth}")
        print(f"Request delay: {config.delay_between_requests}s")
        print(f"Respect robots.txt: {config.respect_robots_txt}")
        print("-" * 50)
        
        if max_pages:
            await crawler.crawl_until_complete(max_pages=max_pages)
        else:
            await crawler.start()
            
            # Keep running until user interrupts or queue is empty
            try:
                while crawler.is_running and crawler.url_queue.pending_count() > 0:
                    await asyncio.sleep(5)
                    
                    # Print progress every 5 seconds
                    status = crawler.get_status()
                    if verbose or status['stats']['total_urls_crawled'] % 10 == 0:
                        print(f"Progress: {status['stats']['total_urls_crawled']} crawled, "
                              f"{status['queue']['pending']} pending")
                
                print("Crawling completed!")
                await crawler.stop()
                
            except KeyboardInterrupt:
                print("\nCrawling interrupted by user")
                await crawler.stop()
    
    except Exception as e:
        logging.error(f"Crawler error: {e}")
        await crawler.stop()
        raise
    
    finally:
        # Print final statistics
        status = crawler.get_status()
        print("\n" + "=" * 50)
        print("CRAWL SUMMARY")
        print("=" * 50)
        print(f"URLs discovered: {status['stats']['total_urls_discovered']}")
        print(f"URLs crawled: {status['stats']['total_urls_crawled']}")
        print(f"URLs failed: {status['stats']['total_urls_failed']}")
        print(f"URLs filtered: {status['stats']['total_urls_filtered']}")
        print(f"Domains crawled: {status['domains']}")
        print(f"Success rate: {status['stats']['success_rate']:.2%}")
        
        if status['stats']['crawl_duration']:
            duration = status['stats']['crawl_duration']
            print(f"Crawl duration: {duration:.2f} seconds")
            if status['stats']['total_urls_crawled'] > 0:
                rate = status['stats']['total_urls_crawled'] / duration
                print(f"Crawl rate: {rate:.2f} pages/second")


def main():
    """Command-line interface for the crawler."""
    parser = argparse.ArgumentParser(description='Web Crawler for Search Engine')
    parser.add_argument('urls', nargs='+', help='Seed URLs to start crawling')
    parser.add_argument('--config', '-c', choices=list(CONFIG_PRESETS.keys()), 
                       default='default', help='Configuration preset')
    parser.add_argument('--max-pages', '-m', type=int, help='Maximum pages to crawl')
    parser.add_argument('--verbose', '-v', action='store_true', help='Verbose output')
    parser.add_argument('--log-level', choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'], 
                       default='INFO', help='Logging level')
    parser.add_argument('--export', help='Export results to file (JSON format)')
    
    args = parser.parse_args()
    
    # Setup logging
    setup_logging(args.log_level)
    
    # Run crawler
    try:
        asyncio.run(crawl_websites(
            seed_urls=args.urls,
            config_preset=args.config,
            max_pages=args.max_pages,
            verbose=args.verbose
        ))
    except KeyboardInterrupt:
        print("\nCrawler stopped by user")
        sys.exit(0)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


# Example usage functions
async def example_news_crawl():
    """Example: Crawl news websites."""
    news_urls = [
        'https://www.bbc.com',
        'https://www.reuters.com',
        'https://www.npr.org'
    ]
    
    await crawl_websites(news_urls, config_preset='news', max_pages=50)


async def example_tech_crawl():
    """Example: Crawl technology websites."""
    tech_urls = [
        'https://techcrunch.com',
        'https://arstechnica.com',
        'https://theverge.com'
    ]
    
    await crawl_websites(tech_urls, config_preset='polite', max_pages=30)


async def example_focused_crawl():
    """Example: Focused crawl on specific domain."""
    urls = ['https://example.com']
    
    # Create focused config for specific domain
    from .config import create_focused_config
    
    config = create_focused_config({'example.com'})
    crawler = CrawlerManager(config)
    
    setup_custom_callbacks(crawler)
    
    try:
        crawler.add_seed_urls(urls)
        await crawler.crawl_until_complete(max_pages=100)
    finally:
        await crawler.stop()


if __name__ == '__main__':
    main()