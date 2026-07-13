import uuid
import asyncio
from typing import Dict, List, Optional, Any
from threading import Thread
from datetime import datetime
from loguru import logger
from domain.crawler.apify_crawler.facebook import FacebookApifyCrawler


class FacebookApifyService:
    """Service for Facebook crawling using Apify backend"""
    
    def __init__(self):
        self.jobs: Dict[str, dict] = {}

    def start_crawl(self, url: str, crawl_type: str, **kwargs) -> dict:
        """Start Facebook crawl job using Apify"""
        job_id = str(uuid.uuid4())
        self.jobs[job_id] = {
            "job_id": job_id,
            "url": url,
            "job_type": f"facebook_apify_{crawl_type}",
            "crawl_type": crawl_type,
            "backend": "apify",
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

    def start_search(self, query: str, **kwargs) -> dict:
        """Start Facebook search job using Apify"""
        job_id = str(uuid.uuid4())
        self.jobs[job_id] = {
            "job_id": job_id,
            "query": query,
            "job_type": "facebook_apify_search",
            "crawl_type": "search",
            "backend": "apify",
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
        return self.jobs[job_id]

    def _run_crawler_thread(self, job_id: str, url: str, crawl_type: str, kwargs: dict) -> None:
        """Run Apify crawler in thread"""
        try:
            logger.info(f"Starting Facebook Apify crawl job {job_id} for {url}")
            self.jobs[job_id]["status"] = "running"
            
            # Run async crawler in new event loop
            result_data = asyncio.run(self._run_apify_crawl(url, crawl_type, kwargs))
            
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
            logger.error(f"Apify Job {job_id} failed: {e}", exc_info=True)
            self.jobs[job_id]["status"] = "failed"
            self.jobs[job_id]["error"] = str(e)
        finally:
            self.jobs[job_id]["completed_at"] = datetime.now().isoformat()

    def _run_search_thread(self, job_id: str, query: str, kwargs: dict) -> None:
        """Run Apify search in thread"""
        try:
            logger.info(f"Starting Facebook Apify search job {job_id} for '{query}'")
            self.jobs[job_id]["status"] = "running"
            
            result_data = asyncio.run(self._run_apify_search(query, kwargs))
            
            if result_data:
                self.jobs[job_id]["status"] = "completed"
                self.jobs[job_id]["result"] = {
                    "status": "success",
                    "query": query,
                    "data": result_data 
                }
            else:
                raise Exception("Search returned no data")
                
        except Exception as e:
            logger.error(f"Apify Search Job {job_id} failed: {e}", exc_info=True)
            self.jobs[job_id]["status"] = "failed"
            self.jobs[job_id]["error"] = str(e)
        finally:
            self.jobs[job_id]["completed_at"] = datetime.now().isoformat()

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
            elif crawl_type == "comments":
                return await crawler.crawl_comments(
                    post_urls=[url],
                    results_limit=kwargs.get("max_comments", 100),
                    include_nested_comments=kwargs.get("include_nested_comments", False),
                    view_option=kwargs.get("view_option", "RANKED_UNFILTERED"),
                )
            return None
        finally:
            await crawler.close()

    async def _run_apify_search(self, query: str, kwargs: dict) -> Optional[Dict[str, Any]]:
        """Run async Apify search"""
        crawler = FacebookApifyCrawler()
        try:
            return await crawler.search(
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

    def list_jobs(self, status: Optional[str] = None, limit: int = 50) -> List[dict]:
        """List all Apify jobs"""
        jobs = list(self.jobs.values())
        if status:
            jobs = [j for j in jobs if j["status"] == status.lower()]
        jobs.sort(key=lambda x: x["created_at"], reverse=True)
        return jobs[:limit]

    def get_job(self, job_id: str) -> Optional[dict]:
        """Get specific Apify job by ID"""
        return self.jobs.get(job_id)
        
    def get_stats(self) -> dict:
        """Get statistics about Apify jobs"""
        stats = {}
        for job in self.jobs.values():
            stats[job["status"]] = stats.get(job["status"], 0) + 1
        return stats


# Global instance
facebook_apify_service = FacebookApifyService()
