from typing import List, Dict, Any, Optional
from core.database import get_database
from schemas.analysis import ProcessedPost
from langchain_core.tools import tool, BaseTool
from loguru import logger
from datetime import datetime

class StorageTool:
    @tool("save_processed_posts")
    async def save_posts(posts: List[Dict[str, Any]]):
        """
        Save a list of processed posts (with analysis) to the database.
        Args:
            posts: List of dictionaries containing post data and analysis.
        Returns:
            Confirmation message.
        """
        try:
            db = await get_database()
            collection = db["posts"]
            
            # Ensure posts are marked as saved
            to_insert = []
            for post in posts:
                # Basic dedup check by original_id
                post_id = post.get("post_id") or post.get("id")
                if not post_id:
                    continue
                
                # Check if exists
                existing = await collection.find_one({"original_id": post_id})
                if existing:
                    # Update
                    await collection.update_one(
                        {"original_id": post_id},
                        {"$set": {
                            "analysis": post.get("analysis"),
                            "updated_at": datetime.now().isoformat()
                        }}
                    )
                else:
                    # Prepare for insert
                    doc = {
                        "original_id": post_id,
                        "source": post.get("source", "facebook"),
                        "url": post.get("url"),
                        "content": post.get("content"),
                        "author": post.get("author"),
                        "crawled_at": datetime.now().isoformat(),
                        "analysis": post.get("analysis"),
                        "raw_data": post
                    }
                    to_insert.append(doc)
            
            if to_insert:
                await collection.insert_many(to_insert)
                return f"Successfully saved/updated {len(posts)} posts."
            return "No new posts to save (duplicates updated)."
            
        except Exception as e:
            logger.error(f"Error saving posts: {e}")
            return f"Error saving posts: {str(e)}"

    @tool("get_recent_posts")
    async def get_recent_posts(limit: int = 10, sentiment: Optional[str] = None):
        """
        Get recent posts from the database, optionally filtered by sentiment.
        Args:
            limit: Number of posts to return.
            sentiment: (Optional) Filter by sentiment ('positive', 'negative', 'neutral').
        Returns:
            List of posts.
        """
        try:
            db = await get_database()
            collection = db["posts"]
            
            query = {}
            if sentiment:
                query["analysis.sentiment"] = sentiment
                
            cursor = collection.find(query).sort("crawled_at", -1).limit(limit)
            results = await cursor.to_list(length=limit)
            
            # Convert ObjectId to str for JSON serialization
            for doc in results:
                doc["_id"] = str(doc["_id"])
                
            return results
        except Exception as e:
            logger.error(f"Error fetching posts: {e}")
            return f"Error fetching posts: {str(e)}"

# Export tools list
storage_tools: List[BaseTool] = [StorageTool.save_posts, StorageTool.get_recent_posts]
