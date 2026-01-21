"""
Facebook Apify Crawler - Async implementation using Apify Actors

Actor IDs:
- Profile/Page Posts: KoJrdxJCTtpon81KY
- Search Posts: l6CUZt8H0214D3I0N  
- Group Posts: 2chN8UQcH1CfxLRNE
"""

import os
import time
from typing import Optional, Dict, Any, List
from loguru import logger

from apify_client import ApifyClientAsync
from dotenv import load_dotenv
load_dotenv()


class FacebookApifyCrawler:
    """
    Async Facebook Crawler using Apify Actors.
    """
    
    # Actor IDs
    ACTOR_PROFILE_POSTS = "KoJrdxJCTtpon81KY"
    ACTOR_SEARCH_POSTS = "l6CUZt8H0214D3I0N"
    ACTOR_GROUP_POSTS = "2chN8UQcH1CfxLRNE"
    ACTOR_COMMENTS = "us5srxAYnsrkgUv2v"  # Facebook Comments Scraper

    def __init__(self, api_token: Optional[str] = None):
        self.api_token = api_token or os.getenv("APIFY_API_TOKEN")
        if not self.api_token:
            logger.warning("APIFY_API_TOKEN not configured.")
        
        if self.api_token:
            self.client = ApifyClientAsync(self.api_token)
            logger.info("Apify Async Client initialized.")
        else:
            self.client = None

    async def login(self, email: Optional[str] = None, password: Optional[str] = None, wait_time: int = 60) -> dict:
        """
        Apify doesn't require login - just check if client is ready.
        """
        if self.client:
            return {"status": "success", "message": "Apify Client Ready"}
        return {"status": "failed", "message": "Apify Client not initialized (check token or library)"}

    async def crawl_profile(
        self, 
        profile_url: str, 
        results_limit: int = 10,
        only_posts_newer_than: Optional[str] = None,
        only_posts_older_than: Optional[str] = None,
        **kwargs
    ) -> Optional[Dict[str, Any]]:
        """
        Crawl posts from a Facebook Page or Profile.
        
        Args:
            profile_url: URL of the Facebook page/profile
            results_limit: Maximum number of posts to scrape
            only_posts_newer_than: Filter posts newer than this date
            only_posts_older_than: Filter posts older than this date
        
        Returns:
            Dict with profile data and posts
        """
        if not self.client:
            logger.error("Apify client not available")
            return None

        logger.info(f"Apify: Crawling profile/page {profile_url}")
        
        run_input = {
            "startUrls": [{"url": profile_url}],
            "resultsLimit": results_limit,
            "captionText": False,
        }
        if only_posts_newer_than:
            run_input["onlyPostsNewerThan"] = only_posts_newer_than
        if only_posts_older_than:
            run_input["onlyPostsOlderThan"] = only_posts_older_than

        try:
            run = await self.client.actor(self.ACTOR_PROFILE_POSTS).call(run_input=run_input)
            
            items = []
            async for item in self.client.dataset(run["defaultDatasetId"]).iterate_items():
                items.append(item)
                logger.info(f"Item: {item}")
            
            if items:
                return {
                    "url": profile_url,
                    "type": "profile",
                    "crawled_at": time.strftime('%Y-%m-%d %H:%M:%S'),
                    "posts_count": len(items),
                    "posts": [self._map_post_data(item) for item in items],
                    "source": "apify"
                }
            
            logger.warning("Apify returned no items for profile")
            return None

        except Exception as e:
            logger.error(f"Apify profile crawl failed: {e}")
            return None

    async def search(
        self,
        query: str,
        search_type: str = "posts",
        max_posts: int = 50,
        recent_posts: bool = True,
        location: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        **kwargs
    ) -> Optional[Dict[str, Any]]:
        """
        Search Facebook posts by keyword.
        
        Args:
            query: Search keyword
            search_type: Type of search - "posts", "pages", or "places"
            max_posts: Maximum number of results
            recent_posts: Filter for recent posts only
            location: Optional location filter (e.g., "Hanoi, Vietnam")
            start_date: Filter posts from this date (YYYY-MM-DD)
            end_date: Filter posts until this date (YYYY-MM-DD)
        
        Returns:
            Dict with search results
        """
        if not self.client:
            logger.error("Apify client not available")
            return None

        logger.info(f"Apify: Searching posts for '{query}'")
        
        run_input = {
            "query": query,
            "search_type": search_type,
            "max_posts": max_posts,
            "recent_posts": recent_posts,
        }
        
        if location:
            run_input["location"] = location
        if start_date:
            run_input["start_date"] = start_date
        if end_date:
            run_input["end_date"] = end_date

        try:
            run = await self.client.actor(self.ACTOR_SEARCH_POSTS).call(run_input=run_input)
            
            items = []
            async for item in self.client.dataset(run["defaultDatasetId"]).iterate_items():
                items.append(item)
            
            if items:
                return {
                    "query": query,
                    "search_type": search_type,
                    "crawled_at": time.strftime('%Y-%m-%d %H:%M:%S'),
                    "results_count": len(items),
                    "results": items,
                    "source": "apify"
                }
            
            logger.warning(f"Apify search returned no items for '{query}'")
            return None

        except Exception as e:
            logger.error(f"Apify search failed: {e}")
            return None

    async def crawl_group(
        self,
        group_url: str,
        results_limit: int = 50,
        view_option: str = "CHRONOLOGICAL",
        search_keyword: Optional[str] = None,
        search_year: Optional[str] = None,
        only_posts_newer_than: Optional[str] = None,
        **kwargs
    ) -> Optional[Dict[str, Any]]:
        """
        Crawl posts from a Facebook Group.
        
        Args:
            group_url: URL of the Facebook group
            results_limit: Maximum number of posts to scrape
            view_option: Sorting order - CHRONOLOGICAL, RECENT_ACTIVITY, TOP_POSTS
            search_keyword: Search within group (limited, use 1-2 letters)
            search_year: Filter by year when using search_keyword
            only_posts_newer_than: Filter posts (e.g., "2025-01-01" or "7 days")
        
        Returns:
            Dict with group data and posts
        """
        if not self.client:
            logger.error("Apify client not available")
            return None

        logger.info(f"Apify: Crawling group {group_url}")
        
        run_input = {
            "startUrls": [{"url": group_url}],
            "resultsLimit": results_limit,
            "viewOption": view_option,
            "searchGroupKeyword": search_keyword,
            "searchGroupYear": search_year,
            "onlyPostsNewerThan": only_posts_newer_than,
        }

        try:
            run = await self.client.actor(self.ACTOR_GROUP_POSTS).call(run_input=run_input)
            
            items = []
            async for item in self.client.dataset(run["defaultDatasetId"]).iterate_items():
                items.append(item)
            
            if items:
                return {
                    "url": group_url,
                    "type": "group",
                    "crawled_at": time.strftime('%Y-%m-%d %H:%M:%S'),
                    "posts_count": len(items),
                    "posts": [self._map_post_data(item) for item in items],
                    "source": "apify"
                }
            
            logger.warning("Apify returned no items for group")
            return None

        except Exception as e:
            logger.error(f"Apify group crawl failed: {e}")
            return None

    async def crawl_post(
        self, 
        post_url: str, 
        crawl_comments: bool = True, 
        max_comments: int = 100
    ) -> Optional[Dict[str, Any]]:
        """
        Crawl a single post - uses profile crawler with limit 1.
        Note: Direct post crawling might not be supported by all actors.
        """
        result = await self.crawl_profile(post_url, results_limit=1)
        if result and result.get("posts"):
            return result["posts"][0]
        return None

    async def crawl_comments(
        self,
        post_urls: List[str],
        results_limit: int = 50,
        include_nested_comments: bool = False,
        view_option: str = "RANKED_UNFILTERED",
        **kwargs
    ) -> Optional[Dict[str, Any]]:
        """
        Crawl comments from one or multiple Facebook posts.
        
        Args:
            post_urls: List of Facebook post URLs to crawl comments from
            results_limit: Maximum number of comments to retrieve per post
            include_nested_comments: If True, includes up to 3 levels of replies (each reply is a separate result)
            view_option: Comment sorting mode - "RANKED_THREADED", "RECENT_ACTIVITY", or "RANKED_UNFILTERED" (default)
        
        Returns:
            Dict with comments data from all posts
        """
        if not self.client:
            logger.error("Apify client not available")
            return None

        logger.info(f"Apify: Crawling comments from {len(post_urls)} post(s)")
        
        # Convert URLs to startUrls format
        start_urls = [{"url": url} for url in post_urls]
        
        run_input = {
            "startUrls": start_urls,
            "resultsLimit": results_limit,
            "includeNestedComments": include_nested_comments,
            "viewOption": view_option,
        }

        try:
            run = await self.client.actor(self.ACTOR_COMMENTS).call(run_input=run_input)
            
            items = []
            async for item in self.client.dataset(run["defaultDatasetId"]).iterate_items():
                items.append(item)
                logger.debug(f"Comment item: {item.get('text', '')[:50]}...")
            
            if items:
                return {
                    "post_urls": post_urls,
                    "crawled_at": time.strftime('%Y-%m-%d %H:%M:%S'),
                    "comments_count": len(items),
                    "comments": [self._map_comment_data(item) for item in items],
                    "source": "apify"
                }
            
            logger.warning("Apify returned no comments")
            return None

        except Exception as e:
            logger.error(f"Apify comments crawl failed: {e}")
            return None

    async def close(self):
        """Clean up resources."""
        if self.client:
            # ApifyClientAsync may have cleanup methods depending on version
            pass

    def _map_post_data(self, item: dict) -> Dict[str, Any]:
        """
        Map Apify result fields to internal schema.
        Field names vary by actor - this handles common patterns.
        """
        # Extract user info
        user_data = item.get("user", {})
        
        return {
            "post_id": item.get("postId") or item.get("id", ""),
            "page_url": item.get("facebookUrl") or item.get("inputUrl", ""),
            "post_url": item.get("url") or item.get("topLevelUrl", ""),
            "page_name": item.get("pageName") or user_data.get("name", ""),
            "content": item.get("text") or item.get("message", ""),
            "time": item.get("time", ""),
            "timestamp": item.get("timestamp", ""),
            "reactions": {
                "total": item.get("likes", 0),
                "like": item.get("reactionLikeCount", 0),
                "love": item.get("reactionLoveCount", 0),
                "care": item.get("reactionCareCount", 0),
                "haha": item.get("reactionHahaCount", 0),
                "wow": item.get("reactionWowCount", 0),
                "sad": item.get("reactionSadCount", 0),
                "angry": item.get("reactionAngryCount", 0),
            },
            "comments_count": item.get("comments", 0),
            "shares_count": item.get("shares", 0),
            "media": item.get("media", []),
            "link": item.get("link", "")
        }

    def _map_comment_data(self, item: dict) -> Dict[str, Any]:
        """
        Map Apify comment result fields to internal schema.
        """
        # Parse likes_count - can be string or int
        likes_count = item.get("likesCount", 0)
        if isinstance(likes_count, str):
            likes_count = int(likes_count) if likes_count.isdigit() else 0
        
        return {
            "comment_id": item.get("id", ""),
            "comment_url": item.get("commentUrl", ""),
            "post_url": item.get("facebookUrl", ""),
            "content": item.get("text", ""),
            "author": item.get("profileName", ""),
            "author_url": item.get("profileUrl", ""),
            "author_id": item.get("profileId", ""),
            "date": item.get("date", ""),
            "likes_count": likes_count,
            "replies_count": item.get("commentsCount", 0),
            "threading_depth": item.get("threadingDepth", 0),  # 0 = top-level, 1+ = reply
            "reply_to_comment_id": item.get("replyToCommentId"),  # For nested comments
            "parent_comment": item.get("parentComment")
        }

facebook_crawler = FacebookApifyCrawler()