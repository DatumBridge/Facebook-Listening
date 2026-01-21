from pydantic import BaseModel, Field
from typing import Optional, List, Dict
from enum import Enum

# --- Facebook Schemas ---

class FacebookCrawlType(str, Enum):
    profile = "profile"
    group = "group"
    post = "post"
    comments = "comments"


class CrawlerBackend(str, Enum):
    selenium = "selenium"
    apify = "apify"

class FacebookCrawlRequest(BaseModel):
    url: str
    crawl_type: FacebookCrawlType
    # Selenium-specific fields
    scroll_count: int = 10
    crawl_posts: bool = True
    crawl_about: bool = True
    crawl_members: bool = False
    # Shared fields
    crawl_comments: bool = True
    max_comments: int = 100
    # Apify-specific fields
    results_limit: int = 20
    only_posts_newer_than: Optional[str] = None  # ISO date
    only_posts_older_than: Optional[str] = None  # ISO date
    view_option: str = "CHRONOLOGICAL"  # For groups
    backend: CrawlerBackend = CrawlerBackend.selenium

class FacebookLoginRequest(BaseModel):
    email: Optional[str] = None
    password: Optional[str] = None
    wait_time: int = 120

class FacebookJob(BaseModel):
    job_id: str
    url: str
    job_type: str
    crawl_type: str
    status: str
    created_at: str
    completed_at: Optional[str] = None
    result: Optional[Dict] = None
    error: Optional[str] = None


class FacebookSearchType(str, Enum):
    posts = "posts"
    pages = "pages"
    places = "places"


class FacebookSearchRequest(BaseModel):
    """Request schema for Facebook search (Apify only)"""
    query: str
    search_type: FacebookSearchType = FacebookSearchType.posts
    max_posts: int = 50
    recent_posts: bool = True
    location: Optional[str] = None
    start_date: Optional[str] = None  # YYYY-MM-DD
    end_date: Optional[str] = None    # YYYY-MM-DD
