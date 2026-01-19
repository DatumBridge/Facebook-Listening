import time
import hashlib
import json
import os
import re
from datetime import datetime
from urllib.parse import quote_plus, urlparse, parse_qs, urlencode
from typing import List, Dict, Any, Set, Optional, Iterable
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from loguru import logger
from .facebook import FacebookSeleniumCrawler

FILTER_RECENT_POSTS = "eyJyZWNlbnRfcG9zdHM6MCI6IntcIm5hbWVcIjpcInJlY2VudF9wb3N0c1wiLFwiYXJnc1wiOlwiXCJ9In0%3D"

class FacebookSearcher(FacebookSeleniumCrawler):
    """
    Extends FacebookSeleniumCrawler to add Search capabilities
    """
    
    def search_posts(self, keyword: str, scroll_count: int = 5, use_recent_posts: bool = False) -> List[Dict[str, Any]]:
        """
        Search for posts containing keyword using Selenium.

        Notes:
        - Facebook search result DOM changes frequently.
        - We prioritize extracting post links; text content is best-effort.
        """
        self._ensure_logged_in()
        
        logger.info("="*60)
        logger.info(f"🔍 Searching Facebook Posts: {keyword}")
        logger.info("="*60)
        
        q = quote_plus(keyword)
        search_url = f"https://www.facebook.com/search/posts/?q={q}&filters="
        if use_recent_posts:
            search_url += FILTER_RECENT_POSTS
        
        results: List[Dict[str, Any]] = []
        seen_keys: Set[str] = set()
        
        try:
            self.driver.get(search_url)
            time.sleep(5)
            
            # Wait for search results to load
            try:
                WebDriverWait(self.driver, 15).until(
                    EC.presence_of_element_located((By.TAG_NAME, "body"))
                )
            except TimeoutException:
                logger.warning("Page took too long to load")
            
            # Scroll to load more posts
            for i in range(scroll_count):
                self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(3)
                logger.debug(f"Scroll {i+1}/{scroll_count}")
            
            # Extract posts using multiple strategies
            posts = self._extract_posts_from_search_page(keyword)
            
            # Deduplicate and filter
            for post in posts:
                href = post.get("href") or ""
                content = (post.get("content") or "").strip()
                author = (post.get("author") or "").strip() or "Unknown"

                # Key priority: href (best) -> content hash (fallback)
                if href:
                    key = f"href:{href}"
                elif content:
                    key = "content:" + hashlib.md5(content[:300].encode("utf-8")).hexdigest()
                else:
                    continue

                if key in seen_keys:
                    continue
                seen_keys.add(key)

                results.append({
                    "content": content[:500] + ("..." if len(content) > 500 else ""),
                    "href": href or "Unknown",
                    "author": author,
                    "source": "facebook_search",
                    "keyword": keyword,
                })
            
            logger.info(f"Found {len(results)} posts for '{keyword}'")
            return results
            
        except Exception as e:
            logger.error(f"Facebook search failed: {str(e)}", exc_info=True)
            return []

    def search_post_links(
        self,
        keyword: str,
        scroll_count: int = 5,
        use_recent_posts: bool = False,
        max_links: int = 30,
        save_json_path: Optional[str] = None,
        click_to_verify: bool = True,
    ) -> Dict[str, Any]:
        """Search Facebook and return {keyword, links}.

        This is the most stable output for downstream use.
        
        Args:
            keyword: Search keyword
            scroll_count: Number of times to scroll down
            use_recent_posts: Filter for recent posts only
            max_links: Maximum number of links to extract
            save_json_path: Path to save JSON output
            click_to_verify: If True, click on posts to get actual URLs (slower but more accurate)
        """
        self._ensure_logged_in()

        q = quote_plus(keyword)
        search_url = f"https://www.facebook.com/search/posts/?q={q}&filters="
        if use_recent_posts:
            search_url += FILTER_RECENT_POSTS

        self.driver.get(search_url)
        time.sleep(5)

        try:
            WebDriverWait(self.driver, 15).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
        except TimeoutException:
            logger.warning("Page took too long to load")

        for i in range(scroll_count):
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(3)
            logger.debug(f"Scroll {i+1}/{scroll_count}")

        # Try href extraction first (faster) - prioritize photo links
        links = self._extract_post_links_from_search_page(max_links=max_links)
        
        # If click_to_verify enabled and we don't have enough, try clicking
        if click_to_verify and len(links) < max_links:
            click_links = self._get_post_url_by_clicking(max_posts=max_links - len(links))
            # Add click links that aren't already in the list
            existing = set(links)
            for link in click_links:
                if link not in existing:
                    links.append(link)
                    existing.add(link)

        payload = {
            "keyword": keyword,
            "links": links,
            "count": len(links),
            "created_at": datetime.now().isoformat(),
            "source": "facebook_search",
            "search_url": search_url,
        }

        if save_json_path:
            os.makedirs(os.path.dirname(save_json_path) or ".", exist_ok=True)
            with open(save_json_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            logger.info(f"Saved Facebook search links to {save_json_path}")

        return payload

    def _get_post_url_by_clicking(self, max_posts: int = 10) -> List[str]:
        """
        Get actual post URLs by clicking on each post and capturing the URL.
        This is slower but more reliable than parsing href attributes.
        """
        post_urls: List[str] = []
        original_url = self.driver.current_url
        original_window = self.driver.current_window_handle
        
        try:
            # Find clickable post elements - usually the timestamp or "See more" areas
            # Facebook posts have a specific structure with time stamps that link to the post
            post_cards = self.driver.find_elements(
                By.XPATH,
                "//div[contains(@class, 'x1yztbdb')]//a[contains(@href, '__cft__') and @role='link']"
            )
            
            logger.debug(f"Found {len(post_cards)} clickable post elements")
            
            seen_urls = set()
            
            for i, card in enumerate(post_cards[:max_posts * 3]):  # Check more to account for duplicates
                if len(post_urls) >= max_posts:
                    break
                    
                try:
                    # Get aria-label or text to identify if this is a meaningful link
                    aria = card.get_attribute('aria-label') or ''
                    href = card.get_attribute('href') or ''
                    
                    # Skip if it's search navigation
                    if '/search/' in href:
                        continue
                    
                    # Open link in new tab using JavaScript
                    self.driver.execute_script("window.open(arguments[0], '_blank');", href)
                    time.sleep(1)
                    
                    # Switch to new tab
                    new_window = [w for w in self.driver.window_handles if w != original_window]
                    if new_window:
                        self.driver.switch_to.window(new_window[0])
                        time.sleep(2)
                        
                        # Get the final URL after any redirects
                        final_url = self.driver.current_url
                        
                        # Check if it's a valid URL (not search page, not error)
                        if final_url and 'facebook.com' in final_url:
                            if '/search/' not in final_url and final_url not in seen_urls:
                                # Check if page loaded successfully (not error page)
                                page_source = self.driver.page_source.lower()
                                if "this content isn't available" not in page_source:
                                    cleaned = self._clean_facebook_url(final_url)
                                    if cleaned:
                                        seen_urls.add(final_url)
                                        post_urls.append(cleaned)
                                        logger.debug(f"Got post URL: {cleaned[:80]}")
                        
                        # Close the tab and switch back
                        self.driver.close()
                        self.driver.switch_to.window(original_window)
                        
                except Exception as e:
                    logger.debug(f"Error clicking post {i}: {e}")
                    # Make sure we're back to original window
                    try:
                        self.driver.switch_to.window(original_window)
                    except:
                        pass
                    continue
                    
        except Exception as e:
            logger.debug(f"Error in click-to-get-url strategy: {e}")
        finally:
            # Ensure we're back to original window
            try:
                if self.driver.current_window_handle != original_window:
                    self.driver.switch_to.window(original_window)
            except:
                pass
        
        logger.info(f"Got {len(post_urls)} post URLs by clicking")
        return post_urls
    
    def _extract_posts_from_search_page(self, keyword: str) -> List[Dict[str, Any]]:
        """
        Extract posts from Facebook search page using multiple Selenium strategies
        """
        posts: List[Dict[str, Any]] = []

        # Strategy 0: Link-first detection (most reliable)
        try:
            links = self._extract_post_links_from_search_page(max_links=60)
            for href in links:
                posts.append({"content": "", "href": href, "author": ""})
        except Exception as e:
            logger.debug(f"Link-first strategy failed: {e}")
        
        # Strategy 1: Find elements by role="article" using Selenium
        try:
            article_elements = self.driver.find_elements(By.CSS_SELECTOR, 'div[role="article"]')
            logger.debug(f"Found {len(article_elements)} elements with role='article'")
            
            for elem in article_elements:
                post_data = self._extract_post_from_element(elem)
                if post_data:
                    posts.append(post_data)
        except Exception as e:
            logger.debug(f"Strategy 1 failed: {e}")
        
        # Strategy 2: Find by data-pagelet attribute (Facebook feed units)
        try:
            feed_units = self.driver.find_elements(By.CSS_SELECTOR, 'div[data-pagelet^="FeedUnit"]')
            logger.debug(f"Found {len(feed_units)} feed units")
            
            for elem in feed_units:
                post_data = self._extract_post_from_element(elem)
                if post_data:
                    posts.append(post_data)
        except Exception as e:
            logger.debug(f"Strategy 2 failed: {e}")
        
        # Strategy 3: Find by common Facebook post container classes
        try:
            # Facebook often uses these class patterns
            post_containers = self.driver.find_elements(
                By.XPATH,
                "//div[contains(@class, 'x1yztbdb') or contains(@class, 'x1n2onr6') or contains(@class, 'x78zum5')]"
            )
            logger.debug(f"Found {len(post_containers)} potential post containers")
            
            for elem in post_containers[:50]:  # Limit to avoid too many
                try:
                    # Check if element has substantial text content
                    text = elem.text.strip()
                    if len(text) > 0:
                        post_data = self._extract_post_from_element(elem)
                        if post_data:
                            posts.append(post_data)
                except:
                    continue
        except Exception as e:
            logger.debug(f"Strategy 3 failed: {e}")
        
        # Strategy 4: Find by links containing /posts/ or /permalink.php
        try:
            post_links = self.driver.find_elements(
                By.XPATH,
                "//a[contains(@href, '/posts/') or contains(@href, '/permalink.php') or contains(@href, '/story.php') or contains(@href, '/photo.php') or (contains(@href, '/groups/') and (contains(@href, '/permalink/') or contains(@href, '/posts/')))]"
            )
            logger.debug(f"Found {len(post_links)} post links")
            
            for link_elem in post_links[:30]:  # Limit
                try:
                    # Get parent container
                    parent = link_elem.find_element(By.XPATH, "./ancestor::div[1]")
                    post_data = self._extract_post_from_element(parent)
                    if post_data:
                        # Update href from the link
                        href = link_elem.get_attribute('href')
                        if href:
                            post_data['href'] = self._clean_facebook_url(href)
                        posts.append(post_data)
                except:
                    continue
        except Exception as e:
            logger.debug(f"Strategy 4 failed: {e}")
        
        return posts

    def _extract_post_links_from_search_page(self, max_links: int = 30) -> List[str]:
        """Extract post URLs from current search page.

        Facebook 2024+ hides direct post URLs in search results.
        Priority order:
        1. Photo links (contain actual post IDs via fbid/set params)
        2. Stories links (direct content)
        3. Video links
        4. Profile/Page links (author pages - indirect but useful)
        5. Watch links (hashtag exploration)
        
        Returns a deduped, order-preserving list.
        """
        seen: Set[str] = set()
        out: List[str] = []

        def add_link(url: str) -> bool:
            """Add link if valid and not seen. Returns True if limit reached."""
            if not url or url in seen:
                return False
            # Skip search navigation links
            if '/search/' in url:
                return False
            # Skip incomplete URLs (just domain or single path segment)
            if url in ['https://www.facebook.com', 'https://www.facebook.com/groups', 
                       'https://www.facebook.com/watch', 'https://www.facebook.com/photo']:
                return False
            seen.add(url)
            out.append(url)
            return len(out) >= max_links

        # Strategy 1: Photo links - HIGHEST PRIORITY (contain actual post IDs)
        try:
            photo_links = self.driver.find_elements(
                By.XPATH, 
                "//a[contains(@href, '/photo/') or contains(@href, '/photo?')]"
            )
            logger.debug(f"Found {len(photo_links)} photo links")
            
            for link in photo_links[:max_links]:
                try:
                    href = (link.get_attribute("href") or "").strip()
                    if not href or '/search/' in href:
                        continue
                    cleaned = self._clean_facebook_url(href)
                    if cleaned and add_link(cleaned):
                        return out
                except Exception:
                    continue
        except Exception as e:
            logger.debug(f"Strategy 1 (photo links) failed: {e}")

        # Strategy 2: Stories links - direct content
        try:
            story_links = self.driver.find_elements(By.XPATH, "//a[contains(@href, '/stories/')]")
            logger.debug(f"Found {len(story_links)} story links")
            
            for link in story_links:
                try:
                    href = (link.get_attribute("href") or "").strip()
                    if href and '/search/' not in href:
                        cleaned = self._clean_facebook_url(href)
                        if cleaned and add_link(cleaned):
                            return out
                except Exception:
                    continue
        except Exception as e:
            logger.debug(f"Strategy 2 (story links) failed: {e}")

        # Strategy 3: Direct post/video links
        try:
            direct_patterns = [
                "//a[contains(@href, '/posts/')]",
                "//a[contains(@href, 'story_fbid')]",
                "//a[contains(@href, '/permalink/')]",
                "//a[contains(@href, '/videos/') and not(contains(@href, '/search/'))]",
                "//a[contains(@href, '/reel/')]",
            ]
            
            for pattern in direct_patterns:
                try:
                    links = self.driver.find_elements(By.XPATH, pattern)
                    for link in links:
                        href = (link.get_attribute("href") or "").strip()
                        if href and '/search/' not in href:
                            cleaned = self._clean_facebook_url(href)
                            if cleaned and add_link(cleaned):
                                return out
                except Exception:
                    continue
        except Exception as e:
            logger.debug(f"Strategy 3 (direct links) failed: {e}")

        # Strategy 4: Profile/Page links with aria-label (content authors)
        try:
            profile_links = self.driver.find_elements(
                By.XPATH,
                "//a[@aria-label and contains(@href, '__cft__') and not(contains(@href, '/search/'))]"
            )
            logger.debug(f"Found {len(profile_links)} profile/page links")
            
            for link in profile_links:
                try:
                    href = (link.get_attribute("href") or "").strip()
                    if not href or '/search/' in href:
                        continue
                    
                    # Skip hashtag links
                    if '/hashtag/' in href or '/watch/hashtag/' in href:
                        continue
                    
                    cleaned = self._clean_facebook_url(href)
                    if cleaned and add_link(cleaned):
                        return out
                except Exception:
                    continue
        except Exception as e:
            logger.debug(f"Strategy 4 (profile links) failed: {e}")

        # Strategy 5: Watch/hashtag links (useful for exploration)
        try:
            watch_links = self.driver.find_elements(
                By.XPATH,
                "//a[contains(@href, '/watch/') and not(contains(@href, '/search/'))]"
            )
            logger.debug(f"Found {len(watch_links)} watch links")
            
            for link in watch_links:
                try:
                    href = (link.get_attribute("href") or "").strip()
                    if href and '/search/' not in href:
                        cleaned = self._clean_facebook_url(href)
                        if cleaned and add_link(cleaned):
                            return out
                except Exception:
                    continue
        except Exception as e:
            logger.debug(f"Strategy 5 (watch links) failed: {e}")

        # Strategy 6: Group links
        try:
            group_links = self.driver.find_elements(
                By.XPATH,
                "//a[contains(@href, '/groups/') and not(contains(@href, '/search/'))]"
            )
            logger.debug(f"Found {len(group_links)} group links")
            
            for link in group_links:
                try:
                    href = (link.get_attribute("href") or "").strip()
                    if href and '/search/' not in href:
                        cleaned = self._clean_facebook_url(href)
                        if cleaned and add_link(cleaned):
                            return out
                except Exception:
                    continue
        except Exception as e:
            logger.debug(f"Strategy 6 (group links) failed: {e}")

        # Strategy 7: Timestamp links - often contain direct post URLs
        try:
            # Look for abbr elements (Facebook uses these for timestamps)
            # and their parent links
            timestamp_links = self.driver.find_elements(
                By.XPATH,
                "//a[.//abbr or contains(@aria-label, 'ago') or contains(@aria-label, 'giờ') or contains(@aria-label, 'phút') or contains(@aria-label, 'ngày')]"
            )
            logger.debug(f"Found {len(timestamp_links)} timestamp links")
            
            for link in timestamp_links:
                try:
                    href = (link.get_attribute("href") or "").strip()
                    if href and '/search/' not in href:
                        cleaned = self._clean_facebook_url(href)
                        if cleaned and add_link(cleaned):
                            return out
                except Exception:
                    continue
        except Exception as e:
            logger.debug(f"Strategy 7 (timestamp links) failed: {e}")

        # Strategy 8: Links with post identifiers (pfbid)
        try:
            pfbid_links = self.driver.find_elements(
                By.XPATH,
                "//a[contains(@href, 'pfbid')]"
            )
            logger.debug(f"Found {len(pfbid_links)} pfbid links")
            
            for link in pfbid_links:
                try:
                    href = (link.get_attribute("href") or "").strip()
                    if href and '/search/' not in href:
                        cleaned = self._clean_facebook_url(href)
                        if cleaned and add_link(cleaned):
                            return out
                except Exception:
                    continue
        except Exception as e:
            logger.debug(f"Strategy 8 (pfbid links) failed: {e}")

        logger.info(f"Extracted {len(out)} post links from search page")
        return out
    
    def _extract_post_from_element(self, element) -> Optional[Dict[str, Any]]:
        """
        Extract post data from a Selenium WebElement
        """
        try:
            post_data: Dict[str, Any] = {
                'content': '',
                'href': '',
                'author': ''
            }

            # Extract post link first (more reliable than text)
            try:
                links = element.find_elements(By.TAG_NAME, 'a')
                for link in links:
                    href = (link.get_attribute('href') or '').strip()
                    if not href:
                        continue
                    if self._looks_like_post_url(href):
                        post_data['href'] = self._clean_facebook_url(href)
                        break
            except Exception:
                pass
            
            # Extract text content (best-effort)
            try:
                # Common FB message container
                msg_parts = []
                for node in element.find_elements(By.CSS_SELECTOR, 'div[data-ad-preview="message"]'):
                    t = (node.text or '').strip()
                    if t:
                        msg_parts.append(t)

                if msg_parts:
                    post_data['content'] = "\n".join(msg_parts).strip()
                else:
                    text_content = (element.text or '').strip()
                    post_data['content'] = text_content
            except Exception:
                pass
            
            # If still missing href, try a broad scan of any descendant <a>
            if not post_data['href']:
                try:
                    links = element.find_elements(By.TAG_NAME, 'a')
                    for link in links:
                        href = (link.get_attribute('href') or '').strip()
                        if href and self._looks_like_post_url(href):
                            post_data['href'] = self._clean_facebook_url(href)
                            break
                except Exception:
                    pass
            
            # Extract author name (usually in strong or h4 or first link)
            try:
                # Try to find author in strong tag
                author_elem = element.find_elements(By.TAG_NAME, 'strong')
                if author_elem:
                    post_data['author'] = author_elem[0].text.strip()
                else:
                    # Try to find in first link that might be profile
                    links = element.find_elements(By.TAG_NAME, 'a')
                    for link in links[:3]:  # Check first 3 links
                        href = link.get_attribute('href')
                        if href and 'facebook.com' in href and '/posts/' not in href:
                            text = link.text.strip()
                            if text and len(text) > 1 and len(text) < 100:
                                post_data['author'] = text
                                break
            except:
                pass
            
            # Accept if we got at least href or content
            if post_data.get('href') or post_data.get('content'):
                return post_data
            return None
            
        except Exception as e:
            logger.debug(f"Error extracting post from element: {e}")
            return None
    
    def _clean_facebook_url(self, url: str) -> str:
        """
        Clean Facebook URL by removing tracking parameters.
        Handles both old (/posts/123) and new (pfbid, __cft__) formats.
        """
        if not url:
            return ''

        url = url.strip()

        # Ensure full URL first
        if url.startswith('/'):
            url = 'https://www.facebook.com' + url
        elif not url.startswith('http'):
            url = 'https://www.facebook.com/' + url.lstrip('/')

        try:
            parsed = urlparse(url)
            path = parsed.path or ''
            
            # Skip search navigation URLs
            if path.startswith('/search/'):
                return ''

            # Determine which query params to keep based on URL type
            keep_keys: Set[str] = set()
            
            if path.endswith('/story.php') or path.endswith('/permalink.php'):
                keep_keys = {"story_fbid", "id", "fbid"}
            elif path.endswith('/photo.php') or path.startswith('/photo'):
                # Photo URLs need fbid and set params
                keep_keys = {"fbid", "set", "id"}
            elif path.endswith('/video.php'):
                keep_keys = {"v", "id"}
            elif '/profile.php' in path:
                # Profile URLs need id param
                keep_keys = {"id"}
            # For other paths (page names, groups with path), drop all query params
            # The path itself contains the identity

            if keep_keys:
                qs = parse_qs(parsed.query)
                filtered = {k: qs[k] for k in keep_keys if k in qs}
                query = urlencode(filtered, doseq=True)
            else:
                query = ''

            # Build clean URL
            cleaned = parsed._replace(query=query, fragment='').geturl()
            
            # Remove trailing slashes for consistency (except root)
            if cleaned.endswith('/') and len(cleaned) > len('https://www.facebook.com/'):
                cleaned = cleaned.rstrip('/')
            
            return cleaned
        except Exception:
            # Fallback: strip fragment and common tracking params
            base = url.split('#')[0]
            if '?' in base:
                base = base.split('?')[0]
            return base

    def _looks_like_post_url(self, url: str) -> bool:
        """Check if URL looks like a Facebook post/content URL (not navigation/hashtag)."""
        if not url:
            return False

        # Must be Facebook domain or relative path
        if 'facebook.com' not in url and not url.startswith('/'):
            return False
        
        # Skip navigation/non-content URLs
        skip_patterns = [
            '/search/',
            '/watch/hashtag/',
            '/hashtag/',
            '/help/',
            '/policies/',
            '/login',
            '/settings/',
            '/notifications/',
            '/messages/',
            '/friends/',
            '/marketplace/',
            '/gaming/',
            '/bookmarks/',
            '/saved/',
            '/events/',
        ]
        
        if any(p in url for p in skip_patterns):
            return False

        # Direct content patterns - these are definitely posts
        direct_content_patterns = [
            '/posts/',
            '/permalink.php',
            '/story.php',
            '/photo.php',
            '/photo/',
            '/photo?',
            '/video.php',
            '/videos/',
            '/permalink/',
            '/stories/',
            '/reel/',
        ]

        if any(p in url for p in direct_content_patterns):
            return True

        # For groups, require /permalink/ or /posts/ to be an actual post
        if '/groups/' in url:
            return '/permalink/' in url or '/posts/' in url
        
        # Skip /watch/ without video content (hashtag pages)
        if '/watch/' in url:
            # Only accept if it's an actual video watch URL
            return '/watch/?' in url or re.search(r'/watch/\d+', url) is not None

        # Profile/page URLs - these link to content authors
        # Accept them since they're the best we can get from search results
        parsed = urlparse(url)
        path = parsed.path.rstrip('/')
        
        if path and path != '/':
            # Accept profile.php with id
            if '/profile.php' in path:
                return 'id=' in url
            # Accept page/profile paths (single segment like /PageName)
            path_parts = [p for p in path.split('/') if p]
            if len(path_parts) == 1:
                # Single segment = page or profile name
                return True
            # Accept group paths
            if path_parts and path_parts[0] == 'groups' and len(path_parts) >= 2:
                return True

        return False
