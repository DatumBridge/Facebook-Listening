import uuid
import asyncio
from pathlib import Path
from typing import Dict, List, Optional, Any
from threading import Thread
from datetime import datetime
from loguru import logger
from core.exceptions import AuthenticationError
from domain.crawler.selenium_crawler.facebook import FacebookSeleniumCrawler

from domain.crawler.apify_crawler.facebook import FacebookApifyCrawler

class FacebookCrawlerService:
    def __init__(self):
        self.facebook_jobs: Dict[str, dict] = {}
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

    def login(self, email: Optional[str], password: Optional[str], wait_time: int = 120, backend: str = "selenium") -> dict:
        """Perform Facebook login (Selenium only)"""
        if backend == "apify":
            return {"status": "success", "message": "Apify does not require login"}
        
        crawler = FacebookSeleniumCrawler(headless=False)
        try:
            return crawler.login(email=email, password=password, wait_time=wait_time)
        finally:
            crawler.close()

    def start_crawl(self, url: str, crawl_type: str, backend: str = "selenium", **kwargs) -> dict:
        """Start Facebook crawl job"""
        if backend == "selenium" and not self.cookies_file.exists():
            raise AuthenticationError("Facebook cookies not found")

        job_id = str(uuid.uuid4())
        self.facebook_jobs[job_id] = {
            "job_id": job_id,
            "url": url,
            "job_type": f"facebook_{crawl_type}",
            "crawl_type": crawl_type,
            "backend": backend,
            "status": "pending",
            "created_at": datetime.now().isoformat(),
            "completed_at": None,
            "result": None,
            "error": None
        }

        thread = Thread(
            target=self._run_crawler_thread,
            args=(job_id, url, crawl_type, backend, kwargs),
            daemon=True
        )
        thread.start()
        return self.facebook_jobs[job_id]

    def start_search(self, query: str, backend: str = "apify", **kwargs) -> dict:
        """Start Facebook search job (Apify only)"""
        if backend != "apify":
            raise ValueError("Search is only available with Apify backend")

        job_id = str(uuid.uuid4())
        self.facebook_jobs[job_id] = {
            "job_id": job_id,
            "query": query,
            "job_type": "facebook_search",
            "crawl_type": "search",
            "backend": backend,
            "status": "pending",
            "created_at": datetime.now().isoformat(),
            "completed_at": None,
            "result": None,
            "error": None
        }

        thread = Thread(
            target=self._run_search_thread,
            args=(job_id, query, kwargs),
            daemon=True
        )
        thread.start()
        return self.facebook_jobs[job_id]

    def _run_crawler_thread(self, job_id: str, url: str, crawl_type: str, backend: str, kwargs: dict) -> None:
        """Run FB crawler in thread"""
        try:
            logger.info(f"Starting Facebook crawl job {job_id} for {url} using {backend}")
            self.facebook_jobs[job_id]["status"] = "running"
            
            if backend == "apify":
                # Run async crawler in new event loop
                result_data = asyncio.run(self._run_apify_crawl(url, crawl_type, kwargs))
            else:
                # Selenium crawler (sync)
                result_data = self._run_selenium_crawl(url, crawl_type, kwargs)
            
            if result_data:
                self.facebook_jobs[job_id]["status"] = "completed"
                self.facebook_jobs[job_id]["result"] = {
                    "status": "success",
                    "url": url,
                    "data": result_data 
                }
            else:
                raise Exception("Crawl returned no data")
                
        except Exception as e:
            logger.error(f"FB Job {job_id} failed: {e}", exc_info=True)
            self.facebook_jobs[job_id]["status"] = "failed"
            self.facebook_jobs[job_id]["error"] = str(e)
        finally:
            self.facebook_jobs[job_id]["completed_at"] = datetime.now().isoformat()

    def _run_search_thread(self, job_id: str, query: str, kwargs: dict) -> None:
        """Run FB search in thread (Apify only)"""
        try:
            logger.info(f"Starting Facebook search job {job_id} for '{query}'")
            self.facebook_jobs[job_id]["status"] = "running"
            
            result_data = asyncio.run(self._run_apify_search(query, kwargs))
            
            if result_data:
                self.facebook_jobs[job_id]["status"] = "completed"
                self.facebook_jobs[job_id]["result"] = {
                    "status": "success",
                    "query": query,
                    "data": result_data 
                }
            else:
                raise Exception("Search returned no data")
                
        except Exception as e:
            logger.error(f"FB Search Job {job_id} failed: {e}", exc_info=True)
            self.facebook_jobs[job_id]["status"] = "failed"
            self.facebook_jobs[job_id]["error"] = str(e)
        finally:
            self.facebook_jobs[job_id]["completed_at"] = datetime.now().isoformat()

    async def _run_apify_crawl(self, url: str, crawl_type: str, kwargs: dict) -> Optional[Dict[str, Any]]:
        """Run async Apify crawl"""
        crawler = FacebookApifyCrawler()
        try:
            if crawl_type == "profile":
                return await crawler.crawl_profile(
                    profile_url=url,
                    results_limit=kwargs.get("results_limit", 20),
                    only_posts_newer_than=kwargs.get("only_posts_newer_than"),
                    only_posts_older_than=kwargs.get("only_posts_older_than"),
                )
            elif crawl_type == "group":
                return await crawler.crawl_group(
                    group_url=url,
                    results_limit=kwargs.get("results_limit", 50),
                    view_option=kwargs.get("view_option", "CHRONOLOGICAL"),
                    only_posts_newer_than=kwargs.get("only_posts_newer_than"),
                )
            elif crawl_type == "post":
                return await crawler.crawl_post(
                    post_url=url,
                    crawl_comments=kwargs.get("crawl_comments", True),
                    max_comments=kwargs.get("max_comments", 100),
                )
            return None
        finally:
            await crawler.close()

    async def _run_apify_search(self, query: str, kwargs: dict) -> Optional[Dict[str, Any]]:
        """Run async Apify search"""
        crawler = FacebookApifyCrawler()
        try:
            return await crawler.search_posts(
                query=query,
                search_type=kwargs.get("search_type", "posts"),
                max_posts=kwargs.get("max_posts", 50),
                recent_posts=kwargs.get("recent_posts", True),
                location=kwargs.get("location"),
                start_date=kwargs.get("start_date"),
                end_date=kwargs.get("end_date"),
            )
        finally:
            await crawler.close()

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
        jobs = list(self.facebook_jobs.values())
        if status:
            jobs = [j for j in jobs if j["status"] == status.lower()]
        jobs.sort(key=lambda x: x["created_at"], reverse=True)
        return jobs[:limit]

    def get_job(self, job_id: str) -> Optional[dict]:
        return self.facebook_jobs.get(job_id)
        
    def get_stats(self) -> dict:
        stats = {}
        for job in self.facebook_jobs.values():
            stats[job["status"]] = stats.get(job["status"], 0) + 1
        return stats


# Global instance
facebook_crawler_service = FacebookCrawlerService()
