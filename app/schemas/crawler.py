from pydantic import BaseModel, HttpUrl, Field
from typing import Optional, List, Dict, Literal
from enum import Enum

# --- Crawler Schemas ---

class CrawlRequest(BaseModel):
    url: HttpUrl
    max_depth: int = Field(default=3, ge=1, le=10)

class CrawlResponse(BaseModel):
    job_id: str
    status: str
    message: str
    url: str

class CrawlerJob(BaseModel):
    job_id: str
    url: str
    max_depth: Optional[int] = None
    job_type: str = "web"
    status: str
    created_at: str
    completed_at: Optional[str] = None
    result: Optional[Dict] = None
    error: Optional[str] = None
