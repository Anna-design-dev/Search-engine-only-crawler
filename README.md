# Web Crawler for Search Engine

A comprehensive, production-ready web crawler system designed for search engines. Features a modular architecture with concurrent processing, politeness controls, and robust error handling.

## Features

### Core Components

- **Crawler Manager**: Central orchestrator managing all crawling operations
- **URL Queue System**: Priority-based queue with FIFO and priority handling
- **Fetcher Pool**: Multi-threaded worker pool for parallel page fetching
- **Content Parser**: Extracts links, text, and metadata from HTML pages
- **Politeness Controller**: Enforces crawl delays and robots.txt compliance
- **State Manager**: Persistent state tracking with SQLite database
- **Content Filter**: Advanced spam and low-quality content detection

### Key Features

- ⚡ **Concurrent Processing**: Multi-worker async architecture
- 🤖 **Robots.txt Compliance**: Respects website crawling rules
- 🎯 **Smart Filtering**: Blocks spam, duplicates, and low-quality content
- 📊 **Comprehensive Stats**: Real-time crawling statistics and monitoring
- 💾 **Persistent State**: SQLite-based state management with recovery
- 🔧 **Configurable**: Multiple configuration presets for different use cases
- 🚦 **Rate Limiting**: Configurable delays and politeness controls

## Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd crawler
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

## Quick Start

### Basic Usage

```python
import asyncio
from crawler import CrawlerManager, get_config

async def basic_crawl():
    # Create crawler with default configuration
    config = get_config('default')
    crawler = CrawlerManager(config)
    
    # Add seed URLs
    seed_urls = ['https://example.com', 'https://another-site.com']
    crawler.add_seed_urls(seed_urls)
    
    # Start crawling
    await crawler.start()
    
    # Let it run for a while or until complete
    await crawler.crawl_until_complete(max_pages=100)

# Run the crawler
asyncio.run(basic_crawl())
```

### Command Line Interface

```bash
# Basic crawling
python -m crawler.main https://example.com

# Use different configuration preset
python -m crawler.main https://news-site.com --config news

# Limit number of pages
python -m crawler.main https://example.com --max-pages 50

# Verbose output
python -m crawler.main https://example.com --verbose

# Export results
python -m crawler.main https://example.com --export results.json
```

## Configuration Presets

The crawler comes with several pre-configured presets:

### Default Configuration
- 10 workers
- 3 levels deep
- 1 second delay between requests
- Respects robots.txt
- 1000 pages per domain limit

### Aggressive Configuration
- 20 workers
- 5 levels deep
- 0.5 second delay
- Ignores robots.txt
- 5000 pages per domain

### Polite Configuration
- 5 workers
- 2 levels deep
- 2 second delay
- Strict robots.txt compliance
- Blocks social media domains

### News Configuration
- Optimized for news websites
- Focus on article content
- Filters out social media links

### E-commerce Configuration
- Designed for product catalogs
- Deeper crawling for nested products
- Filters review sites

## Advanced Usage

### Custom Configuration

```python
from crawler import CrawlerManager, CrawlConfig

# Create custom configuration
config = CrawlConfig(
    max_workers=15,
    max_depth=4,
    delay_between_requests=0.8,
    request_timeout=30,
    max_retries=3,
    user_agent="MySearchBot/1.0",
    respect_robots_txt=True,
    allowed_domains={'example.com', 'trusted-site.com'},
    blocked_domains={'spam-site.com'},
    max_pages_per_domain=2000,
    content_size_limit=5 * 1024 * 1024  # 5MB
)

crawler = CrawlerManager(config)
```

### Custom Callbacks

```python
def on_page_crawled(crawl_result):
    print(f"Crawled: {crawl_result.url}")
    print(f"Title: {crawl_result.metadata.get('title')}")
    print(f"Links found: {len(crawl_result.links)}")

def on_error(url, error):
    print(f"Error crawling {url}: {error}")

# Set callbacks
crawler.on_page_crawled = on_page_crawled
crawler.on_error = on_error
```

### Focused Domain Crawling

```python
from crawler.config import create_focused_config

# Create configuration for specific domains
allowed_domains = {'example.com', 'subdomain.example.com'}
config = create_focused_config(allowed_domains)

crawler = CrawlerManager(config)
```

## Monitoring and Statistics

### Real-time Status

```python
status = crawler.get_status()
print(f"URLs crawled: {status['stats']['total_urls_crawled']}")
print(f"Success rate: {status['stats']['success_rate']:.2%}")
print(f"Pending URLs: {status['queue']['pending']}")
print(f"Active workers: {status['workers']['active']}")
```

### Export Results

```python
# Export crawl data to JSON
crawler.export_results('crawl_results.json')
```

## Architecture

```
┌─────────────────┐
│ Crawler Manager │ ← Main orchestrator
└─────────┬───────┘
          │
    ┌─────┼─────────────────────┐
    │     │                     │
┌───▼──┐ ┌▼──────────┐ ┌────────▼──────┐
│ URL  │ │ Fetcher   │ │ Content       │
│Queue │ │ Pool      │ │ Parser        │
└───┬──┘ └┬──────────┘ └────────┬──────┘
    │     │                     │
┌───▼──┐ ┌▼────────────┐ ┌──────▼────────┐
│State │ │ Politeness  │ │ Content       │
│Mgr   │ │ Controller  │ │ Filter        │
└──────┘ └─────────────┘ └───────────────┘
```

## Database Schema

The crawler uses SQLite to persist state:

- **urls**: URL queue and status tracking
- **crawl_results**: Page content and metadata
- **errors**: Error logging and retry tracking
- **crawl_stats**: Overall crawling statistics

## Content Filtering

The crawler automatically filters:

- **File types**: Images, PDFs, executables, etc.
- **Spam content**: Based on keyword patterns
- **Low quality**: Pages with little content
- **Duplicates**: Same URLs and similar content
- **Social media**: Twitter, Facebook, etc. (configurable)

## Politeness Features

- **robots.txt**: Automatic fetching and compliance
- **Crawl delays**: Per-domain rate limiting
- **User agent**: Configurable identification
- **Request timeouts**: Prevents hanging requests
- **Domain limits**: Maximum pages per domain

## Error Handling

- **Automatic retries**: Configurable retry logic
- **Error logging**: Detailed error tracking
- **Graceful degradation**: Continues on individual failures
- **Recovery**: State persistence for restart capability

## Performance

- **Concurrent processing**: Multiple workers with async I/O
- **Efficient parsing**: BeautifulSoup with lxml parser
- **Memory management**: Content size limits and cleanup
- **Database optimization**: Indexed queries and WAL mode

## Examples

See the `examples/` directory for:
- News website crawling
- E-commerce product discovery
- Academic paper collection
- Social media link analysis

## Contributing

1. Fork the repository
2. Create a feature branch
3. Add tests for new functionality
4. Submit a pull request

## License

This project is licensed under the MIT License.