from pydantic import BaseModel
from typing import Optional, List, Dict, Any

# --- Social Listening Schemas ---

class SearchRequest(BaseModel):
    keyword: str
    sources: List[str] = ["web", "facebook"]
    limit: int = 10

class SentimentRequest(BaseModel):
    text: str

class ReportRequest(BaseModel):
    keyword: str
    sources: List[str] = ["web", "facebook"]
    limit: int = 20

# --- Crisis Management Schemas ---

class CrisisMonitorRequest(BaseModel):
    keyword: str
    sources: List[str] = ["web", "facebook"]
    scan_limit: int = 20
    negative_threshold: float = -0.1

class PeriodicMonitorRequest(BaseModel):
    keywords: List[str]
    interval_minutes: int = 30
    sources: List[str] = ["web", "facebook"]
