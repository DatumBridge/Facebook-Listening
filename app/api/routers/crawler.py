from fastapi import APIRouter, HTTPException, Depends
from typing import List, Optional
from schemas.crawler import CrawlRequest, CrawlResponse, CrawlerJob
from services.web_crawler_service import web_crawler_service

router = APIRouter(prefix="/crawl", tags=["Web Crawler"])

@router.post("/", response_model=CrawlResponse)
async def start_crawl(request: CrawlRequest):
    try:
        job = web_crawler_service.start_crawl(str(request.url), request.max_depth)
        return {
            "job_id": job["job_id"],
            "status": job["status"],
            "message": "Job started",
            "url": job["url"]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/jobs", response_model=List[CrawlerJob])
async def list_jobs(status: Optional[str] = None, limit: int = 50):
    # Convert dicts to Pydantic models if needed, or let FastAPI handle it
    return web_crawler_service.list_jobs(status, limit)

@router.get("/jobs/{job_id}", response_model=CrawlerJob)
async def get_job(job_id: str):
    job = web_crawler_service.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job

@router.delete("/jobs/{job_id}")
async def delete_job(job_id: str):
    job = web_crawler_service.delete_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return {"message": "Deleted"}
