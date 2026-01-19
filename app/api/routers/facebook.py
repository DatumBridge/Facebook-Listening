from fastapi import APIRouter, HTTPException, Depends
from typing import List, Optional
from schemas.crawler import CrawlResponse
from schemas.facebook import (
    FacebookCrawlRequest, FacebookLoginRequest, FacebookJob, FacebookSearchRequest
)
from services.facebook_crawler_service import facebook_crawler_service
from core.exceptions import AuthenticationError

router = APIRouter(prefix="/facebook", tags=["Facebook Crawler"])

@router.post("/login")
async def facebook_login(request: FacebookLoginRequest):
    try:
        return facebook_crawler_service.login(request.email, request.password, request.wait_time)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/login-status")
async def check_login_status():
    return facebook_crawler_service.check_login_status()

@router.post("/crawl", response_model=CrawlResponse)
async def start_facebook_crawl(request: FacebookCrawlRequest):
    try:
        job = facebook_crawler_service.start_crawl(
            url=request.url,
            crawl_type=request.crawl_type.value,
            scroll_count=request.scroll_count,
            crawl_posts=request.crawl_posts,
            crawl_comments=request.crawl_comments,
            crawl_about=request.crawl_about,
            crawl_members=request.crawl_members,
            backend=request.backend.value
        )
        return {
            "job_id": job["job_id"],
            "status": job["status"],
            "message": "Facebook job started",
            "url": job["url"]
        }
    except AuthenticationError as e:
        raise HTTPException(status_code=401, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/search")
async def search_facebook_posts(request: FacebookSearchRequest):
    """Search Facebook posts by keyword (Apify only)"""
    try:
        job = facebook_crawler_service.start_search(
            query=request.query,
            search_type=request.search_type.value,
            max_posts=request.max_posts,
            recent_posts=request.recent_posts,
            location=request.location,
            start_date=request.start_date,
            end_date=request.end_date,
        )
        return {
            "job_id": job["job_id"],
            "status": job["status"],
            "message": "Facebook search job started",
            "query": job.get("query", request.query)
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/jobs")
async def list_facebook_jobs(status: Optional[str] = None, limit: int = 50):
    return {"jobs": facebook_crawler_service.list_jobs(status, limit)}

@router.get("/jobs/{job_id}")
async def get_facebook_job(job_id: str):
    job = facebook_crawler_service.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job
