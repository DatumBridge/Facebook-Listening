# ==================== FACEBOOK SELENIUM CRAWLER ====================
"""
Facebook Selenium Crawler - Crawl Facebook profiles, pages, groups, posts
Requires authentication via cookies or manual login.

Yêu cầu:
pip install selenium webdriver-manager beautifulsoup4 markdownify loguru html2text
"""

import os
import re
import json
import time
import pickle
import hashlib
from urllib.parse import urlparse, urljoin
from typing import List, Dict, Optional, Any, Set, Tuple

# Selenium imports
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from webdriver_manager.chrome import ChromeDriverManager

# BeautifulSoup & Markdown
from bs4 import BeautifulSoup, Tag
from markdownify import markdownify as md

# Logging
from loguru import logger

# html2text for full content conversion
import html2text


from domain.crawler.base import BaseFacebookCrawler

class FacebookSeleniumCrawler(BaseFacebookCrawler):
    """
    Crawler chuyên biệt cho Facebook - Hỗ trợ Pages, Profiles, Groups
    Sử dụng Selenium với Authentication
    """
    
    # Facebook URL patterns
    FB_PATTERNS = {
        'profile': r'facebook\.com/(?!groups|pages|watch|marketplace|gaming|events)([a-zA-Z0-9.]+)/?$',
        'profile_id': r'facebook\.com/profile\.php\?id=(\d+)',
        'page': r'facebook\.com/(?:pages/[^/]+/)?([a-zA-Z0-9.]+)/?$',
        'group': r'facebook\.com/groups/([a-zA-Z0-9._]+)',
        'post': r'facebook\.com/.+/posts/(\d+)',
        'photo': r'facebook\.com/photo',
        'video': r'facebook\.com/watch',
    }
    
    def __init__(self, cookies_file: Optional[str] = None, headless: bool = False) -> None:
        """
        Args:
            cookies_file: File lưu cookies Facebook (pickle format)
            headless: Chạy ẩn browser hay không (mặc định False để login)
        """
        self.cookies_file: str = cookies_file or 'cookies_facebook_com.pkl'
        self.headless: bool = headless
        self.driver: Optional[WebDriver] = None
        self.output_dir: str = 'crawled_data_facebook'
        self.is_logged_in: bool = False
        
        # Initialize html2text handler
        self.html2text_handler: html2text.HTML2Text = html2text.HTML2Text()
        self.html2text_handler.ignore_links = False
        self.html2text_handler.ignore_images = False
        self.html2text_handler.ignore_emphasis = False
        self.html2text_handler.body_width = 0  # No wrapping
        
    def init_driver(self) -> None:
        """Khởi tạo Selenium WebDriver với cấu hình tối ưu cho Facebook"""
        chrome_options = Options()
        
        if self.headless:
            chrome_options.add_argument('--headless=new')
        
        # Cấu hình chống phát hiện bot
        chrome_options.add_argument('--disable-blink-features=AutomationControlled')
        chrome_options.add_experimental_option('excludeSwitches', ['enable-automation'])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        
        # Tối ưu hiệu suất
        chrome_options.add_argument('--disable-gpu')
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--disable-notifications')
        chrome_options.add_argument('--disable-popup-blocking')
        
        # User agent giống browser thật
        chrome_options.add_argument(
            'user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
            'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        )
        
        # Window size
        chrome_options.add_argument('--window-size=1920,1080')
        
        # Khởi tạo driver
        service: Service = Service(ChromeDriverManager().install())
        self.driver = webdriver.Chrome(service=service, options=chrome_options)
        
        # Chống phát hiện Selenium
        self.driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {
            'source': '''
                Object.defineProperty(navigator, 'webdriver', {
                    get: () => undefined
                })
            '''
        })
        
        logger.success("Facebook WebDriver đã sẵn sàng")
    
    def login_and_save_cookies(self, email: Optional[str] = None, password: Optional[str] = None, 
                                wait_time: int = 60) -> None:
        """
        Đăng nhập Facebook và lưu cookies
        
        Args:
            email: Email đăng nhập (nếu không có sẽ đợi login thủ công)
            password: Password (nếu không có sẽ đợi login thủ công)
            wait_time: Thời gian đợi login thủ công (giây)
        """
        if not self.driver:
            self.init_driver()
        
        logger.info("="*60)
        logger.info("🔐 ĐĂNG NHẬP FACEBOOK")
        logger.info("="*60)
        
        self.driver.get('https://www.facebook.com/')
        time.sleep(3)
        
        if email and password:
            # Tự động điền thông tin đăng nhập
            try:
                logger.info("→ Đang điền thông tin đăng nhập...")
                
                # Điền email
                email_field: WebElement = WebDriverWait(self.driver, 10).until(
                    EC.presence_of_element_located((By.ID, 'email'))
                )
                email_field.clear()
                email_field.send_keys(email)
                
                # Điền password
                pass_field: WebElement = self.driver.find_element(By.ID, 'pass')
                pass_field.clear()
                pass_field.send_keys(password)
                
                # Click đăng nhập
                login_btn: WebElement = self.driver.find_element(By.NAME, 'login')
                login_btn.click()
                
                logger.info("→ Đang đợi đăng nhập...")
                time.sleep(10)
                
                # Kiểm tra có yêu cầu 2FA không
                if 'checkpoint' in self.driver.current_url or 'two_step_verification' in self.driver.current_url:
                    logger.warning("Yêu cầu xác thực 2 bước!")
                    logger.info(f"→ Vui lòng hoàn tất 2FA trong {wait_time} giây...")
                    time.sleep(wait_time)
                    
            except Exception as e:
                logger.warning(f"Lỗi điền thông tin: {str(e)}")
                logger.info(f"→ Vui lòng đăng nhập thủ công trong {wait_time} giây...")
                time.sleep(wait_time)
        else:
            logger.info(f"→ Vui lòng đăng nhập thủ công trong {wait_time} giây...")
            logger.info("→ Sau khi đăng nhập xong, cookies sẽ tự động được lưu")
            time.sleep(wait_time)
        
        if self._check_logged_in():
            # Lưu cookies
            cookies: List[Dict[str, Any]] = self.driver.get_cookies()
            with open(self.cookies_file, 'wb') as f:
                pickle.dump(cookies, f)
            
            logger.success(f"Đăng nhập thành công!")
            logger.info(f"Đã lưu {len(cookies)} cookies vào: {self.cookies_file}")
            self.is_logged_in = True
        else:
            logger.error("Đăng nhập thất bại hoặc chưa hoàn tất")

    def login(self, email: Optional[str] = None, password: Optional[str] = None, wait_time: int = 60) -> dict:
        """Adapter for BaseFacebookCrawler.login"""
        try:
            self.login_and_save_cookies(email, password, wait_time)
            if self.is_logged_in:
                return {"status": "success", "message": "Login successful"}
            else:
                return {"status": "failed", "message": "Login failed"}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    
    def load_cookies(self) -> bool:
        """Load cookies từ file"""
        if not os.path.exists(self.cookies_file):
            logger.warning(f"Không tìm thấy file cookies: {self.cookies_file}")
            return False
        
        if not self.driver:
            self.init_driver()
        
        # Mở Facebook trước để set cookies
        self.driver.get('https://www.facebook.com/')
        time.sleep(2)
        
        # Load cookies
        try:
            with open(self.cookies_file, 'rb') as f:
                cookies: List[Dict[str, Any]] = pickle.load(f)
            
            for cookie in cookies:
                try:
                    # Xử lý sameSite attribute
                    if 'sameSite' in cookie and cookie['sameSite'] not in ['Strict', 'Lax', 'None']:
                        cookie['sameSite'] = 'Lax'
                    self.driver.add_cookie(cookie)
                except Exception:
                    pass
            
            logger.info(f"Đã load {len(cookies)} cookies")
            
            # Refresh và kiểm tra
            self.driver.refresh()
            time.sleep(3)
            
            if self._check_logged_in():
                logger.success("Đã đăng nhập bằng cookies!")
                self.is_logged_in = True
                return True
            else:
                logger.warning("Cookies đã hết hạn, cần đăng nhập lại")
                return False
                
        except Exception as e:
            logger.error(f"Lỗi load cookies: {str(e)}")
            return False
    
    def _check_logged_in(self) -> bool:
        """Kiểm tra đã đăng nhập Facebook chưa"""
        try:
            # Kiểm tra các element chỉ có khi đã login
            indicators = [
                '//div[@aria-label="Your profile"]',
                '//div[@aria-label="Account"]', 
                '//a[contains(@href, "/me/")]',
                '//div[@role="navigation"]//a[contains(@href, "profile")]',
            ]
            
            for xpath in indicators:
                try:
                    self.driver.find_element(By.XPATH, xpath)
                    return True
                except:
                    pass
            
            # Kiểm tra URL
            if 'login' not in self.driver.current_url and 'checkpoint' not in self.driver.current_url:
                # Thử tìm form đăng nhập
                try:
                    self.driver.find_element(By.ID, 'email')
                    return False  # Còn form login = chưa đăng nhập
                except:
                    return True  # Không có form login = đã đăng nhập
            
            return False
            
        except Exception:
            return False
    
    def _detect_url_type(self, url: str) -> str:
        """Xác định loại URL Facebook"""
        for url_type, pattern in self.FB_PATTERNS.items():
            if re.search(pattern, url):
                return url_type
        return 'unknown'
    
    def _ensure_logged_in(self) -> None:
        """Đảm bảo đã đăng nhập trước khi crawl"""
        if not self.driver:
            self.init_driver()
        
        if not self.is_logged_in:
            if not self.load_cookies():
                logger.warning("Cần đăng nhập Facebook trước!")
                logger.info("Gọi login_and_save_cookies() để đăng nhập")
                self.login_and_save_cookies()
                raise Exception("Chưa đăng nhập Facebook")
    
    def crawl_post_enhanced(self, post_url: str, crawl_comments: bool = True, 
                            max_comments: int = 100, use_vision: bool = True) -> Optional[Dict[str, Any]]:
        """
        Crawl một Facebook Post với dữ liệu cải tiến.
        
        Enhanced version of crawl_post with:
        - Reaction details by type (like, love, haha, wow, sad, angry)
        - Share count
        - All comments (expandable)
        - Clean content extraction
        - Vision-based extraction using LLM (optional)
        - Sentiment analysis
        
        Args:
            post_url: URL của post
            crawl_comments: Có crawl comments không
            max_comments: Số comments tối đa (0 = không giới hạn, default 100)
            use_vision: Sử dụng vision extraction với LLM (default True)
        """
        self._ensure_logged_in()
        
        logger.info("="*60)
        logger.info(f"📝 Crawl Facebook Post (Enhanced)")
        logger.info(f"URL: {post_url}")
        logger.info(f"Use Vision: {use_vision}")
        logger.info("="*60)
        
        folder_name: str = self._create_folder_name(post_url)
        folder_path: str = os.path.join(self.output_dir, folder_name)
        os.makedirs(folder_path, exist_ok=True)
        os.makedirs(os.path.join(folder_path, 'images'), exist_ok=True)
        
        try:
            # Load post page
            self.driver.get(post_url)
            time.sleep(4)
            
            # Try vision extraction first if enabled
            if use_vision:
                try:
                    logger.info("Attempting vision-based extraction...")
                    
                    # Take screenshot
                    screenshot_path = self._take_post_screenshot(folder_path)
                    
                    # Crawl comments first (needed for vision extraction)
                    comments = []
                    if crawl_comments:
                        comments = self._crawl_all_comments(max_comments=max_comments)
                    
                    # Try vision extraction
                    if screenshot_path:
                        import sys
                        from pathlib import Path
                        # Add parent directory to path for imports
                        sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))
                        from app.domain.processor.selenium_processor.facebook_vision_extractor import FacebookVisionExtractor
                        
                        extractor = FacebookVisionExtractor()
                        vision_data = extractor.extract_from_screenshot(screenshot_path, comments)
                        
                        if vision_data:
                            # Combine vision data with comments and other data
                            post_data: Dict[str, Any] = {
                                'url': post_url,
                                'crawled_at': time.strftime('%Y-%m-%d %H:%M:%S'),
                                'author': vision_data.get('author', ''),
                                'timestamp': vision_data.get('timestamp', ''),
                                'content': vision_data.get('content', ''),
                                'reactions': vision_data.get('reactions', {
                                    'total': 0, 'like': 0, 'love': 0, 'haha': 0,
                                    'wow': 0, 'sad': 0, 'angry': 0
                                }),
                                'top_3_reactions': vision_data.get('top_3_reactions', []),
                                'shares_count': vision_data.get('shares_count', 0),
                                'comments_count': vision_data.get('comments_count', len(comments)),
                                'sentiment_analysis': vision_data.get('sentiment_analysis', 'neutral'),
                                'comments': comments,
                                'images': []
                            }
                            
                            # Extract images from HTML (vision doesn't extract image URLs)
                            soup = BeautifulSoup(self.driver.page_source, 'html.parser')
                            for img in soup.find_all('img'):
                                src = img.get('src', '')
                                if src and 'scontent' in src and src not in post_data['images']:
                                    post_data['images'].append(src)
                            
                            # Save data
                            self._save_post_data(folder_path, post_data)
                            
                            logger.success(f"Vision extraction successful! Dữ liệu: {folder_path}/")
                            return post_data
                        else:
                            logger.warning("Vision extraction failed, falling back to HTML parsing")
                    else:
                        logger.warning("Screenshot failed, falling back to HTML parsing")
                        
                except Exception as e:
                    logger.warning(f"Vision extraction error: {str(e)}, falling back to HTML parsing")
            
            # Fallback to HTML parsing method
            logger.info("Using HTML parsing method...")
            soup = BeautifulSoup(self.driver.page_source, 'html.parser')
            
            post_data: Dict[str, Any] = {
                'url': post_url,
                'crawled_at': time.strftime('%Y-%m-%d %H:%M:%S'),
                'author': self._extract_post_author(soup),
                'timestamp': self._extract_post_timestamp(soup),
                'content': self._extract_post_content_clean(soup),
                'reactions': self._extract_reaction_details(),
                'shares_count': self._extract_share_count(),
                'comments_count': 0,
                'comments': [],
                'images': [],
                'sentiment_analysis': 'neutral'  # Default for HTML parsing
            }
            
            # Extract images
            for img in soup.find_all('img'):
                src = img.get('src', '')
                if src and 'scontent' in src and src not in post_data['images']:
                    post_data['images'].append(src)
            
            # Crawl comments
            if crawl_comments:
                post_data['comments'] = self._crawl_all_comments(max_comments=max_comments)
                post_data['comments_count'] = len(post_data['comments'])
            
            # Save data
            self._save_post_data(folder_path, post_data)
            
            logger.success(f"Hoàn tất! Dữ liệu: {folder_path}/")
            
            return post_data
            
        except Exception as e:
            logger.error(f"Lỗi crawl post: {str(e)}", exc_info=True)
            return None

    def crawl_profile(self, profile_url: str, scroll_count: int = 10, 
                      crawl_posts: bool = True, crawl_about: bool = True) -> Optional[Dict[str, Any]]:
        """
        Crawl Facebook Profile/Page
        
        Args:
            profile_url: URL của profile (vd: https://facebook.com/username)
            scroll_count: Số lần scroll để load thêm posts
            crawl_posts: Có crawl posts không
            crawl_about: Có crawl thông tin About không
            
        Returns:
            Dict containing profile data or None if error
        """
        self._ensure_logged_in()
        
        logger.info("="*60)
        logger.info(f"📘 Crawl Facebook Profile/Page")
        logger.info(f"URL: {profile_url}")
        logger.info("="*60)
        
        # Tạo folder lưu dữ liệu
        folder_name: str = self._create_folder_name(profile_url)
        folder_path: str = os.path.join(self.output_dir, folder_name)
        os.makedirs(folder_path, exist_ok=True)
        os.makedirs(os.path.join(folder_path, 'images'), exist_ok=True)
        
        profile_data: Dict[str, Any] = {
            'url': profile_url,
            'type': 'profile',
            'crawled_at': time.strftime('%Y-%m-%d %H:%M:%S'),
            'name': '',
            'about': {},
            'posts': []
        }
        
        try:
            # Mở profile
            self.driver.get(profile_url)
            time.sleep(4)
            
            # Lấy tên profile
            profile_data['name'] = self._extract_profile_name()
            logger.info(f"Profile: {profile_data['name']}")
            
            # Crawl About
            if crawl_about:
                logger.info("→ Đang lấy thông tin About...")
                profile_data['about'] = self._crawl_profile_about(profile_url)
            
            # Crawl Posts
            if crawl_posts:
                logger.info(f"→ Đang crawl posts (scroll {scroll_count} lần)...")
                profile_data['posts'] = self._crawl_posts(scroll_count)
                logger.info(f"Đã crawl {len(profile_data['posts'])} posts")
            
            # Lưu dữ liệu
            self._save_profile_data(folder_path, profile_data)
            
            logger.success("="*60)
            logger.success(f"Hoàn tất! Dữ liệu: {folder_path}/")
            logger.success("="*60)
            
            return profile_data
            
        except Exception as e:
            logger.error(f"Lỗi crawl profile: {str(e)}")
            return None
    
    def crawl_group(self, group_url: str, scroll_count: int = 10,
                    crawl_about: bool = True, crawl_members: bool = False) -> Optional[Dict[str, Any]]:
        """
        Crawl Facebook Group
        
        Args:
            group_url: URL của group (vd: https://facebook.com/groups/groupid)
            scroll_count: Số lần scroll để load thêm posts
            crawl_about: Có crawl thông tin About không
            crawl_members: Có crawl danh sách members không (chậm)
            
        Returns:
            Dict containing group data or None if error
        """
        self._ensure_logged_in()
        
        logger.info("="*60)
        logger.info(f"👥 Crawl Facebook Group")
        logger.info(f"URL: {group_url}")
        logger.info("="*60)
        
        # Chuẩn hóa URL
        if not group_url.endswith('/'):
            group_url = group_url.rstrip('/')
        
        # Tạo folder lưu dữ liệu
        folder_name: str = self._create_folder_name(group_url)
        folder_path: str = os.path.join(self.output_dir, folder_name)
        os.makedirs(folder_path, exist_ok=True)
        os.makedirs(os.path.join(folder_path, 'images'), exist_ok=True)
        
        group_data: Dict[str, Any] = {
            'url': group_url,
            'type': 'group',
            'crawled_at': time.strftime('%Y-%m-%d %H:%M:%S'),
            'name': '',
            'about': {},
            'members_count': '',
            'posts': [],
            'members': []
        }
        
        try:
            # Mở group
            self.driver.get(group_url)
            time.sleep(4)
            
            # Lấy tên group
            group_data['name'] = self._extract_group_name()
            logger.info(f"Group: {group_data['name']}")
            
            # Lấy số members
            group_data['members_count'] = self._extract_members_count()
            logger.info(f"Members: {group_data['members_count']}")
            
            # Crawl About
            if crawl_about:
                logger.info("→ Đang lấy thông tin About...")
                group_data['about'] = self._crawl_group_about(group_url)
            
            # Crawl Posts
            logger.info(f"→ Đang crawl posts (scroll {scroll_count} lần)...")
            
            # Quay lại trang chính để crawl posts
            self.driver.get(group_url)
            time.sleep(3)
            
            group_data['posts'] = self._crawl_posts(scroll_count, is_group=True)
            logger.info(f"Đã crawl {len(group_data['posts'])} posts")
            
            # Crawl Members (optional)
            if crawl_members:
                logger.info("→ Đang crawl danh sách members...")
                group_data['members'] = self._crawl_group_members(group_url)
                logger.info(f"Đã crawl {len(group_data['members'])} members")
            
            # Lưu dữ liệu
            self._save_group_data(folder_path, group_data)
            
            logger.success("="*60)
            logger.success(f"Hoàn tất! Dữ liệu: {folder_path}/")
            logger.success("="*60)
            
            return group_data
            
        except Exception as e:
            logger.error(f"Lỗi crawl group: {str(e)}", exc_info=True)
            return None
    
    def crawl_post(self, post_url: str, crawl_comments: bool = True, max_comments: int = 100) -> Optional[Dict[str, Any]]:
        """
        Crawl a Facebook Post (Facade for crawl_post_enhanced)
        """
        return self.crawl_post_enhanced(post_url, crawl_comments, max_comments)
    
    def _extract_profile_name(self) -> str:
        """Trích xuất tên profile"""
        selectors: List[str] = [
            'h1',
            '//h1//span/a',
            '//div[@data-pagelet="ProfileTilesFeed"]//h1',
            '//div[contains(@class, "x1heor9g")]//h1',
        ]
        
        for selector in selectors:
            try:
                if selector.startswith('//'):
                    elem: WebElement = self.driver.find_element(By.XPATH, selector)
                else:
                    elem = self.driver.find_element(By.CSS_SELECTOR, selector)
                name: str = elem.text.strip()
                if name:
                    return name
            except:
                pass
        
        # Fallback: lấy từ title
        try:
            title: str = self.driver.title
            if ' | Facebook' in title:
                return title.replace(' | Facebook', '').strip()
            if ' - Facebook' in title:
                return title.replace(' - Facebook', '').strip()
        except:
            pass
        
        return 'Unknown Profile'
    
    def _extract_group_name(self) -> str:
        """Trích xuất tên group"""
        selectors: List[str] = [
            '//h1//span',
            '//div[@role="main"]//h1',
            'h1',
        ]
        
        for selector in selectors:
            try:
                if selector.startswith('//'):
                    elem = self.driver.find_element(By.XPATH, selector)
                else:
                    elem = self.driver.find_element(By.CSS_SELECTOR, selector)
                name = elem.text.strip()
                if name and len(name) > 1:
                    return name
            except:
                pass
        
        # Fallback
        try:
            title = self.driver.title
            return title.replace(' | Facebook', '').replace(' - Facebook', '').strip()
        except:
            pass
        
        return 'Unknown Group'
    
    def _extract_members_count(self) -> str:
        """Trích xuất số lượng members của group"""
        try:
            # Tìm element chứa số members
            patterns = [
                '//span[contains(text(), "members")]',
                '//span[contains(text(), "thành viên")]',
                '//a[contains(@href, "/members")]//span',
            ]
            
            for pattern in patterns:
                try:
                    elem = self.driver.find_element(By.XPATH, pattern)
                    text = elem.text.strip()
                    if text:
                        return text
                except:
                    pass
        except:
            pass
        
        return 'Unknown'
    
    def _crawl_profile_about(self, profile_url: str) -> Dict[str, Any]:
        """Crawl thông tin About của profile"""
        about_data: Dict[str, Any] = {}
        
        try:
            # Mở trang About
            about_url: str = profile_url.rstrip('/') + '/about'
            self.driver.get(about_url)
            time.sleep(3)
            
            # Lấy nội dung About
            soup: BeautifulSoup = BeautifulSoup(self.driver.page_source, 'html.parser')
            
            # Tìm các section thông tin
            sections: List[Tag] = soup.find_all('div', {'role': 'article'})
            
            for section in sections:
                text: str = section.get_text(separator='\n', strip=True)
                if text:
                    # Phân loại thông tin
                    if any(kw in text.lower() for kw in ['work', 'công việc', 'làm việc']):
                        about_data['work'] = text
                    elif any(kw in text.lower() for kw in ['education', 'học', 'trường']):
                        about_data['education'] = text
                    elif any(kw in text.lower() for kw in ['live', 'sống', 'location']):
                        about_data['location'] = text
                    elif any(kw in text.lower() for kw in ['contact', 'liên hệ', 'phone', 'email']):
                        about_data['contact'] = text
                        
        except Exception as e:
            logger.warning(f"Lỗi crawl About: {str(e)}")
        
        return about_data
    
    def _crawl_group_about(self, group_url: str) -> Dict[str, Any]:
        """Crawl thông tin About của group"""
        about_data: Dict[str, Any] = {}
        
        try:
            # Mở trang About của group
            about_url: str = group_url.rstrip('/') + '/about'
            self.driver.get(about_url)
            time.sleep(3)
            
            soup: BeautifulSoup = BeautifulSoup(self.driver.page_source, 'html.parser')
            
            # Lấy description
            try:
                desc_elem: Optional[Tag] = soup.find('div', {'role': 'article'})
                if desc_elem:
                    about_data['description'] = desc_elem.get_text(separator='\n', strip=True)
            except:
                pass
            
            # Lấy các thông tin khác
            text_content: str = soup.get_text(separator='\n', strip=True)
            
            # Tìm visibility (public/private)
            if 'Public' in text_content or 'Công khai' in text_content:
                about_data['visibility'] = 'Public'
            elif 'Private' in text_content or 'Riêng tư' in text_content:
                about_data['visibility'] = 'Private'
            
            # Tìm history
            if 'History' in text_content or 'Lịch sử' in text_content:
                about_data['has_history'] = True
                
        except Exception as e:
            logger.warning(f"Lỗi crawl Group About: {str(e)}")
        
        return about_data
    
    def _crawl_posts(self, scroll_count: int, is_group: bool = False) -> List[Dict[str, Any]]:
        """Crawl posts từ feed"""
        posts: List[Dict[str, Any]] = []
        seen_posts: Set[str] = set()
        
        for scroll_idx in range(scroll_count):
            # Scroll xuống để load thêm posts
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(3)
            
            # Parse HTML
            soup: BeautifulSoup = BeautifulSoup(self.driver.page_source, 'html.parser')
            
            # Tìm các post containers
            # Facebook sử dụng nhiều class khác nhau, cần thử nhiều selector
            post_selectors: List[str] = [
                'div[role="article"]',
                'div[data-pagelet^="FeedUnit"]',
                'div.x1yztbdb',
            ]
            
            for selector in post_selectors:
                post_elements: List[Tag] = soup.select(selector)
                
                for post_elem in post_elements:
                    try:
                        post_data: Optional[Dict[str, Any]] = self._parse_post_element(post_elem)
                        
                        if post_data and post_data.get('content'):
                            # Tạo hash để tránh duplicate
                            post_hash: str = hashlib.md5(
                                post_data['content'][:200].encode()
                            ).hexdigest()
                            
                            if post_hash not in seen_posts:
                                seen_posts.add(post_hash)
                                posts.append(post_data)
                    except Exception:
                        pass
            
            logger.debug(f"Scroll {scroll_idx + 1}/{scroll_count}: {len(posts)} posts")
        
        return posts
    
    def _parse_post_element(self, post_elem: Tag) -> Optional[Dict[str, Any]]:
        """Parse một post element thành dict"""
        try:
            post_data: Dict[str, Any] = {
                'author': '',
                'content': '',
                'timestamp': '',
                'reactions': '',
                'comments_count': '',
                'shares_count': '',
                'images': [],
                'links': []
            }
            
            # Lấy text content
            text_parts: List[str] = []
            for elem in post_elem.find_all(['span', 'div', 'p']):
                text: str = elem.get_text(strip=True)
                if text and len(text) > 10 and text not in text_parts:
                    text_parts.append(text)
            
            post_data['content'] = '\n'.join(text_parts[:10])  # Giới hạn
            
            if not post_data['content'] or len(post_data['content']) < 20:
                return None
            
            # Lấy author
            author_elem: Optional[Tag] = post_elem.find('strong') or post_elem.find('h4')
            if author_elem:
                post_data['author'] = author_elem.get_text(strip=True)
            
            # Lấy images
            for img in post_elem.find_all('img'):
                src = img.get('src', '')
                if src and 'scontent' in src:
                    post_data['images'].append(src)
            
            # Lấy links
            for a in post_elem.find_all('a', href=True):
                href = a['href']
                if href.startswith('http') and 'facebook.com' not in href:
                    post_data['links'].append(href)
            
            return post_data
            
        except Exception:
            return None
    
    def _extract_single_post(self, crawl_comments: bool = True) -> Dict[str, Any]:
        """Extract data từ một post page"""
        post_data: Dict[str, Any] = {
            'content': '',
            'author': '',
            'timestamp': '',
            'reactions': '',
            'images': [],
            'comments': []
        }
        
        try:
            soup: BeautifulSoup = BeautifulSoup(self.driver.page_source, 'html.parser')
            
            # Lấy nội dung post
            article: Optional[Tag] = soup.find('div', {'role': 'article'})
            if article:
                post_data['content'] = article.get_text(separator='\n', strip=True)
            
            # Lấy images
            for img in soup.find_all('img'):
                src: str = img.get('src', '')
                if src and 'scontent' in src:
                    post_data['images'].append(src)
            
            # Crawl comments nếu được yêu cầu
            if crawl_comments:
                post_data['comments'] = self._crawl_comments()
                
        except Exception as e:
            logger.warning(f"Lỗi extract post: {str(e)}")
        
        return post_data
    
    def _crawl_comments(self) -> List[Dict[str, Any]]:
        """Crawl comments của post"""
        comments: List[Dict[str, Any]] = []
        
        try:
            # Click "View more comments" nếu có
            try:
                more_btns: List[WebElement] = self.driver.find_elements(
                    By.XPATH, 
                    '//span[contains(text(), "View more") or contains(text(), "Xem thêm")]'
                )
                for btn in more_btns[:3]:  # Chỉ click tối đa 3 lần
                    btn.click()
                    time.sleep(2)
            except:
                pass
            
            soup: BeautifulSoup = BeautifulSoup(self.driver.page_source, 'html.parser')
            
            # Tìm comment elements
            comment_elems: List[Tag] = soup.find_all('div', {'role': 'article'})
            
            for elem in comment_elems[1:]:  # Skip post đầu tiên
                try:
                    comment: Dict[str, str] = {
                        'author': '',
                        'content': elem.get_text(separator=' ', strip=True)[:500]
                    }
                    
                    author: Optional[Tag] = elem.find('span', {'class': 'x3nfvp2'})
                    if author:
                        comment['author'] = author.get_text(strip=True)
                    
                    if comment['content']:
                        comments.append(comment)
                except:
                    pass
                    
        except Exception as e:
            logger.warning(f"Lỗi crawl comments: {str(e)}")
        
        return comments[:50]  # Giới hạn 50 comments
    
    # ==================== ENHANCED EXTRACTION METHODS ====================
    
    def _extract_post_author(self, soup: BeautifulSoup) -> str:
        """Extract post author from page"""
        try:
            for heading in soup.find_all(['h2', 'h3', 'h4']):
                link = heading.find('a')
                if link and link.get('href'):
                    href = link.get('href', '')
                    if 'facebook.com' in href or href.startswith('/'):
                        text = link.get_text(strip=True)
                        if text and len(text) > 1:
                            return text
            article = soup.find('div', {'role': 'article'})
            if article:
                strong = article.find('strong')
                if strong:
                    return strong.get_text(strip=True)
        except:
            pass
        return ''
    
    def _extract_post_timestamp(self, soup: BeautifulSoup) -> str:
        """Extract post timestamp"""
        try:
            abbr = soup.find('abbr')
            if abbr:
                return abbr.get_text(strip=True)
            time_patterns = [
                r'(\d{1,2}:\d{2}\s*(?:AM|PM)?)',
                r'(\d{1,2}\s*(?:giờ|phút|ngày|tuần|tháng|năm))',
                r'(\d{1,2}\s*(?:hour|minute|day|week|month|year)s?\s*ago)',
            ]
            page_text = soup.get_text()
            for pattern in time_patterns:
                match = re.search(pattern, page_text, re.IGNORECASE)
                if match:
                    return match.group(1)
        except:
            pass
        return ''
    
    def _extract_post_content_clean(self, soup: BeautifulSoup) -> str:
        """Extract clean post content, excluding reactions/comments"""
        try:
            articles = soup.find_all('div', {'role': 'article'})
            if not articles:
                return ''
            main_article = articles[0]
            content_divs = main_article.find_all('div', {'data-ad-preview': 'message'})
            if content_divs:
                content_parts = []
                for div in content_divs:
                    text = div.get_text(separator='\n', strip=True)
                    if text:
                        content_parts.append(text)
                return '\n\n'.join(content_parts)
            text_parts = []
            for span in main_article.find_all('span', recursive=True):
                text = span.get_text(strip=True)
                if text and len(text) > 15:
                    if not re.match(r'^(\d+[KMkm]?|Like|Comment|Share|Reply)$', text, re.IGNORECASE):
                        if text not in text_parts:
                            text_parts.append(text)
            if text_parts:
                return '\n'.join(text_parts[:5])
            return ''
        except Exception as e:
            logger.debug(f"Error extracting content: {e}")
            return ''
    
    def _extract_reaction_details(self) -> Dict[str, int]:
        """Extract reaction counts by type (like, love, haha, wow, sad, angry)."""
        reactions = {'total': 0, 'like': 0, 'love': 0, 'haha': 0, 'wow': 0, 'sad': 0, 'angry': 0}
        try:
            reaction_selectors = [
                '//span[contains(@aria-label, "reaction") or contains(@aria-label, "lượt thích")]',
                '//div[contains(@aria-label, "reaction")]//span',
            ]
            for selector in reaction_selectors:
                try:
                    reaction_elem = self.driver.find_element(By.XPATH, selector)
                    aria_label = reaction_elem.get_attribute('aria-label') or ''
                    total_match = re.search(r'([\d,.]+[KMk]?)\s*(?:reaction|lượt)', aria_label, re.IGNORECASE)
                    if total_match:
                        reactions['total'] = self._parse_count_string(total_match.group(1))
                    try:
                        from selenium.webdriver.common.action_chains import ActionChains
                        ActionChains(self.driver).move_to_element(reaction_elem).perform()
                        time.sleep(1)
                        tooltip = self.driver.find_element(By.XPATH, '//div[@role="tooltip"]')
                        if tooltip:
                            tooltip_text = tooltip.text
                            for rtype in ['like', 'love', 'haha', 'wow', 'sad', 'angry']:
                                pattern = rf'{rtype}\D*([\d,.]+[KMk]?)'
                                match = re.search(pattern, tooltip_text, re.IGNORECASE)
                                if match:
                                    reactions[rtype] = self._parse_count_string(match.group(1))
                    except:
                        pass
                    break
                except:
                    continue
            if reactions['total'] == 0:
                soup = BeautifulSoup(self.driver.page_source, 'html.parser')
                for aria in soup.find_all(attrs={'aria-label': True}):
                    label = aria.get('aria-label', '').lower()
                    if 'reaction' in label or 'lượt' in label:
                        match = re.search(r'([\d,.]+[KMk]?)', label)
                        if match:
                            reactions['total'] = self._parse_count_string(match.group(1))
                            break
        except Exception as e:
            logger.debug(f"Error extracting reactions: {e}")
        return reactions
    
    def _extract_share_count(self) -> int:
        """Extract number of shares for the post"""
        try:
            share_selectors = [
                '//span[contains(text(), "share") or contains(text(), "chia sẻ")]',
                '//a[contains(@href, "shares")]//span',
            ]
            for selector in share_selectors:
                try:
                    elements = self.driver.find_elements(By.XPATH, selector)
                    for elem in elements:
                        text = elem.text or elem.get_attribute('aria-label') or ''
                        match = re.search(r'([\d,.]+[KMk]?)\s*(?:share|chia sẻ)', text, re.IGNORECASE)
                        if match:
                            return self._parse_count_string(match.group(1))
                except:
                    continue
            soup = BeautifulSoup(self.driver.page_source, 'html.parser')
            page_text = soup.get_text()
            match = re.search(r'([\d,.]+[KMk]?)\s*(?:share|chia sẻ)', page_text, re.IGNORECASE)
            if match:
                return self._parse_count_string(match.group(1))
        except Exception as e:
            logger.debug(f"Error extracting shares: {e}")
        return 0
    
    def _parse_count_string(self, count_str: str) -> int:
        """Parse count string like '1.2K' or '1,234' to integer"""
        if not count_str:
            return 0
        count_str = count_str.strip().upper().replace(',', '')
        multiplier = 1
        if count_str.endswith('K'):
            multiplier = 1000
            count_str = count_str[:-1]
        elif count_str.endswith('M'):
            multiplier = 1000000
            count_str = count_str[:-1]
        try:
            return int(float(count_str) * multiplier)
        except ValueError:
            return 0
    
    def _crawl_all_comments(self, max_comments: int = 100) -> List[Dict[str, Any]]:
        """
        Crawl all comments from a post, expanding 'View more' buttons.
        Enhanced version with 'Newest' sorting support.
        """
        comments: List[Dict[str, Any]] = []
        try:
            # Step 1: Try to switch to "Newest" comments sorting
            try:
                newest_selectors = [
                    '//span[contains(text(), "Newest") or contains(text(), "Mới nhất")]',
                    '//div[@role="button" and contains(@aria-label, "Newest")]',
                    '//a[contains(text(), "Newest") or contains(text(), "Mới nhất")]',
                    '//span[contains(text(), "Sort by")]/following::span[contains(text(), "Newest")]',
                ]
                for selector in newest_selectors:
                    try:
                        newest_btn = self.driver.find_element(By.XPATH, selector)
                        self.driver.execute_script("arguments[0].click();", newest_btn)
                        logger.info("Switched comments to 'Newest' sorting")
                        time.sleep(2)
                        break
                    except:
                        continue
            except Exception as e:
                logger.debug(f"Could not switch to Newest sorting: {e}")
            
            # Step 2: Expand all "View more comments" buttons
            max_clicks = 100 if max_comments == 0 else max(20, max_comments // 5)  # More aggressive clicking
            click_count = 0
            last_comment_count = 0
            
            for iteration in range(max_clicks):
                try:
                    # Find all "View more" buttons
                    more_btns = self.driver.find_elements(
                        By.XPATH, 
                        '//span[contains(text(), "View more comments") or contains(text(), "Xem thêm bình luận") or contains(text(), "View previous comments")]'
                    )
                    if not more_btns:
                        more_btns = self.driver.find_elements(
                            By.XPATH, '//span[contains(text(), "View all") and contains(text(), "comment")]'
                        )
                    if not more_btns:
                        # Try alternative selectors
                        more_btns = self.driver.find_elements(
                            By.XPATH, '//div[@role="button"]//span[contains(text(), "more") or contains(text(), "thêm")]'
                        )
                    
                    if not more_btns:
                        # Check if we've loaded enough comments
                        soup_temp = BeautifulSoup(self.driver.page_source, 'html.parser')
                        current_count = len(soup_temp.find_all('div', {'role': 'article'}))
                        if current_count == last_comment_count and current_count > 0:
                            # No new comments loaded, try scrolling
                            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                            time.sleep(1)
                            # Check again after scroll
                            more_btns = self.driver.find_elements(
                                By.XPATH, 
                                '//span[contains(text(), "View more") or contains(text(), "Xem thêm")]'
                            )
                        if not more_btns:
                            break
                    
                    # Click all visible "View more" buttons
                    clicked_any = False
                    for btn in more_btns:
                        try:
                            if btn.is_displayed():
                                self.driver.execute_script("arguments[0].scrollIntoView(true);", btn)
                                time.sleep(0.3)
                                self.driver.execute_script("arguments[0].click();", btn)
                                click_count += 1
                                clicked_any = True
                                time.sleep(1)
                        except:
                            pass
                    
                    if not clicked_any:
                        break
                    
                    # Check progress every 10 clicks
                    if click_count % 10 == 0:
                        soup_temp = BeautifulSoup(self.driver.page_source, 'html.parser')
                        current_count = len(soup_temp.find_all('div', {'role': 'article'}))
                        logger.debug(f"Loaded {current_count} comment elements after {click_count} clicks")
                        if max_comments > 0 and current_count >= max_comments:
                            break
                        last_comment_count = current_count
                    
                    if click_count >= max_clicks:
                        break
                except Exception as e:
                    logger.debug(f"Error in view more loop: {e}")
                    break
            
            logger.info(f"Clicked 'View more' {click_count} times")
            
            # Step 3: Expand replies
            try:
                reply_btns = self.driver.find_elements(
                    By.XPATH, '//span[contains(text(), "Replies") or contains(text(), "phản hồi")]'
                )
                for btn in reply_btns[:20]:
                    try:
                        self.driver.execute_script("arguments[0].click();", btn)
                        time.sleep(0.5)
                    except:
                        pass
            except:
                pass
            
            # Step 4: Scroll to load more comments if needed
            if max_comments > 0:
                scroll_attempts = max(10, max_comments // 10)  # More scroll attempts
                for scroll_idx in range(scroll_attempts):
                    try:
                        # Scroll down in comments section
                        self.driver.execute_script(
                            "window.scrollTo(0, document.body.scrollHeight);"
                        )
                        time.sleep(1.5)
                        
                        # Check if we have enough comments
                        soup_temp = BeautifulSoup(self.driver.page_source, 'html.parser')
                        current_count = len(soup_temp.find_all('div', {'role': 'article'}))
                        if current_count >= max_comments:
                            logger.debug(f"Reached {current_count} comments, stopping scroll")
                            break
                    except:
                        break
            
            # Step 5: Extract comments from HTML
            soup = BeautifulSoup(self.driver.page_source, 'html.parser')
            comment_elems = soup.find_all('div', {'role': 'article'})
            for i, elem in enumerate(comment_elems[1:]):  # Skip first (post itself)
                try:
                    comment: Dict[str, Any] = {
                        'id': str(i), 
                        'author': '', 
                        'content': '', 
                        'timestamp': '', 
                        'reactions_count': 0
                    }
                    author_elem = elem.find('a', {'role': 'link'})
                    if author_elem:
                        comment['author'] = author_elem.get_text(strip=True)
                    text_content = elem.get_text(separator=' ', strip=True)
                    if comment['author'] and text_content.startswith(comment['author']):
                        text_content = text_content[len(comment['author']):].strip()
                    for suffix in ['Like', 'Reply', 'See translation', 'Xem bản dịch']:
                        text_content = re.sub(rf'\s*{suffix}\s*$', '', text_content, flags=re.IGNORECASE)
                    comment['content'] = text_content[:1000]
                    time_match = re.search(r'\b(\d+[hdwmy])\b', elem.get_text())
                    if time_match:
                        comment['timestamp'] = time_match.group(1)
                    if comment['content']:
                        comments.append(comment)
                except Exception:
                    pass
            logger.info(f"Extracted {len(comments)} comments")
            if max_comments > 0 and len(comments) > max_comments:
                comments = comments[:max_comments]  # Take first N (newest)
                logger.info(f"Limited to {max_comments} most recent comments")
        except Exception as e:
            logger.warning(f"Error crawling comments: {str(e)}")
        return comments
    
    def _crawl_group_members(self, group_url: str) -> List[Dict[str, str]]:
        """Crawl danh sách members của group"""
        members: List[Dict[str, str]] = []
        
        try:
            members_url: str = group_url.rstrip('/') + '/members'
            self.driver.get(members_url)
            time.sleep(4)
            
            # Scroll để load members
            for _ in range(5):
                self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(2)
            
            soup: BeautifulSoup = BeautifulSoup(self.driver.page_source, 'html.parser')
            
            # Tìm member elements
            for link in soup.find_all('a', href=True):
                href: str = link['href']
                if '/user/' in href or ('facebook.com/' in href and '/groups/' not in href):
                    name: str = link.get_text(strip=True)
                    if name and len(name) > 1:
                        members.append({
                            'name': name,
                            'profile_url': href if href.startswith('http') else f"https://facebook.com{href}"
                        })
                        
        except Exception as e:
            logger.warning(f"Lỗi crawl members: {str(e)}")
        
        return members[:100]  # Giới hạn 100 members
    
    def _save_profile_data(self, folder_path: str, data: Dict[str, Any]) -> None:
        """Lưu dữ liệu profile với full_content.html và full_content.md"""
        # 1. Lưu full_content.html (raw HTML từ page_source)
        try:
            full_html: str = self.driver.page_source if self.driver else ''
            with open(os.path.join(folder_path, 'full_content.html'), 'w', encoding='utf-8') as f:
                f.write(full_html)
            logger.info(f"Saved: {folder_path}/full_content.html")
        except Exception as e:
            logger.error(f"Failed to save full_content.html: {str(e)}")
        
        # 2. Lưu full_content.md (full page via html2text)
        try:
            full_markdown: str = f"# {data['name']}\n\n"
            full_markdown += f"**URL:** {data['url']}\n\n"
            full_markdown += f"**Type:** {data['type']}\n\n"
            full_markdown += f"**Crawled at:** {data['crawled_at']}\n\n"
            full_markdown += "---\n\n"
            if self.driver:
                full_markdown += self.html2text_handler.handle(self.driver.page_source)
            with open(os.path.join(folder_path, 'full_content.md'), 'w', encoding='utf-8') as f:
                f.write(full_markdown)
            logger.info(f"Saved: {folder_path}/full_content.md")
        except Exception as e:
            logger.error(f"Failed to save full_content.md: {str(e)}")
        
        # 3. Lưu JSON (structured data)
        with open(os.path.join(folder_path, 'profile_data.json'), 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        # 4. Tạo content.md (processed/clean markdown)
        markdown: str = f"# {data['name']}\n\n"
        markdown += f"**URL:** {data['url']}\n\n"
        markdown += f"**Crawled at:** {data['crawled_at']}\n\n"
        markdown += "---\n\n"
        
        # About section
        if data.get('about'):
            markdown += "## About\n\n"
            for key, value in data['about'].items():
                markdown += f"### {key.title()}\n{value}\n\n"
        
        # Posts section
        if data.get('posts'):
            markdown += "## Posts\n\n"
            for idx, post in enumerate(data['posts'], 1):
                markdown += f"### Post {idx}\n\n"
                if post.get('author'):
                    markdown += f"**Author:** {post['author']}\n\n"
                markdown += f"{post.get('content', '')}\n\n"
                
                if post.get('images'):
                    markdown += f"**Images:** {len(post['images'])} ảnh\n\n"
                
                markdown += "---\n\n"
        
        # Lưu content.md
        with open(os.path.join(folder_path, 'content.md'), 'w', encoding='utf-8') as f:
            f.write(markdown)
        
        # 5. Lưu metadata
        metadata: Dict[str, Any] = {
            'url': data['url'],
            'type': data['type'],
            'name': data['name'],
            'posts_count': len(data.get('posts', [])),
            'crawled_at': data['crawled_at'],
            'files': {
                'full_html': 'full_content.html',
                'full_markdown': 'full_content.md',
                'markdown': 'content.md',
                'data': 'profile_data.json',
                'metadata': 'metadata.json'
            }
        }
        with open(os.path.join(folder_path, 'metadata.json'), 'w', encoding='utf-8') as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2)
        
        logger.success(f"Saved: full_content.html, full_content.md, profile_data.json, content.md, metadata.json")
    
    def _save_group_data(self, folder_path: str, data: Dict[str, Any]) -> None:
        """Lưu dữ liệu group với full_content.html và full_content.md"""
        # 1. Lưu full_content.html
        try:
            full_html: str = self.driver.page_source if self.driver else ''
            with open(os.path.join(folder_path, 'full_content.html'), 'w', encoding='utf-8') as f:
                f.write(full_html)
            logger.info(f"Saved: {folder_path}/full_content.html")
        except Exception as e:
            logger.error(f"Failed to save full_content.html: {str(e)}")
        
        # 2. Lưu full_content.md
        try:
            full_markdown: str = f"# {data['name']}\n\n"
            full_markdown += f"**URL:** {data['url']}\n\n"
            full_markdown += f"**Type:** {data['type']}\n\n"
            full_markdown += f"**Members:** {data['members_count']}\n\n"
            full_markdown += f"**Crawled at:** {data['crawled_at']}\n\n"
            full_markdown += "---\n\n"
            if self.driver:
                full_markdown += self.html2text_handler.handle(self.driver.page_source)
            with open(os.path.join(folder_path, 'full_content.md'), 'w', encoding='utf-8') as f:
                f.write(full_markdown)
            logger.info(f"Saved: {folder_path}/full_content.md")
        except Exception as e:
            logger.error(f"Failed to save full_content.md: {str(e)}")
        
        # 3. Lưu JSON
        with open(os.path.join(folder_path, 'group_data.json'), 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        # 4. Tạo content.md
        markdown: str = f"# {data['name']}\n\n"
        markdown += f"**URL:** {data['url']}\n\n"
        markdown += f"**Members:** {data['members_count']}\n\n"
        markdown += f"**Crawled at:** {data['crawled_at']}\n\n"
        markdown += "---\n\n"
        
        # About section
        if data.get('about'):
            markdown += "## About\n\n"
            for key, value in data['about'].items():
                markdown += f"**{key.title()}:** {value}\n\n"
        
        # Posts section
        if data.get('posts'):
            markdown += "## Posts\n\n"
            for idx, post in enumerate(data['posts'], 1):
                markdown += f"### Post {idx}\n\n"
                if post.get('author'):
                    markdown += f"**Author:** {post['author']}\n\n"
                markdown += f"{post.get('content', '')}\n\n"
                markdown += "---\n\n"
        
        # Members section
        if data.get('members'):
            markdown += "## Members\n\n"
            for member in data['members'][:20]:  # Chỉ hiện 20 members trong MD
                markdown += f"- [{member['name']}]({member['profile_url']})\n"
        
        # Lưu content.md
        with open(os.path.join(folder_path, 'content.md'), 'w', encoding='utf-8') as f:
            f.write(markdown)
        
        # 5. Lưu metadata
        metadata: Dict[str, Any] = {
            'url': data['url'],
            'type': data['type'],
            'name': data['name'],
            'members_count': data['members_count'],
            'posts_count': len(data.get('posts', [])),
            'crawled_at': data['crawled_at'],
            'files': {
                'full_html': 'full_content.html',
                'full_markdown': 'full_content.md',
                'markdown': 'content.md',
                'data': 'group_data.json',
                'metadata': 'metadata.json'
            }
        }
        with open(os.path.join(folder_path, 'metadata.json'), 'w', encoding='utf-8') as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2)
        
        logger.success(f"Saved: full_content.html, full_content.md, group_data.json, content.md, metadata.json")
    
    def _save_post_data(self, folder_path: str, data: Dict[str, Any]) -> None:
        """Lưu dữ liệu single post với full_content.html và full_content.md"""
        # 1. Lưu full_content.html
        try:
            full_html: str = self.driver.page_source if self.driver else ''
            with open(os.path.join(folder_path, 'full_content.html'), 'w', encoding='utf-8') as f:
                f.write(full_html)
            logger.info(f"Saved: {folder_path}/full_content.html")
        except Exception as e:
            logger.error(f"Failed to save full_content.html: {str(e)}")
        
        # 2. Lưu full_content.md
        try:
            full_markdown: str = f"# Facebook Post\n\n"
            full_markdown += f"**URL:** {data['url']}\n\n"
            full_markdown += f"**Crawled at:** {data['crawled_at']}\n\n"
            full_markdown += "---\n\n"
            if self.driver:
                full_markdown += self.html2text_handler.handle(self.driver.page_source)
            with open(os.path.join(folder_path, 'full_content.md'), 'w', encoding='utf-8') as f:
                f.write(full_markdown)
            logger.info(f"Saved: {folder_path}/full_content.md")
        except Exception as e:
            logger.error(f"Failed to save full_content.md: {str(e)}")
        
        # 3. Lưu JSON
        with open(os.path.join(folder_path, 'post_data.json'), 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        # 4. Tạo content.md
        markdown: str = f"# Facebook Post\n\n"
        markdown += f"**URL:** {data['url']}\n\n"
        markdown += f"**Author:** {data.get('author', 'Unknown')}\n\n"
        markdown += f"**Crawled at:** {data['crawled_at']}\n\n"
        
        # Add sentiment analysis if available
        if data.get('sentiment_analysis'):
            sentiment_emoji = {
                'positive': '✅',
                'negative': '❌',
                'neutral': '➖'
            }
            emoji = sentiment_emoji.get(data['sentiment_analysis'], '➖')
            markdown += f"**Sentiment:** {emoji} {data['sentiment_analysis'].upper()}\n\n"
        
        markdown += "---\n\n"
        markdown += "## Content\n\n"
        markdown += f"{data.get('content', '')}\n\n"
        
        # Add reactions summary if available
        if data.get('reactions'):
            reactions = data['reactions']
            if reactions.get('total', 0) > 0:
                markdown += f"\n## Reactions (Total: {reactions.get('total', 0)})\n\n"
                for rtype in ['like', 'love', 'haha', 'wow', 'sad', 'angry']:
                    count = reactions.get(rtype, 0)
                    if count > 0:
                        markdown += f"- {rtype.capitalize()}: {count}\n"
                markdown += "\n"
        
        if data.get('top_3_reactions'):
            markdown += f"**Top 3 Reactions:** {', '.join(data['top_3_reactions'])}\n\n"
        
        if data.get('shares_count', 0) > 0:
            markdown += f"**Shares:** {data['shares_count']}\n\n"
        
        if data.get('images'):
            markdown += f"\n## Images ({len(data['images'])})\n\n"
            for idx, img in enumerate(data['images'], 1):
                markdown += f"- Image {idx}: {img[:100]}...\n"
        
        if data.get('comments'):
            markdown += f"\n## Comments ({len(data['comments'])})\n\n"
            for comment in data['comments']:
                markdown += f"**{comment.get('author', 'Anonymous')}:** {comment.get('content', '')}\n\n"
        
        with open(os.path.join(folder_path, 'content.md'), 'w', encoding='utf-8') as f:
            f.write(markdown)
        
        # 5. Metadata
        metadata: Dict[str, Any] = {
            'url': data['url'],
            'type': 'post',
            'comments_count': len(data.get('comments', [])),
            'images_count': len(data.get('images', [])),
            'crawled_at': data['crawled_at'],
            'sentiment_analysis': data.get('sentiment_analysis', 'neutral'),
            'files': {
                'full_html': 'full_content.html',
                'full_markdown': 'full_content.md',
                'markdown': 'content.md',
                'data': 'post_data.json',
                'metadata': 'metadata.json',
                'screenshot': 'screenshot.png' if os.path.exists(os.path.join(folder_path, 'screenshot.png')) else None
            }
        }
        with open(os.path.join(folder_path, 'metadata.json'), 'w', encoding='utf-8') as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2)
        
        logger.success(f"Saved: full_content.html, full_content.md, post_data.json, content.md, metadata.json")
    
    def _take_post_screenshot(self, folder_path: str) -> Optional[str]:
        """
        Chụp screenshot full page của post hiện tại
        
        Args:
            folder_path: Đường dẫn folder để lưu screenshot
            
        Returns:
            Đường dẫn file screenshot hoặc None nếu fail
        """
        try:
            screenshot_path = os.path.join(folder_path, 'screenshot.png')
            
            # Scroll to top để đảm bảo post visible
            self.driver.execute_script("window.scrollTo(0, 0);")
            time.sleep(1)
            
            # Take screenshot
            self.driver.save_screenshot(screenshot_path)
            logger.info(f"Screenshot saved: {screenshot_path}")
            return screenshot_path
            
        except Exception as e:
            logger.error(f"Failed to take screenshot: {str(e)}")
            return None
    
    def _create_folder_name(self, url: str) -> str:
        """Tạo tên folder từ URL"""
        parsed: urlparse = urlparse(url)
        path: str = parsed.path.strip('/')
        
        if not path:
            path = 'facebook_page'
        
        # Clean path
        path = re.sub(r'[^\w\-_]', '_', path)
        path = path[:80]
        
        # Thêm hash
        url_hash: str = hashlib.md5(url.encode()).hexdigest()[:8]
        return f"{path}_{url_hash}"
    
    def close(self) -> None:
        """Đóng browser"""
        if self.driver:
            self.driver.quit()
            self.driver = None
            logger.info("Đã đóng browser")


# ==================== USAGE EXAMPLES ====================

def example_crawl_facebook() -> None:
    """Ví dụ sử dụng FacebookSeleniumCrawler"""
    
    logger.info("""
    ╔══════════════════════════════════════════════════════════════╗
    ║         FACEBOOK SELENIUM CRAWLER - HƯỚNG DẪN SỬ DỤNG        ║
    ╠══════════════════════════════════════════════════════════════╣
    ║                                                              ║
    ║  BƯỚC 1: Khởi tạo crawler                                    ║
    ║    crawler = FacebookSeleniumCrawler(headless=False)         ║
    ║                                                              ║
    ║  BƯỚC 2: Đăng nhập và lưu cookies (chỉ cần làm 1 lần)        ║
    ║    crawler.login_and_save_cookies()                          ║
    ║                                                              ║
    ║  BƯỚC 3: Crawl content                                       ║
    ║    # Crawl Profile/Page                                      ║
    ║    crawler.crawl_profile('https://facebook.com/username')    ║
    ║                                                              ║
    ║    # Crawl Group                                             ║
    ║    crawler.crawl_group('https://facebook.com/groups/xxx')    ║
    ║                                                              ║
    ║    # Crawl Single Post                                       ║
    ║    crawler.crawl_post('https://facebook.com/.../posts/xxx')  ║
    ║                                                              ║
    ║  BƯỚC 4: Đóng browser                                        ║
    ║    crawler.close()                                           ║
    ║                                                              ║
    ╚══════════════════════════════════════════════════════════════╝
    """)


if __name__ == "__main__":
    import sys
    
    logger.info("="*60)
    logger.info("FACEBOOK SELENIUM CRAWLER")
    logger.info("="*60)
    
    if len(sys.argv) < 2:
        example_crawl_facebook()
        logger.info("Usage:")
        logger.info("  python selenium_crawler.py login              # Đăng nhập và lưu cookies")
        logger.info("  python selenium_crawler.py profile <url>      # Crawl profile/page")
        logger.info("  python selenium_crawler.py group <url>        # Crawl group")
        logger.info("  python selenium_crawler.py post <url>         # Crawl single post")
        sys.exit(0)
    
    command: str = sys.argv[1].lower()
    crawler: FacebookSeleniumCrawler = FacebookSeleniumCrawler(headless=False)
    
    try:
        if command == 'login':
            crawler.login_and_save_cookies()
            
        elif command == 'profile' and len(sys.argv) > 2:
            url: str = sys.argv[2]
            crawler.load_cookies()
            crawler.crawl_profile(url)
            
        elif command == 'group' and len(sys.argv) > 2:
            url = sys.argv[2]
            crawler.load_cookies()
            crawler.crawl_group(url)
            
        elif command == 'post' and len(sys.argv) > 2:
            url = sys.argv[2]
            crawler.load_cookies()
            crawler.crawl_post(url)
            
        else:
            logger.warning(f"Unknown command: {command}")
            example_crawl_facebook()
            
    finally:
        crawler.close()