import json
from typing import List, Dict, Any, Optional
from domain.processor.llm_processor import llm_processor
from schemas.analysis import ContentAnalysis
from langchain_core.tools import tool, BaseTool
from loguru import logger

class AnalysisTool:
    @tool("analyze_posts_batch")
    async def analyze_batch(posts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Analyze a batch of posts using the LLM to extract sentiment, topics, and intent.
        Args:
            posts: List of raw post dictionaries (must contain 'content' field).
        Returns:
            List of posts enriched with 'analysis' field.
        """
        logger.info(f"Tool: Analyzing batch of {len(posts)} posts")
        analyzed_posts = []
        
        for post in posts:
            content = post.get("content", "") or post.get("text", "")
            if not content:
                continue
                
            # Call LLM Processor
            analysis_result = await llm_processor.analyze_text(json.dumps(post))
            
            if analysis_result:
                # Convert Pydantic model to dict
                post["analysis"] = analysis_result.model_dump()
                analyzed_posts.append(post)
            else:
                post["analysis"] = None # Failed to analyze
                analyzed_posts.append(post)
                
        return analyzed_posts

# Export tools list
analysis_tools: List[BaseTool] = [AnalysisTool.analyze_batch]
