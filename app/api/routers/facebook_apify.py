from fastapi import APIRouter, HTTPException
from typing import Optional
from schemas.crawler import CrawlResponse
from schemas.facebook import FacebookCrawlRequest, FacebookSearchRequest
from services.facebook_apify_service import facebook_apify_service

router = APIRouter(prefix="/facebook/apify", tags=["Facebook Apify"])


@router.post("/crawl", response_model=CrawlResponse)
async def start_apify_crawl(request: FacebookCrawlRequest):
    """Start Facebook crawl using Apify backend"""
    try:
        job = facebook_apify_service.start_crawl(
            url=request.url,
            crawl_type=request.crawl_type.value,
            results_limit=request.results_limit,
            only_posts_newer_than=request.only_posts_newer_than,
            only_posts_older_than=request.only_posts_older_than,
            view_option=request.view_option,
            crawl_comments=request.crawl_comments,
            max_comments=request.max_comments,
        )
        return {
            "job_id": job["job_id"],
            "status": job["status"],
            "message": "Facebook Apify crawl job started",
            "url": job["url"]
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/search")
async def search_facebook_posts(request: FacebookSearchRequest):
    """Search Facebook posts by keyword using Apify"""
    try:
        job = facebook_apify_service.start_search(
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
            "message": "Facebook Apify search job started",
            "query": job.get("query", request.query)
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/jobs")
async def list_apify_jobs(status: Optional[str] = None, limit: int = 50):
    """List all Facebook Apify jobs"""
    return {"jobs": facebook_apify_service.list_jobs(status, limit)}


@router.get("/jobs/{job_id}")
async def get_apify_job(job_id: str):
    """Get specific Facebook Apify job details"""
    job = facebook_apify_service.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/stats")
async def get_apify_stats():
    """Get Facebook Apify job statistics"""
    return facebook_apify_service.get_stats()
