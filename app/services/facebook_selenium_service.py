import uuid
from pathlib import Path
from typing import Dict, List, Optional, Any
from threading import Thread
from datetime import datetime
from loguru import logger
from core.exceptions import AuthenticationError
from domain.crawler.selenium_crawler.facebook import FacebookSeleniumCrawler


class FacebookSeleniumService:
    """Service for Facebook crawling using Selenium backend"""
    
    def __init__(self):
        self.jobs: Dict[str, dict] = {}
        self.cookies_file = Path("cookies_facebook_com.pkl")

    def check_login_status(self) -> dict:
        """Check if FB cookies exist"""
        if not self.cookies_file.exists():
            return {"logged_in": False, "message": "No cookies found"}
            
        file_stat = self.cookies_file.stat()
        age_days = (datetime.now() - datetime.fromtimestamp(file_stat.st_mtime)).days
        
        return {
            "logged_in": True,
            "message": "Cookies found",
            "cookies_age_days": age_days,
            "warning": "Cookies may be expired" if age_days > 30 else None
        }

    def login(self, email: Optional[str], password: Optional[str], wait_time: int = 120) -> dict:
        """Perform Facebook login"""
        crawler = FacebookSeleniumCrawler(headless=False)
        try:
            return crawler.login(email=email, password=password, wait_time=wait_time)
        finally:
            crawler.close()

    def start_crawl(self, url: str, crawl_type: str, **kwargs) -> dict:
        """Start Facebook crawl job using Selenium"""
        if not self.cookies_file.exists():
            raise AuthenticationError("Facebook cookies not found")

        job_id = str(uuid.uuid4())
        self.jobs[job_id] = {
            "job_id": job_id,
            "url": url,
            "job_type": f"facebook_selenium_{crawl_type}",
            "crawl_type": crawl_type,
            "backend": "selenium",
            "status": "pending",
            "created_at": datetime.now().isoformat(),
            "completed_at": None,
            "result": None,
            "error": None
        }

        thread = Thread(
            target=self._run_crawler_thread,
            args=(job_id, url, crawl_type, kwargs),
            daemon=True
        )
        thread.start()
        return self.jobs[job_id]

    def _run_crawler_thread(self, job_id: str, url: str, crawl_type: str, kwargs: dict) -> None:
        """Run Selenium crawler in thread"""
        try:
            logger.info(f"Starting Facebook Selenium crawl job {job_id} for {url}")
            self.jobs[job_id]["status"] = "running"
            
            # Selenium crawler (sync)
            result_data = self._run_selenium_crawl(url, crawl_type, kwargs)
            
            if result_data:
                self.jobs[job_id]["status"] = "completed"
                self.jobs[job_id]["result"] = {
                    "status": "success",
                    "url": url,
                    "data": result_data 
                }
            else:
                raise Exception("Crawl returned no data")
                
        except Exception as e:
            logger.error(f"Selenium Job {job_id} failed: {e}", exc_info=True)
            self.jobs[job_id]["status"] = "failed"
            self.jobs[job_id]["error"] = str(e)
        finally:
            self.jobs[job_id]["completed_at"] = datetime.now().isoformat()

    def _run_selenium_crawl(self, url: str, crawl_type: str, kwargs: dict) -> Optional[Dict[str, Any]]:
        """Run sync Selenium crawl"""
        crawler = FacebookSeleniumCrawler(headless=True)
        try:
            if not crawler.load_cookies():
                raise AuthenticationError("Cookies expired or invalid")
            
            if crawl_type == "profile":
                return crawler.crawl_profile(
                    profile_url=url,
                    scroll_count=kwargs.get("scroll_count", 5),
                    crawl_posts=kwargs.get("crawl_posts", True),
                    crawl_about=kwargs.get("crawl_about", True)
                )
            elif crawl_type == "group":
                return crawler.crawl_group(
                    group_url=url,
                    scroll_count=kwargs.get("scroll_count", 5),
                    crawl_about=kwargs.get("crawl_about", True),
                    crawl_members=kwargs.get("crawl_members", False)
                )
            elif crawl_type == "post":
                return crawler.crawl_post(
                    post_url=url,
                    crawl_comments=kwargs.get("crawl_comments", True),
                    max_comments=kwargs.get("max_comments", 100)
                )
            return None
        finally:
            crawler.close()

    def list_jobs(self, status: Optional[str] = None, limit: int = 50) -> List[dict]:
        """List all Selenium jobs"""
        jobs = list(self.jobs.values())
        if status:
            jobs = [j for j in jobs if j["status"] == status.lower()]
        jobs.sort(key=lambda x: x["created_at"], reverse=True)
        return jobs[:limit]

    def get_job(self, job_id: str) -> Optional[dict]:
        """Get specific Selenium job by ID"""
        return self.jobs.get(job_id)
        
    def get_stats(self) -> dict:
        """Get statistics about Selenium jobs"""
        stats = {}
        for job in self.jobs.values():
            stats[job["status"]] = stats.get(job["status"], 0) + 1
        return stats


# Global instance
facebook_selenium_service = FacebookSeleniumService()
