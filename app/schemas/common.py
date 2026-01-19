from pydantic import BaseModel

class HealthResponse(BaseModel):
    status: str
    timestamp: str

class StatsResponse(BaseModel):
    web_jobs: dict
    fb_jobs: dict
    visited_urls: int
