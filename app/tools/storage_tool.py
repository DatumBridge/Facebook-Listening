from typing import List, Dict, Any, Optional, Union
from core.database import get_database
from schemas.mcp_models import (
    SavePostsResponse,
    GetPostsResponse,
    StoredPost,
    PostAnalysis,
    Reactions,
)
from langchain_core.tools import tool, BaseTool
from loguru import logger
from datetime import datetime


class StorageTool:
    @tool("save_processed_posts")
    async def save_posts(posts: List[Dict[str, Any]]) -> SavePostsResponse:
        """
        Save a list of processed posts (with analysis) to the database.
        Args:
            posts: List of dictionaries containing post data and analysis.
        Returns:
            SavePostsResponse with success status and counts.
        """
        try:
            db = await get_database()
            collection = db["posts"]
            
            saved_count = 0
            updated_count = 0
            
            for post in posts:
                # Basic dedup check by post_id
                post_id = post.get("post_id")
                if not post_id:
                    continue
                
                # Check if exists
                existing = await collection.find_one({"post_id": post_id})
                if existing:
                    # Update
                    await collection.update_one(
                        {"post_id": post_id},
                        {"$set": {
                            "analysis": post.get("analysis"),
                            "comments_analyzed": post.get("comments_analyzed", 0),
                            "updated_at": datetime.now().isoformat(),
                        }}
                    )
                    updated_count += 1
                else:
                    # Prepare for insert - keep same structure as agent output
                    doc = {
                        "post_id": post_id,
                        "page_url": post.get("page_url"),
                        "post_url": post.get("post_url"),
                        "page_name": post.get("page_name"),
                        "content": post.get("content"),
                        "time": post.get("time"),
                        "timestamp": post.get("timestamp"),
                        "reactions": post.get("reactions", {}),
                        "comments_count": post.get("comments_count", 0),
                        "shares_count": post.get("shares_count", 0),
                        "analysis": post.get("analysis"),
                        "comments_analyzed": post.get("comments_analyzed", 0),
                        "saved_at": datetime.now().isoformat(),
                        "raw_data": post.get("raw_data")
                    }
                    await collection.insert_one(doc)
                    saved_count += 1
            
            return SavePostsResponse(
                success=True,
                message=f"Saved {saved_count} new posts, updated {updated_count} existing posts",
                saved_count=saved_count,
                updated_count=updated_count,
            )
            
        except Exception as e:
            logger.error(f"Error saving posts: {e}")
            return SavePostsResponse(
                success=False,
                message=f"Error: {str(e)}",
                saved_count=0,
                updated_count=0,
            )

    @tool("get_recent_posts")
    async def get_recent_posts(
        limit: int = 10, 
        sentiment: Optional[str] = None
    ) -> GetPostsResponse:
        """
        Get recent posts from the database, optionally filtered by sentiment.
        Args:
            limit: Number of posts to return.
            sentiment: (Optional) Filter by sentiment ('positive', 'negative', 'neutral').
        Returns:
            GetPostsResponse with list of posts.
        """
        try:
            db = await get_database()
            collection = db["posts"]
            
            query = {}
            if sentiment:
                query["analysis.sentiment"] = sentiment
                
            cursor = collection.find(query).sort("saved_at", -1).limit(limit)
            results = await cursor.to_list(length=limit)
            
            # Convert to models
            posts = []
            for doc in results:
                doc["_id"] = str(doc["_id"])
                
                # Build reactions model
                reactions_data = doc.get("reactions", {})
                reactions = Reactions(**reactions_data) if reactions_data else Reactions()
                
                # Build analysis model if exists
                analysis = None
                if doc.get("analysis"):
                    analysis = PostAnalysis(**doc["analysis"])
                
                posts.append(StoredPost(
                    _id=doc["_id"],
                    post_id=doc.get("post_id", ""),
                    page_url=doc.get("page_url", ""),
                    post_url=doc.get("post_url", ""),
                    page_name=doc.get("page_name", ""),
                    content=doc.get("content", ""),
                    time=doc.get("time", ""),
                    timestamp=doc.get("timestamp"),
                    reactions=reactions,
                    comments_count=doc.get("comments_count", 0),
                    shares_count=doc.get("shares_count", 0),
                    media=doc.get("media", []),
                    link=doc.get("link"),
                    analysis=analysis,
                    comments_analyzed=doc.get("comments_analyzed", 0),
                    saved_at=doc.get("saved_at", ""),
                    updated_at=doc.get("updated_at"),
                ))
            
            return GetPostsResponse(
                posts=posts,
                total_count=len(posts),
                query_filter=query if query else None,
            )
        except Exception as e:
            logger.error(f"Error fetching posts: {e}")
            return GetPostsResponse(
                posts=[],
                total_count=0,
                query_filter=None,
            )


# Export tools list
storage_tools: List[BaseTool] = [StorageTool.save_posts, StorageTool.get_recent_posts]
