import sys
import subprocess
import uuid
import json
from pathlib import Path
from typing import Dict, List, Optional
from threading import Thread
from datetime import datetime
from loguru import logger
from core.exceptions import AppError

class WebCrawlerService:
    def __init__(self):
        # In-memory storage for crawl jobs
        # In a real app, this should be a database
        self.crawl_jobs: Dict[str, dict] = {}
        self.base_dir = Path("crawler") # Relative to project root
        
    def start_crawl(self, url: str, max_depth: int = 3) -> dict:
        """Start a web crawl job"""
        job_id = str(uuid.uuid4())
        
        self.crawl_jobs[job_id] = {
            "job_id": job_id,
            "url": url,
            "max_depth": max_depth,
            "job_type": "web",
            "status": "pending",
            "created_at": datetime.now().isoformat(),
            "completed_at": None,
            "result": None,
            "error": None
        }
        
        # Start in background thread
        thread = Thread(
            target=self._run_crawler_process,
            args=(job_id, url, max_depth),
            daemon=True
        )
        thread.start()
        
        logger.info(f"Created crawl job {job_id} for {url}")
        return self.crawl_jobs[job_id]

    def _run_crawler_process(self, job_id: str, url: str, max_depth: int) -> None:
        """Run crawler as subprocess"""
        try:
            logger.info(f"Starting crawl job {job_id} for {url}")
            self.crawl_jobs[job_id]["status"] = "running"
            
            # Script path
            script_path = "app/domain/crawler/web/base_web_crawler.py"
            if not Path(script_path).exists():
                 # Handle case where CWD might be different? 
                 # Assuming CWD is project root as per standard
                 logger.error(f"Crawler script not found at {script_path}")
                 raise FileNotFoundError(f"Crawler script not found at {script_path}")

            cmd = [sys.executable, script_path, url, str(max_depth)]
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                cwd="." # Run from root
            )
            
            if result.returncode == 0:
                self.crawl_jobs[job_id]["status"] = "completed"
                self.crawl_jobs[job_id]["result"] = {
                    "status": "success",
                    "message": "Crawl completed successfully",
                    "url": url,
                    "data_location": "crawled_data/",
                    "stdout": result.stdout[-2000:] if result.stdout else ""
                }
                logger.success(f"Crawl job {job_id} completed successfully")
            else:
                self.crawl_jobs[job_id]["status"] = "failed"
                self.crawl_jobs[job_id]["error"] = result.stderr[-1000:] if result.stderr else "Unknown error"
                logger.error(f"Crawl job {job_id} failed: {result.stderr}")
                
        except Exception as e:
            logger.error(f"Crawl job {job_id} failed: {str(e)}", exc_info=True)
            self.crawl_jobs[job_id]["status"] = "failed"
            self.crawl_jobs[job_id]["error"] = str(e)
        finally:
            self.crawl_jobs[job_id]["completed_at"] = datetime.now().isoformat()

    def list_jobs(self, status: Optional[str] = None, limit: int = 50) -> List[dict]:
        jobs = list(self.crawl_jobs.values())
        if status:
            jobs = [j for j in jobs if j["status"] == status.lower()]
        jobs.sort(key=lambda x: x["created_at"], reverse=True)
        return jobs[:limit]

    def get_job(self, job_id: str) -> Optional[dict]:
        return self.crawl_jobs.get(job_id)

    def delete_job(self, job_id: str) -> Optional[dict]:
        return self.crawl_jobs.pop(job_id, None)

    def get_stats(self) -> dict:
        stats = {}
        for job in self.crawl_jobs.values():
            stats[job["status"]] = stats.get(job["status"], 0) + 1
        return stats

# Global instance
web_crawler_service = WebCrawlerService()
