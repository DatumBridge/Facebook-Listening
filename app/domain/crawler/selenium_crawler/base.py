"""
Advanced Web Crawler - Hỗ trợ Authentication & Facebook
==========================================================

Yêu cầu cài đặt:
pip install selenium scrapy requests beautifulsoup4 markdownify pillow webdriver-manager facebook-sdk loguru html2text

Tính năng:
1. Crawl website thông thường (Scrapy)
2. Crawl với Cookie/Authentication (Selenium)
3. Crawl Facebook Pages (Graph API)
4. Lưu markdown + images vào subfolder
"""

import os
import re
import json
import time
import pickle
import hashlib
from pathlib import Path
from urllib.parse import urlparse, urljoin
from typing import List, Dict, Optional, Any, Set

# Scrapy imports
import scrapy
from scrapy.spiders import CrawlSpider, Rule
from scrapy.linkextractors import LinkExtractor
from scrapy.crawler import CrawlerProcess

# Selenium imports
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.remote.webdriver import WebDriver
from webdriver_manager.chrome import ChromeDriverManager

# BeautifulSoup & Markdown
from bs4 import BeautifulSoup
from markdownify import markdownify as md

# Requests
import requests

# Logging
from loguru import logger

# html2text for full content conversion
import html2text


# ==================== PHẦN 1: SELENIUM CRAWLER VỚI AUTHENTICATION ====================

class SeleniumCrawler:
    """
    Crawler sử dụng Selenium - Hỗ trợ Cookie và Authentication
    Phù hợp cho: Facebook, các trang yêu cầu login
    """
    
    def __init__(self, cookies_file: Optional[str] = None, headless: bool = True) -> None:
        """
        Args:
            cookies_file: Đường dẫn file lưu cookies (pickle format)
            headless: Chạy ẩn browser (True) hoặc hiển thị (False)
        """
        self.cookies_file: Optional[str] = cookies_file
        self.headless: bool = headless
        self.driver: Optional[WebDriver] = None
        self.output_dir: str = 'crawled_data_selenium'
        
        # Initialize html2text handler
        self.html2text_handler: html2text.HTML2Text = html2text.HTML2Text()
        self.html2text_handler.ignore_links = False
        self.html2text_handler.ignore_images = False
        self.html2text_handler.ignore_emphasis = False
        self.html2text_handler.body_width = 0  # No wrapping
        
    def init_driver(self) -> None:
        """Khởi tạo Selenium WebDriver"""
        chrome_options: Options = Options()
        
        if self.headless:
            chrome_options.add_argument('--headless')
        
        # Tối ưu hiệu suất
        chrome_options.add_argument('--disable-gpu')
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--disable-blink-features=AutomationControlled')
        
        # User agent
        chrome_options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')
        
        # Khởi tạo driver
        service: Service = Service(ChromeDriverManager().install())
        self.driver = webdriver.Chrome(service=service, options=chrome_options)
        self.driver.maximize_window()
        
        logger.success("Selenium WebDriver đã sẵn sàng")
    
    def save_cookies(self, domain: str = "facebook.com") -> None:
        """
        Lưu cookies sau khi login thủ công
        
        Args:
            domain: Domain để lưu cookies (vd: facebook.com)
        """
        if not self.driver:
            self.init_driver()
        
        logger.info("="*60)
        logger.info("🔐 HƯỚNG DẪN SAVE COOKIES:")
        logger.info("="*60)
        logger.info(f"1. Browser sẽ mở trong 60 giây")
        logger.info(f"2. Hãy đăng nhập vào {domain}")
        logger.info(f"3. Sau khi đăng nhập xong, đợi script tự động lưu cookies")
        logger.info("="*60)
        
        # Mở trang login
        self.driver.get(f"https://{domain}")
        
        # Đợi user login (60 giây)
        time.sleep(60)
        
        # Lưu cookies
        cookies: List[Dict[str, Any]] = self.driver.get_cookies()
        
        if not self.cookies_file:
            self.cookies_file = f"cookies_{domain.replace('.', '_')}.pkl"
        
        with open(self.cookies_file, 'wb') as f:
            pickle.dump(cookies, f)
        
        logger.success(f"Đã lưu {len(cookies)} cookies vào: {self.cookies_file}")
        self.driver.quit()
    
    def load_cookies(self, url: str) -> bool:
        """Load cookies từ file"""
        if not self.cookies_file or not os.path.exists(self.cookies_file):
            logger.warning("Không tìm thấy file cookies")
            return False
        
        # Mở trang trước để set cookies
        self.driver.get(url)
        time.sleep(2)
        
        # Load cookies
        with open(self.cookies_file, 'rb') as f:
            cookies: List[Dict[str, Any]] = pickle.load(f)
        
        for cookie in cookies:
            try:
                self.driver.add_cookie(cookie)
            except Exception:
                pass
        
        logger.info(f"Đã load cookies từ: {self.cookies_file}")
        
        # Refresh để áp dụng cookies
        self.driver.refresh()
        time.sleep(2)
        return True
    
    def crawl_with_auth(self, start_url: str, max_pages: int = 10, 
                        use_cookies: bool = True, scroll_count: int = 3) -> None:
        """
        Crawl website với authentication
        
        Args:
            start_url: URL bắt đầu
            max_pages: Số trang tối đa
            use_cookies: Sử dụng cookies hay không
            scroll_count: Số lần scroll xuống (cho Facebook/infinite scroll)
        """
        if not self.driver:
            self.init_driver()
        
        # Load cookies nếu có
        if use_cookies and self.cookies_file:
            self.load_cookies(start_url)
        
        visited_urls: Set[str] = set()
        urls_to_visit: List[str] = [start_url]
        
        logger.info("="*60)
        logger.info(f"🚀 Bắt đầu crawl: {start_url}")
        logger.info("="*60)
        
        while urls_to_visit and len(visited_urls) < max_pages:
            url: str = urls_to_visit.pop(0)
            
            if url in visited_urls:
                continue
            
            logger.info(f"📄 Crawling: {url}")
            
            try:
                self.driver.get(url)
                time.sleep(3)
                
                # Scroll xuống (cho infinite scroll pages)
                for _ in range(scroll_count):
                    self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                    time.sleep(2)
                
                # Lấy HTML
                html_content: str = self.driver.page_source
                soup: BeautifulSoup = BeautifulSoup(html_content, 'html.parser')
                
                # Lưu nội dung
                self._save_page_content(url, soup, html_content)
                
                # Tìm links mới
                if len(visited_urls) < max_pages:
                    new_links: List[str] = self._extract_links(url, soup)
                    urls_to_visit.extend(new_links)
                
                visited_urls.add(url)
                
            except Exception as e:
                logger.error(f"Error crawling {url}: {str(e)}")
        
        logger.success("="*60)
        logger.success(f"Hoàn tất! Đã crawl {len(visited_urls)} trang")
        logger.info(f"📁 Dữ liệu: {self.output_dir}/")
        logger.success("="*60)
        
        self.driver.quit()
    
    def _save_page_content(self, url: str, soup: BeautifulSoup, raw_html: str) -> None:
        """Lưu nội dung trang với full_content.html và full_content.md"""
        # Tạo folder name
        folder_name: str = self._create_folder_name(url)
        folder_path: str = os.path.join(self.output_dir, folder_name)
        os.makedirs(folder_path, exist_ok=True)
        os.makedirs(os.path.join(folder_path, 'images'), exist_ok=True)
        
        # Extract title
        title_tag = soup.find('title')
        title: str = title_tag.text.strip() if title_tag else 'Untitled'
        
        # 1. Lưu full_content.html (raw HTML)
        try:
            with open(os.path.join(folder_path, 'full_content.html'), 'w', encoding='utf-8') as f:
                f.write(raw_html)
            logger.info(f"Saved: {folder_path}/full_content.html")
        except Exception as e:
            logger.error(f"Failed to save full_content.html: {str(e)}")
        
        # 2. Lưu full_content.md (full page via html2text)
        try:
            full_markdown: str = f"# {title}\n\n**URL:** {url}\n\n---\n\n"
            full_markdown += self.html2text_handler.handle(raw_html)
            with open(os.path.join(folder_path, 'full_content.md'), 'w', encoding='utf-8') as f:
                f.write(full_markdown)
            logger.info(f"Saved: {folder_path}/full_content.md")
        except Exception as e:
            logger.error(f"Failed to save full_content.md: {str(e)}")
        
        # 3. Remove unwanted tags for clean content
        for tag in soup(['script', 'style', 'nav', 'footer', 'header', 'aside', 'noscript']):
            tag.decompose()
        
        # 4. Lưu content.html (cleaned HTML)
        try:
            with open(os.path.join(folder_path, 'content.html'), 'w', encoding='utf-8') as f:
                f.write(str(soup))
            logger.info(f"Saved: {folder_path}/content.html")
        except Exception as e:
            logger.error(f"Failed to save content.html: {str(e)}")
        
        # 5. Convert to markdown and save content.md
        markdown_content: str = f"# {title}\n\n**URL:** {url}\n\n---\n\n"
        markdown_content += md(str(soup), heading_style="ATX")
        
        with open(os.path.join(folder_path, 'content.md'), 'w', encoding='utf-8') as f:
            f.write(markdown_content)
        
        # Download images
        self._download_images(soup, folder_path, url)
        
        # 6. Lưu metadata
        metadata: Dict[str, Any] = {
            'url': url,
            'title': title,
            'folder': folder_name,
            'files': {
                'full_html': 'full_content.html',
                'full_markdown': 'full_content.md',
                'html': 'content.html',
                'markdown': 'content.md',
                'metadata': 'metadata.json'
            }
        }
        with open(os.path.join(folder_path, 'metadata.json'), 'w', encoding='utf-8') as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2)
        
        logger.success(f"Saved page: {folder_path}")
    
    def _download_images(self, soup: BeautifulSoup, folder_path: str, base_url: str) -> None:
        """Download images"""
        images_dir: str = os.path.join(folder_path, 'images')
        
        img_tags = soup.find_all('img')
        for idx, img in enumerate(img_tags):
            try:
                img_url: Optional[str] = img.get('src') or img.get('data-src')
                if not img_url:
                    continue
                
                # Convert to absolute URL
                img_url = urljoin(base_url, img_url)
                
                if not img_url.startswith('http'):
                    continue
                
                # Download
                response = requests.get(img_url, timeout=10)
                if response.status_code == 200:
                    ext: str = os.path.splitext(urlparse(img_url).path)[1] or '.jpg'
                    filename: str = f"image_{idx}{ext}"
                    filepath: str = os.path.join(images_dir, filename)
                    
                    with open(filepath, 'wb') as f:
                        f.write(response.content)
            except Exception:
                pass
    
    def _extract_links(self, base_url: str, soup: BeautifulSoup) -> List[str]:
        """Extract links từ page"""
        links: List[str] = []
        base_domain: str = urlparse(base_url).netloc
        
        for a_tag in soup.find_all('a', href=True):
            href: str = a_tag['href']
            full_url: str = urljoin(base_url, href)
            
            # Chỉ lấy links cùng domain
            if urlparse(full_url).netloc == base_domain:
                links.append(full_url)
        
        return list(set(links))[:10]  # Giới hạn 10 links mới
    
    def _create_folder_name(self, url: str) -> str:
        """Tạo tên folder từ URL"""
        parsed = urlparse(url)
        path: str = parsed.path.strip('/')
        
        if not path:
            path = 'index'
        
        path = re.sub(r'[^\w\-_]', '_', path)
        path = path[:100]
        
        url_hash: str = hashlib.md5(url.encode()).hexdigest()[:8]
        return f"{path}_{url_hash}"