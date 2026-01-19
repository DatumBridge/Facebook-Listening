from typing import List, Dict, Any, Optional
from domain.crawler.apify_crawler.facebook import FacebookApifyCrawler
from langchain_core.tools import tool, BaseTool
from loguru import logger

class CrawlerTool:
    @tool("crawl_facebook_profile")
    async def crawl_profile(url: str, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Crawl recent posts from a Facebook profile or page.
        Args:
            url: The Facebook profile/page URL.
            limit: Maximum number of posts to retrieve.
        Returns:
            List of crawled posts.
        """
        logger.info(f"Tool: Crawling profile {url} (limit={limit})")
        crawler = FacebookApifyCrawler()
        try:
            result = await crawler.crawl_profile(profile_url=url, results_limit=limit)
            if result and result.get("posts"):
                return result["posts"]
            return []
        except Exception as e:
            logger.error(f"Error crawling profile: {e}")
            return f"Error: {str(e)}"
        finally:
            await crawler.close()

    @tool("search_facebook_posts")
    async def search_posts(query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Search for Facebook posts containing a specific keyword.
        Args:
            query: The keyword to search for.
            limit: Maximum number of posts to retrieve.
        Returns:
            List of search results.
        """
        logger.info(f"Tool: Searching posts for '{query}' (limit={limit})")
        crawler = FacebookApifyCrawler()
        try:
            result = await crawler.search_posts(query=query, max_posts=limit)
            if result and result.get("results"):
                return result["results"]
            return []
        except Exception as e:
            logger.error(f"Error searching posts: {e}")
            return f"Error: {str(e)}"
        finally:
            await crawler.close()

# Export tools list
crawler_tools: List[BaseTool] = [CrawlerTool.crawl_profile, CrawlerTool.search_posts]
