from fastapi import APIRouter, HTTPException
from typing import Optional
from schemas.crawler import CrawlResponse
from schemas.facebook import FacebookCrawlRequest, FacebookLoginRequest
from services.facebook_selenium_service import facebook_selenium_service
from core.exceptions import AuthenticationError

router = APIRouter(prefix="/facebook/selenium", tags=["Facebook Selenium"])


@router.post("/login")
async def facebook_login(request: FacebookLoginRequest):
    """Perform Facebook login using Selenium"""
    try:
        return facebook_selenium_service.login(
            request.email, 
            request.password, 
            request.wait_time
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/login-status")
async def check_login_status():
    """Check Facebook login status (cookie existence)"""
    return facebook_selenium_service.check_login_status()


@router.post("/crawl", response_model=CrawlResponse)
async def start_selenium_crawl(request: FacebookCrawlRequest):
    """Start Facebook crawl using Selenium backend"""
    try:
        job = facebook_selenium_service.start_crawl(
            url=request.url,
            crawl_type=request.crawl_type.value,
            scroll_count=request.scroll_count,
            crawl_posts=request.crawl_posts,
            crawl_comments=request.crawl_comments,
            crawl_about=request.crawl_about,
            crawl_members=request.crawl_members,
            max_comments=request.max_comments,
        )
        return {
            "job_id": job["job_id"],
            "status": job["status"],
            "message": "Facebook Selenium crawl job started",
            "url": job["url"]
        }
    except AuthenticationError as e:
        raise HTTPException(status_code=401, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/jobs")
async def list_selenium_jobs(status: Optional[str] = None, limit: int = 50):
    """List all Facebook Selenium jobs"""
    return {"jobs": facebook_selenium_service.list_jobs(status, limit)}


@router.get("/jobs/{job_id}")
async def get_selenium_job(job_id: str):
    """Get specific Facebook Selenium job details"""
    job = facebook_selenium_service.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/stats")
async def get_selenium_stats():
    """Get Facebook Selenium job statistics"""
    return facebook_selenium_service.get_stats()
