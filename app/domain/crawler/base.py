from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List

class BaseFacebookCrawler(ABC):
    """
    Abstract base class for Facebook Crawlers.
    Implementations can use Selenium, Apify, or other methods.
    """

    @abstractmethod
    def login(self, email: Optional[str] = None, password: Optional[str] = None, wait_time: int = 60) -> dict:
        """
        Perform login if necessary.
        Returns:
             dict: {"status": "success"|"failed", "message": "..."}
        """
        pass

    @abstractmethod
    def crawl_post(self, post_url: str, crawl_comments: bool = True, max_comments: int = 100) -> Optional[Dict[str, Any]]:
        """
        Crawl a single Facebook post.
        """
        pass

    @abstractmethod
    def crawl_profile(self, profile_url: str, scroll_count: int = 10, crawl_posts: bool = True, crawl_about: bool = True) -> Optional[Dict[str, Any]]:
        """
        Crawl a Facebook profile or page.
        """
        pass

    @abstractmethod
    def crawl_group(self, group_url: str, scroll_count: int = 10, crawl_about: bool = True, crawl_members: bool = False) -> Optional[Dict[str, Any]]:
        """
        Crawl a Facebook group.
        """
        pass

    @abstractmethod
    def close(self):
        """
        Clean up resources.
        """
        pass
