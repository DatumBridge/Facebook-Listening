# ==================== CÁCH SỬ DỤNG ====================

# Import các class cần thiết
from src.selenium_crawler import SeleniumCrawler, FacebookSeleniumCrawler
from facebook_graphapi import FacebookGraphCrawler
from base_web_crawler import crawl_website

def main():
    """Hàm chính - Demo các tính năng"""
    
    print("""
╔══════════════════════════════════════════════════════════╗
║       ADVANCED WEB CRAWLER - AUTHENTICATION              ║
╚══════════════════════════════════════════════════════════╝

Chọn chế độ:
1. Scrapy Crawler (Website thông thường)
2. Selenium + Cookies (Website cần login)
3. Facebook Graph API (Facebook Public Pages - Giới hạn)
4. Selenium - Save Cookies (Lưu cookies từ login thủ công)
5. Facebook Selenium - Login & Save Cookies
6. Facebook Selenium - Crawl Profile/Page
7. Facebook Selenium - Crawl Group
8. Facebook Selenium - Crawl Single Post

""")
    
    choice = input("Nhập lựa chọn (1-8): ").strip()
    
    if choice == '1':
        # Scrapy Crawler
        url = input("Nhập URL: ")
        depth = int(input("Max depth (mặc định 3): ") or 3)
        crawl_website(url, max_depth=depth)
    
    elif choice == '2':
        # Selenium với Cookies
        url = input("Nhập URL: ")
        cookies_file = input("File cookies (Enter để bỏ qua): ").strip() or None
        max_pages = int(input("Max pages (mặc định 10): ") or 10)
        
        crawler = SeleniumCrawler(cookies_file=cookies_file, headless=False)
        crawler.crawl_with_auth(url, max_pages=max_pages, use_cookies=True)
    
    elif choice == '3':
        # Facebook Graph API
        print("\n📌 Lấy Access Token tại: https://developers.facebook.com/tools/explorer/")
        access_token = input("Nhập Access Token: ").strip()
        page_id = input("Nhập Facebook Page ID/Username: ").strip()
        max_posts = int(input("Max posts (mặc định 100): ") or 100)
        
        crawler = FacebookGraphCrawler(access_token)
        crawler.crawl_page(page_id, max_posts=max_posts)
    
    elif choice == '4':
        # Save Cookies (Generic)
        domain = input("Domain (mặc định: facebook.com): ").strip() or "facebook.com"
        cookies_file = input("Tên file cookies (mặc định: cookies_facebook.pkl): ").strip() or "cookies_facebook.pkl"
        
        crawler = SeleniumCrawler(cookies_file=cookies_file, headless=False)
        crawler.save_cookies(domain)
    
    elif choice == '5':
        # Facebook Selenium - Login
        print("\n🔐 ĐĂNG NHẬP FACEBOOK")
        print("Browser sẽ mở, vui lòng đăng nhập thủ công trong 2 phút\n")
        
        crawler = FacebookSeleniumCrawler(headless=False)
        crawler.login_and_save_cookies(wait_time=120)
        crawler.close()
    
    elif choice == '6':
        # Facebook Selenium - Crawl Profile/Page
        url = input("Nhập URL Profile/Page (vd: https://facebook.com/username): ").strip()
        scroll = int(input("Số lần scroll (mặc định 10): ") or 10)
        
        crawler = FacebookSeleniumCrawler(headless=False)
        try:
            crawler.load_cookies()
            crawler.crawl_profile(url, scroll_count=scroll)
        finally:
            crawler.close()
    
    elif choice == '7':
        # Facebook Selenium - Crawl Group
        url = input("Nhập URL Group (vd: https://facebook.com/groups/xxx): ").strip()
        scroll = int(input("Số lần scroll (mặc định 10): ") or 10)
        crawl_members = input("Crawl danh sách members? (y/n, mặc định n): ").strip().lower() == 'y'
        
        crawler = FacebookSeleniumCrawler(headless=False)
        try:
            crawler.load_cookies()
            crawler.crawl_group(url, scroll_count=scroll, crawl_members=crawl_members)
        finally:
            crawler.close()
    
    elif choice == '8':
        # Facebook Selenium - Crawl Single Post
        url = input("Nhập URL Post: ").strip()
        crawl_comments = input("Crawl comments? (y/n, mặc định y): ").strip().lower() != 'n'
        
        crawler = FacebookSeleniumCrawler(headless=False)
        try:
            crawler.load_cookies()
            crawler.crawl_post(url, crawl_comments=crawl_comments)
        finally:
            crawler.close()
    
    else:
        print("❌ Lựa chọn không hợp lệ!")


# ==================== EXAMPLES ====================

def example_selenium_with_cookies():
    """
    VÍ DỤ: Crawl Facebook với cookies đã lưu
    """
    # Bước 1: Lưu cookies (chạy 1 lần)
    # crawler = SeleniumCrawler(cookies_file='facebook_cookies.pkl', headless=False)
    # crawler.save_cookies('facebook.com')
    
    # Bước 2: Crawl với cookies
    crawler = SeleniumCrawler(cookies_file='facebook_cookies.pkl', headless=False)
    crawler.crawl_with_auth(
        'https://www.facebook.com/groups/YOUR_GROUP_ID',
        max_pages=20,
        use_cookies=True,
        scroll_count=5
    )


def example_facebook_graph_api():
    """
    VÍ DỤ: Crawl Facebook Page với Graph API
    """
    # Lấy token tại: https://developers.facebook.com/tools/explorer/
    ACCESS_TOKEN = 'YOUR_ACCESS_TOKEN'
    
    crawler = FacebookGraphCrawler(ACCESS_TOKEN)
    crawler.crawl_page('barackobama', max_posts=50)


def example_facebook_selenium():
    """
    VÍ DỤ: Crawl Facebook với Selenium (hỗ trợ authentication)
    
    Phù hợp cho:
    - Facebook Profiles (cá nhân)
    - Facebook Pages (fanpages)
    - Facebook Groups (cả public và private)
    - Single Posts
    """
    
    # Bước 1: Đăng nhập và lưu cookies (chỉ cần làm 1 lần)
    # crawler = FacebookSeleniumCrawler(headless=False)
    # crawler.login_and_save_cookies(wait_time=120)  # Đợi 2 phút để login thủ công
    # crawler.close()
    
    # Bước 2: Crawl với cookies đã lưu
    crawler = FacebookSeleniumCrawler(headless=False)
    
    try:
        # Load cookies
        if crawler.load_cookies():
            
            # Crawl Profile
            # crawler.crawl_profile('https://www.facebook.com/zuck', scroll_count=5)
            
            # Crawl Group
            # crawler.crawl_group('https://www.facebook.com/groups/python.vietnam', scroll_count=10)
            
            # Crawl Single Post
            # crawler.crawl_post('https://www.facebook.com/xxx/posts/123456')
            
            pass
    finally:
        crawler.close()


if __name__ == "__main__":
    main()