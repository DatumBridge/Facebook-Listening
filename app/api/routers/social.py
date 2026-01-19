from fastapi import APIRouter, HTTPException
from typing import List
from schemas.social import (
    SearchRequest, SentimentRequest, ReportRequest
)
from services.search_service import search_service

router = APIRouter(prefix="", tags=["Social Listening"])

@router.post("/search")
async def search_keyword(request: SearchRequest):
    """
    Search for a keyword across web and Facebook sources.
    """
    results = {
        "keyword": request.keyword,
        "web": [],
        "facebook": [],
        "errors": []
    }
    
    if "web" in request.sources:
        try:
            results["web"] = search_service.search_web(request.keyword, max_results=request.limit)
        except Exception as e:
            results["errors"].append(f"Web search error: {e}")

    if "facebook" in request.sources:
        try:
            results["facebook"] = search_service.search_facebook(request.keyword, scroll_count=3)
            results["facebook"] = results["facebook"][:request.limit]
        except Exception as e:
             results["errors"].append(f"Facebook search error: {e}")

    return results

@router.get("/search/{keyword}")
async def search_keyword_get(keyword: str, sources: str = "web,facebook", limit: int = 10):
    source_list = [s.strip() for s in sources.split(",")]
    # Reuse the logic
    request = SearchRequest(keyword=keyword, sources=source_list, limit=limit)
    return await search_keyword(request)

# @router.post("/sentiment")
# async def analyze_sentiment(request: SentimentRequest):
#     return analysis_service.analyze_sentiment(request.text)
