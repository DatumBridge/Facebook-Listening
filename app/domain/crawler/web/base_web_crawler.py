"""
Web Crawler - Crawl website, save as Markdown with Images
Yêu cầu cài đặt:
pip install scrapy requests beautifulsoup4 markdownify pillow urllib3 loguru html2text
"""

import scrapy
from scrapy.spiders import CrawlSpider, Rule
from scrapy.linkextractors import LinkExtractor
from scrapy.pipelines.images import ImagesPipeline
from scrapy.exceptions import DropItem
from scrapy.http import Response
import os
import re
import sys
import hashlib
from urllib.parse import urlparse, urljoin
from pathlib import Path
from markdownify import markdownify as md
from bs4 import BeautifulSoup
import json
from loguru import logger
from typing import Dict, List, Set, Optional, Any, Generator
import html2text

# Global set to track visited URLs (persists across spider runs)
visited_urls: Set[str] = set()


class WebCrawlerItem(scrapy.Item):
    """Item để lưu trữ dữ liệu crawl"""
    url: scrapy.Field = scrapy.Field()
    title: scrapy.Field = scrapy.Field()
    content: scrapy.Field = scrapy.Field()  # Full HTML content
    markdown: scrapy.Field = scrapy.Field()  # Processed markdown (main content only)
    full_markdown: scrapy.Field = scrapy.Field()  # Full page markdown via html2text
    image_urls: scrapy.Field = scrapy.Field()
    images: scrapy.Field = scrapy.Field()
    folder_name: scrapy.Field = scrapy.Field()


class CustomImagesPipeline(ImagesPipeline):
    """Custom Image Pipeline để lưu images vào subfolder tương ứng"""
    
    def file_path(self, request: Any, response: Optional[Any] = None, 
                  info: Optional[Any] = None, *, item: Optional[Dict] = None) -> str:
        """Tạo đường dẫn file cho image"""
        try:
            if item:
                folder_name = item.get('folder_name', 'default')
                image_url = request.url
                # Tạo tên file từ URL
                image_name = os.path.basename(urlparse(image_url).path)
                if not image_name:
                    # Nếu không có tên file, tạo từ hash
                    image_hash = hashlib.md5(image_url.encode()).hexdigest()
                    image_name = f"{image_hash}.jpg"
                return f"{folder_name}/images/{image_name}"
            return super().file_path(request, response, info, item=item)
        except Exception as e:
            logger.error(f"Error creating file path for image {request.url}: {str(e)}")
            return f"error_images/{hashlib.md5(request.url.encode()).hexdigest()}.jpg"


class MarkdownPipeline:
    """Pipeline để lưu content dưới dạng markdown"""
    
    def __init__(self) -> None:
        self.base_path: str = 'crawled_data'
        self.html2text_handler: html2text.HTML2Text = html2text.HTML2Text()
        self.html2text_handler.ignore_links = False
        self.html2text_handler.ignore_images = False
        self.html2text_handler.ignore_emphasis = False
        self.html2text_handler.body_width = 0  # No wrapping
        
    def open_spider(self, spider: Any) -> None:
        """Tạo folder khi bắt đầu crawl"""
        try:
            os.makedirs(self.base_path, exist_ok=True)
            logger.info(f"Initialized crawl data directory: {self.base_path}")
        except Exception as e:
            logger.error(f"Failed to create base directory {self.base_path}: {str(e)}")
            raise
        
    def process_item(self, item: WebCrawlerItem, spider: Any) -> WebCrawlerItem:
        """Xử lý và lưu item"""
        try:
            folder_name = item.get('folder_name', 'default')
            folder_path = os.path.join(self.base_path, folder_name)
            os.makedirs(folder_path, exist_ok=True)
            
            # 1. Lưu file HTML gốc (full_content.html)
            full_html_file = os.path.join(folder_path, 'full_content.html')
            try:
                with open(full_html_file, 'w', encoding='utf-8') as f:
                    f.write(item.get('content', ''))
                logger.info(f"Saved full HTML content: {full_html_file}")
            except Exception as e:
                logger.error(f"Failed to write full HTML file {full_html_file}: {str(e)}")
            
            # 2. Lưu file HTML đã clean (content.html) - chỉ main content
            content_html_file = os.path.join(folder_path, 'content.html')
            try:
                soup = BeautifulSoup(item.get('content', ''), 'html.parser')
                # Remove unwanted tags
                for tag in soup(['script', 'style', 'nav', 'footer', 'header', 'aside', 'noscript']):
                    tag.decompose()
                # Try to find main content
                main_content = soup.find('main') or soup.find('article') or soup.find('div', {'id': 'content'}) or soup.find('body') or soup
                with open(content_html_file, 'w', encoding='utf-8') as f:
                    f.write(str(main_content))
                logger.info(f"Saved cleaned HTML content: {content_html_file}")
            except Exception as e:
                logger.error(f"Failed to write cleaned HTML file {content_html_file}: {str(e)}")
            
            # 3. Lưu full_content.md (full page converted via html2text)
            full_md_file = os.path.join(folder_path, 'full_content.md')
            try:
                full_markdown = f"# {item.get('title', 'Untitled')}\n\n"
                full_markdown += f"**URL:** {item['url']}\n\n"
                full_markdown += "---\n\n"
                full_markdown += self.html2text_handler.handle(item.get('content', ''))
                
                with open(full_md_file, 'w', encoding='utf-8') as f:
                    f.write(full_markdown)
                logger.info(f"Saved full markdown content: {full_md_file}")
            except Exception as e:
                logger.error(f"Failed to write full markdown file {full_md_file}: {str(e)}")
            
            # 4. Lưu content.md (processed main content only)
            md_file = os.path.join(folder_path, 'content.md')
            markdown_content = f"# {item.get('title', 'Untitled')}\n\n"
            markdown_content += f"**URL:** {item['url']}\n\n"
            markdown_content += "---\n\n"
            markdown_content += item.get('markdown', '')
            
            # Thêm thông tin về images
            if item.get('images'):
                markdown_content += "\n\n## Downloaded Images\n\n"
                for img in item['images']:
                    try:
                        img_path = img['path']
                        markdown_content += f"![Image]({img_path})\n\n"
                    except KeyError:
                        logger.warning(f"Image data missing 'path' key: {img}")
            
            try:
                with open(md_file, 'w', encoding='utf-8') as f:
                    f.write(markdown_content)
                logger.info(f"Saved markdown content: {md_file}")
            except Exception as e:
                logger.error(f"Failed to write markdown file {md_file}: {str(e)}")
                raise
            
            # 5. Lưu metadata
            metadata_file = os.path.join(folder_path, 'metadata.json')
            metadata: Dict[str, Any] = {
                'url': item['url'],
                'title': item.get('title', ''),
                'folder': folder_name,
                'files': {
                    'full_html': 'full_content.html',
                    'html': 'content.html',
                    'full_markdown': 'full_content.md',
                    'markdown': 'content.md',
                    'metadata': 'metadata.json'
                },
                'images_count': len(item.get('images', []))
            }
            try:
                with open(metadata_file, 'w', encoding='utf-8') as f:
                    json.dump(metadata, f, ensure_ascii=False, indent=2)
                logger.info(f"Saved metadata: {metadata_file}")
            except Exception as e:
                logger.error(f"Failed to write metadata file {metadata_file}: {str(e)}")
            
            logger.success(f"Saved: {item['url']} -> {folder_path}")
            return item
            
        except Exception as e:
            logger.error(f"Failed to process item {item.get('url', 'unknown')}: {str(e)}")
            raise


class WebsiteCrawlerSpider(CrawlSpider):
    """Spider để crawl toàn bộ website với recursive link following"""
    name: str = 'website_crawler'
    
    # Note: ITEM_PIPELINES will be set dynamically in crawl_website()
    custom_settings: Dict[str, Any] = {
        # Tối ưu hiệu suất
        'CONCURRENT_REQUESTS': 16,
        'CONCURRENT_REQUESTS_PER_DOMAIN': 8,
        'DOWNLOAD_DELAY': 0.5,  # Delay giữa các request
        
        # Image pipeline - will be overridden
        'IMAGES_STORE': 'crawled_data',
        
        # User agent
        'USER_AGENT': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        
        # Log
        'LOG_LEVEL': 'INFO',
        
        # Depth limit (số lớp link tối đa)
        'DEPTH_LIMIT': 3,
        
        # Timeout
        'DOWNLOAD_TIMEOUT': 30,
        
        # Follow redirects
        'REDIRECT_ENABLED': True,
        'REDIRECT_MAX_TIMES': 5,
    }
    
    def __init__(self, start_url: Optional[str] = None, domain: Optional[str] = None, 
                 max_depth: int = 3, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        
        if not start_url:
            raise ValueError("Cần cung cấp start_url")
        
        self.start_urls: List[str] = [start_url]
        
        # Set to track visited URLs within this spider instance
        self.visited_urls_local: Set[str] = set()
        
        # Tự động xác định domain nếu không được cung cấp
        if domain:
            self.allowed_domains: List[str] = [domain]
        else:
            parsed = urlparse(start_url)
            self.allowed_domains = [parsed.netloc]
        
        # Set depth limit
        self.custom_settings['DEPTH_LIMIT'] = int(max_depth)
        
        # Configure duplicate filter to use both Scrapy's built-in and our custom filter
        self.custom_settings['DUPEFILTER_CLASS'] = 'scrapy.dupefilters.RFPDupeFilter'
        
        # Rules để follow links - recursive crawling
        self.rules = (
            Rule(
                LinkExtractor(
                    allow_domains=self.allowed_domains,
                    deny_extensions=['pdf', 'zip', 'exe', 'dmg', 'jpg', 'jpeg', 'png', 'gif', 'mp4', 'mp3', 'doc', 'docx', 'xls', 'xlsx'],
                    unique=True,
                ),
                callback='parse_page',
                follow=True,  # Follow links from parsed pages
                process_links='process_links',  # Custom link processor
            ),
        )
        super()._compile_rules()
        
        logger.info(f"Spider initialized for {start_url} with max_depth={max_depth}")
    
    def process_links(self, links: List[Any]) -> List[Any]:
        """Process and filter links before following"""
        filtered_links = []
        for link in links:
            # Skip already visited URLs
            if link.url not in visited_urls and link.url not in self.visited_urls_local:
                # Skip URLs with fragments or query params that might cause duplicates
                parsed = urlparse(link.url)
                clean_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
                if clean_url not in visited_urls and clean_url not in self.visited_urls_local:
                    filtered_links.append(link)
        
        logger.debug(f"Filtered {len(links)} links to {len(filtered_links)} unique links")
        return filtered_links
    
    def parse_start_url(self, response: Response) -> Generator[WebCrawlerItem, None, None]:
        """Parse the start URL - CrawlSpider requires this to process start_urls"""
        return self.parse_page(response)
    
    def parse_page(self, response: Response) -> Generator[WebCrawlerItem, None, None]:
        """Parse từng trang"""
        try:
            # Check if URL has been visited (deduplication across spider runs)
            if response.url in visited_urls or response.url in self.visited_urls_local:
                logger.debug(f"Skipping duplicate URL: {response.url}")
                return
            
            # Mark URL as visited
            visited_urls.add(response.url)
            self.visited_urls_local.add(response.url)
            
            logger.info(f"Processing: {response.url}")
            
            # Tạo folder name từ URL
            folder_name = self._create_folder_name(response.url)
            
            # Extract title
            title: str = 'Untitled'
            try:
                title = response.css('title::text').get() or ''
                if not title:
                    title = response.css('h1::text').get() or ''
                if not title:
                    title = 'Untitled'
                title = title.strip()
            except Exception as e:
                logger.warning(f"Failed to extract title from {response.url}: {str(e)}")
            
            # Parse HTML to BeautifulSoup
            markdown_content: str = ""
            try:
                soup = BeautifulSoup(response.text, 'html.parser')
                
                # Remove script, style tags
                for tag in soup(['script', 'style', 'nav', 'footer', 'header', 'aside', 'noscript']):
                    tag.decompose()
                
                # Convert to markdown
                markdown_content = md(str(soup), heading_style="ATX")
            except Exception as e:
                logger.error(f"Failed to parse HTML for {response.url}: {str(e)}")
                markdown_content = "Error parsing content"
            
            # Extract image URLs
            image_urls: List[str] = []
            try:
                for img in response.css('img::attr(src)').getall():
                    img_url = response.urljoin(img)
                    if img_url.startswith('http'):
                        image_urls.append(img_url)
                logger.debug(f"Found {len(image_urls)} images in {response.url}")
            except Exception as e:
                logger.warning(f"Failed to extract images from {response.url}: {str(e)}")
            
            # Tạo item
            item = WebCrawlerItem()
            item['url'] = response.url
            item['title'] = title
            item['content'] = response.text
            item['markdown'] = markdown_content
            item['image_urls'] = image_urls
            item['folder_name'] = folder_name
            
            yield item
            
        except Exception as e:
            logger.error(f"Error parsing {response.url}: {str(e)}", exc_info=True)
    
    def _create_folder_name(self, url: str) -> str:
        """Tạo tên folder từ URL"""
        try:
            parsed = urlparse(url)
            path = parsed.path.strip('/')
            
            if not path:
                path = 'index'
            
            # Clean path
            path = re.sub(r'[^\w\-_]', '_', path)
            path = path[:100]  # Giới hạn độ dài
            
            # Thêm hash để tránh trùng lặp
            url_hash = hashlib.md5(url.encode()).hexdigest()[:8]
            
            return f"{path}_{url_hash}"
        except Exception as e:
            logger.error(f"Failed to create folder name for {url}: {str(e)}")
            # Fallback to just hash
            return hashlib.md5(url.encode()).hexdigest()[:16]


# ==================== CÁCH SỬ DỤNG ====================

def crawl_website(url: str, max_depth: int = 3) -> Dict[str, Any]:
    """
    Hàm chính để crawl website
    
    Args:
        url: URL của website cần crawl
        max_depth: Độ sâu tối đa (số lớp link)
    
    Returns:
        dict: Status and results of the crawl operation
    """
    try:
        from scrapy.crawler import CrawlerProcess
        from scrapy.utils.project import get_project_settings
        
        logger.info("="*60)
        logger.info(f"Starting crawl: {url}")
        logger.info(f"Max depth: {max_depth}")
        logger.info("="*60)
        
        # Tạo settings
        settings = get_project_settings()
        
        # Determine correct module path for pipelines
        # When run directly: __main__, when imported: base_web_crawler
        module_name = __name__ if __name__ != '__main__' else 'base_web_crawler'
        
        settings.update({
            'ITEM_PIPELINES': {
                f'{module_name}.CustomImagesPipeline': 1,
                f'{module_name}.MarkdownPipeline': 300,
            },
            'IMAGES_STORE': 'crawled_data',
            'LOG_LEVEL': 'INFO',
            'LOG_ENABLED': True,
        })
        
        # Khởi tạo crawler
        process = CrawlerProcess(settings)
        
        # Parse domain từ URL
        parsed = urlparse(url)
        domain = parsed.netloc
        
        if not domain:
            logger.error(f"Invalid URL format: {url}")
            return {"status": "error", "message": "Invalid URL format"}
        
        logger.info(f"Domain: {domain}")
        
        # Chạy spider
        process.crawl(
            WebsiteCrawlerSpider,
            start_url=url,
            domain=domain,
            max_depth=max_depth
        )
        
        process.start()
        
        logger.success("="*60)
        logger.success("Crawl completed! Data saved to: crawled_data/")
        logger.success("="*60)
        
        return {
            "status": "success",
            "message": "Crawl completed successfully",
            "url": url,
            "data_location": "crawled_data/"
        }
        
    except Exception as e:
        logger.error(f"Failed to crawl {url}: {str(e)}", exc_info=True)
        return {
            "status": "error",
            "message": str(e),
            "url": url
        }


if __name__ == "__main__":
    """
    Chạy trực tiếp từ command line:
    python base_web_crawler.py <URL> [max_depth]
    
    Hoặc import và sử dụng:
    from base_web_crawler import crawl_website
    crawl_website('https://example.com', max_depth=2)
    """
    
    import sys
    
    # Configure loguru
    logger.remove()  # Remove default handler
    logger.add(
        sys.stderr,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
        level="INFO"
    )
    logger.add(
        "logs/crawler_{time:YYYY-MM-DD}.log",
        rotation="500 MB",
        retention="10 days",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
        level="DEBUG"
    )
    
    if len(sys.argv) > 1:
        try:
            url = sys.argv[1]
            depth = int(sys.argv[2]) if len(sys.argv) > 2 else 3
            
            result = crawl_website(url, max_depth=depth)
            
            if result["status"] == "error":
                logger.error(f"Crawl failed: {result['message']}")
                sys.exit(1)
                
        except ValueError as e:
            logger.error(f"Invalid depth value: {sys.argv[2] if len(sys.argv) > 2 else 'N/A'}")
            sys.exit(1)
        except Exception as e:
            logger.error(f"Unexpected error: {str(e)}", exc_info=True)
            sys.exit(1)
    else:
        logger.info("Usage:")
        logger.info("  python base_web_crawler.py <URL> [max_depth]")
        logger.info("\nExample:")
        logger.info("  python base_web_crawler.py https://example.com 2")