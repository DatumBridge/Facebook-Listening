import json
from typing import List, Dict, Any, Optional
from domain.crawler.apify_crawler import facebook_crawler
from domain.processor.llm_processor import llm_processor
from schemas.analysis import ContentAnalysis
from langchain_core.tools import tool, BaseTool
from loguru import logger


class AnalysisTool:
    @staticmethod
    def _prepare_analysis_data(post: Dict[str, Any], comments: List[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Prepare post data with reactions and comments for analysis.
        """
        reactions = post.get("reactions", {})
        
        # Extract comment contents (limit to avoid token overflow)
        comment_texts = []
        if comments:
            for c in comments[:100]:  # Limit to 100 comments
                comment_content = c.get("content", "")
                if comment_content:
                    comment_texts.append(comment_content)
        
        return {
            "post_content": post.get("content", ""),
            "page_name": post.get("page_name", ""),
            "post_url": post.get("post_url", ""),
            "time": post.get("time", ""),
            "reactions": {
                "total": reactions.get("total", 0),
                "like": reactions.get("like", 0),
                "love": reactions.get("love", 0),
                "care": reactions.get("care", 0),
                "haha": reactions.get("haha", 0),
                "wow": reactions.get("wow", 0),
                "sad": reactions.get("sad", 0),
                "angry": reactions.get("angry", 0),
            },
            "comments_count": post.get("comments_count", 0),
            "shares_count": post.get("shares_count", 0),
            "comments": comment_texts,  # List of comment text contents
        }

    @tool("analyze_posts_batch")
    async def analyze_batch(posts: List[Dict[str, Any]], crawl_comments: bool = True) -> List[Dict[str, Any]]:
        """
        Analyze a batch of posts using the LLM to extract sentiment, topics, and intent.
        Optionally crawls comments for each post to provide better context for analysis.
        
        Args:
            posts: List of raw post dictionaries (must contain 'content' field).
            crawl_comments: If True, crawl comments for each post before analysis.
        Returns:
            List of posts enriched with 'analysis' field.
        """
        logger.info(f"Tool: Analyzing batch of {len(posts)} posts (crawl_comments={crawl_comments})")
        analyzed_posts = []
        
        for post in posts:
            content = post.get("content", "") or post.get("text", "")
            if not content:
                continue
            
            # Crawl comments if enabled and post_url is available
            comments = []
            if crawl_comments:
                post_url = post.get("post_url", "")
                if post_url:
                    try:
                        logger.info(f"Crawling comments for post: {post_url}")
                        comments_result = await facebook_crawler.crawl_comments(
                            post_urls=[post_url],
                            results_limit=100,
                            include_nested_comments=False,
                            view_option="RANKED_UNFILTERED"
                        )
                        if comments_result and comments_result.get("comments"):
                            comments = comments_result["comments"]
                            logger.info(f"Fetched {len(comments)} comments for analysis")
                    except Exception as e:
                        logger.warning(f"Failed to crawl comments: {e}")
            
            # Prepare analysis data with reactions and comments
            analysis_data = AnalysisTool._prepare_analysis_data(post, comments)
            
            # Call LLM Processor with enriched data
            analysis_result = await llm_processor.analyze_post(analysis_data)
            
            if analysis_result:
                # Convert Pydantic model to dict
                post["analysis"] = analysis_result.model_dump()
                post["comments_analyzed"] = len(comments)
                analyzed_posts.append(post)
            else:
                post["analysis"] = None  # Failed to analyze
                post["comments_analyzed"] = 0
                analyzed_posts.append(post)
                
        return analyzed_posts


# Export tools list
analysis_tools: List[BaseTool] = [AnalysisTool.analyze_batch]
