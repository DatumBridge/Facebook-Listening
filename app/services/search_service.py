import re
import json
import os
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any
from loguru import logger
from domain.crawler import WebSearcher

class SearchService:
    def __init__(self):
        self.web_data_path = Path("crawled_data_web")
        self.fb_data_path = Path("crawled_data_facebook")
        self.cookies_file = Path("cookies_facebook_com.pkl")

    def search_web(self, keyword: str, max_results: int = 10) -> List[Dict[str, str]]:
        """Search the web for a keyword"""
        searcher = WebSearcher()
        results = searcher.search(keyword, max_results)
        
        # Save to JSON file
        safe = re.sub(r"[^a-zA-Z0-9._-]+", "_", keyword).strip("_") or "keyword"
        out_dir = self.web_data_path / "search_results"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"web_search_{safe}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        payload = {
            "keyword": keyword,
            "results": results,
            "count": len(results),
            "max_results": max_results,
            "created_at": datetime.now().isoformat(),
            "source": "web_search"
        }
        
        with open(out_path, 'w', encoding='utf-8') as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        
        logger.info(f"Saved web search results to {out_path}")
        return results

    def search_facebook(self, keyword: str, scroll_count: int = 5) -> List[Dict[str, Any]]:
        """Search Facebook for a keyword"""
        from domain.crawler import FacebookSearcher
        
        # Check login first
        if not self.cookies_file.exists():
             logger.warning("No Facebook cookies found, skipping Facebook search")
             return []

        searcher = FacebookSearcher(cookies_file=str(self.cookies_file), headless=True)
        try:
            if not searcher.load_cookies():
                logger.warning("Facebook cookies invalid, skipping search")
                return []

            safe = re.sub(r"[^a-zA-Z0-9._-]+", "_", keyword).strip("_") or "keyword"
            out_dir = self.fb_data_path / "search_results"
            out_dir.mkdir(parents=True, exist_ok=True)
            out_path = out_dir / f"facebook_search_{safe}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"

            payload = searcher.search_post_links(
                keyword=keyword,
                scroll_count=scroll_count,
                use_recent_posts=False,
                max_links=30,
                save_json_path=str(out_path),
            )

            # Backward-friendly shape: list of items
            return [
                {
                    "href": href,
                    "keyword": keyword,
                    "source": "facebook_search",
                    "content": "",
                    "author": "Unknown",
                }
                for href in payload.get("links", [])
            ]
        except Exception as e:
            logger.error(f"Facebook search error: {e}")
            return []
        finally:
            searcher.close()

# Global instance
search_service = SearchService()
