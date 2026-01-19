from duckduckgo_search import DDGS
from loguru import logger
from typing import List, Dict

class WebSearcher:
    """
    Search web for keywords using DuckDuckGo
    """
    
    def search(self, keyword: str, max_results: int = 10) -> List[Dict[str, str]]:
        """
        Search for keyword and return list of results
        """
        results = []
        try:
            logger.info(f"Searching web for: {keyword}")
            with DDGS() as ddgs_service:
                # region="vn-vi" for Vietnam context, safe_search="moderate"
                ddg_results = ddgs_service.text(keyword, region="vn-vi", safesearch="moderate", max_results=max_results)
                
                for r in ddg_results:
                    results.append({
                        "title": r.get('title', ''),
                        "href": r.get('href', ''),
                        "body": r.get('body', ''),
                        "source": "web"
                    })
            
            logger.info(f"Found {len(results)} web results for '{keyword}'")
            return results
            
        except Exception as e:
            logger.error(f"Web search failed: {str(e)}")
            return []
