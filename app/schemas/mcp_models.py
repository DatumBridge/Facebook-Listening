"""
Pydantic models for MCP Server tools.
These provide strongly-typed responses for crawler and storage operations.
"""

from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any, Literal
from datetime import datetime


# ============== Reaction Models ==============

class Reactions(BaseModel):
    """Facebook reactions breakdown"""
    total: int = Field(default=0, description="Total number of reactions")
    like: int = Field(default=0, description="Number of Like reactions")
    love: int = Field(default=0, description="Number of Love reactions")
    care: int = Field(default=0, description="Number of Care reactions")
    haha: int = Field(default=0, description="Number of Haha reactions")
    wow: int = Field(default=0, description="Number of Wow reactions")
    sad: int = Field(default=0, description="Number of Sad reactions")
    angry: int = Field(default=0, description="Number of Angry reactions")


# ============== Analysis Models ==============

class PostAnalysis(BaseModel):
    """Analysis result from LLM"""
    sentiment: Literal["positive", "neutral", "negative"] = Field(
        ..., description="Dominant sentiment of the content"
    )
    sentiment_score: float = Field(
        ..., ge=-1.0, le=1.0, description="Sentiment score from -1.0 (negative) to 1.0 (positive)"
    )
    topics: List[str] = Field(
        default_factory=list, description="Main topics discussed"
    )
    summary: str = Field(..., description="Concise 1-sentence summary")
    intent: Literal["complaint", "inquiry", "praise", "news", "spam", "other"] = Field(
        ..., description="User intent classification"
    )


# ============== Comment Models ==============

class FacebookComment(BaseModel):
    """A single Facebook comment"""
    comment_id: str = Field(..., description="Unique comment ID")
    comment_url: str = Field(default="", description="URL to the comment")
    post_url: str = Field(default="", description="URL of the parent post")
    content: str = Field(default="", description="Comment text content")
    author: str = Field(default="", description="Comment author name")
    author_url: Optional[str] = Field(default=None, description="Author profile URL")
    author_id: Optional[str] = Field(default=None, description="Author profile ID")
    date: str = Field(default="", description="Comment timestamp (ISO format)")
    likes_count: int = Field(default=0, description="Number of likes on comment")
    replies_count: int = Field(default=0, description="Number of replies")
    threading_depth: int = Field(default=0, description="Nesting level (0=top-level)")
    reply_to_comment_id: Optional[str] = Field(default=None, description="Parent comment ID if reply")


class CommentsResponse(BaseModel):
    """Response from crawling comments"""
    post_urls: List[str] = Field(..., description="URLs of posts crawled")
    comments_count: int = Field(default=0, description="Total comments retrieved")
    comments: List[FacebookComment] = Field(default_factory=list, description="List of comments")
    crawled_at: str = Field(default="", description="Crawl timestamp")


# ============== Post Models ==============

class FacebookPost(BaseModel):
    """A single Facebook post with all metadata"""
    post_id: str = Field(..., description="Unique post ID")
    page_url: str = Field(default="", description="URL of the page/profile")
    post_url: str = Field(default="", description="URL of the post")
    page_name: str = Field(default="", description="Name of the page/profile")
    content: str = Field(default="", description="Post text content")
    time: str = Field(default="", description="Post timestamp (ISO format)")
    timestamp: Optional[int] = Field(default=None, description="Unix timestamp")
    reactions: Reactions = Field(default_factory=Reactions, description="Reactions breakdown")
    comments_count: int = Field(default=0, description="Number of comments")
    shares_count: int = Field(default=0, description="Number of shares")
    media: List[Dict[str, Any]] = Field(default_factory=list, description="Attached media")
    link: Optional[str] = Field(default=None, description="Attached link URL")


class AnalyzedPost(FacebookPost):
    """Facebook post with analysis results"""
    analysis: Optional[PostAnalysis] = Field(default=None, description="LLM analysis results")
    comments_analyzed: int = Field(default=0, description="Number of comments used in analysis")


class ProfileCrawlResponse(BaseModel):
    """Response from crawling a profile/page"""
    url: str = Field(..., description="Profile/page URL crawled")
    type: str = Field(default="profile", description="Type: profile, page, or group")
    posts_count: int = Field(default=0, description="Number of posts retrieved")
    posts: List[FacebookPost] = Field(default_factory=list, description="List of posts")
    crawled_at: str = Field(default="", description="Crawl timestamp")
    source: str = Field(default="apify", description="Crawler backend used")


# ============== Search Models ==============

class SearchResult(BaseModel):
    """A single search result item"""
    post_id: Optional[str] = Field(default=None, description="Post ID if available")
    url: str = Field(default="", description="Result URL")
    content: str = Field(default="", description="Result text content")
    author: Optional[str] = Field(default=None, description="Author name")
    time: Optional[str] = Field(default=None, description="Timestamp")
    reactions_count: int = Field(default=0, description="Total reactions")
    comments_count: int = Field(default=0, description="Number of comments")
    shares_count: int = Field(default=0, description="Number of shares")


class SearchResponse(BaseModel):
    """Response from Facebook search"""
    query: str = Field(..., description="Search query used (comma-joined when multiple keywords)")
    queries: List[str] = Field(
        default_factory=list,
        description="Individual keywords that were searched (after truncation/cap)",
    )
    search_type: str = Field(default="posts", description="Type of search performed")
    results_count: int = Field(default=0, description="Number of results")
    results: List[SearchResult] = Field(default_factory=list, description="Search results")
    crawled_at: str = Field(default="", description="Search timestamp")
    run_id: Optional[str] = Field(
        default=None,
        description="Apify run id — compare with Console URL /actors/runs/<run_id>",
    )
    dataset_id: Optional[str] = Field(
        default=None,
        description="Apify default dataset id for this run",
    )
    saved_count: int = Field(
        default=0,
        description="How many search hits were auto-saved to MongoDB for get_posts",
    )
    updated_count: int = Field(
        default=0,
        description="How many existing MongoDB posts were updated from this search",
    )
    skipped_queries: List[str] = Field(
        default_factory=list,
        description="Keywords skipped because SEARCH_MAX_QUERIES was exceeded",
    )
    failed_queries: List[Dict[str, str]] = Field(
        default_factory=list,
        description="Keywords that failed during sequential search ({query, error})",
    )


# ============== Storage Models ==============

class StoredPost(AnalyzedPost):
    """Post as stored in database"""
    id: Optional[str] = Field(default=None, alias="_id", description="Database ID")
    saved_at: str = Field(default="", description="When post was saved to DB")
    updated_at: Optional[str] = Field(default=None, description="Last update timestamp")

    class Config:
        populate_by_name = True


class SavePostsResponse(BaseModel):
    """Response from saving posts into short-term memory"""
    success: bool = Field(..., description="Whether operation succeeded")
    message: str = Field(..., description="Status message")
    saved_count: int = Field(
        default=0,
        description="Number of *new* post_ids inserted (0 is OK if they already existed)",
    )
    updated_count: int = Field(
        default=0,
        description="Number of existing post_ids refreshed in memory",
    )
    persisted_count: int = Field(
        default=0,
        description="saved_count + updated_count — total posts written this call",
    )
    skipped_count: int = Field(
        default=0,
        description="Input rows skipped (missing post_id/url)",
    )
    memory_size: int = Field(
        default=0,
        description="Total posts currently in short-term memory after this call",
    )


class GetPostsResponse(BaseModel):
    """Response from getting posts from DB or upstream stage input"""
    posts: List[StoredPost] = Field(default_factory=list, description="Retrieved posts")
    total_count: int = Field(default=0, description="Total posts returned")
    query_filter: Optional[Dict[str, Any]] = Field(default=None, description="Filter used")
    source: str = Field(
        default="memory",
        description="Where posts came from: 'memory', 'database', or 'input'",
    )
    message: Optional[str] = Field(
        default=None,
        description="Operator hint when empty (e.g. search results were not saved)",
    )
