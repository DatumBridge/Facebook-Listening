# ==================== FACEBOOK VISION EXTRACTOR ====================
"""
Facebook Vision Extractor - Extract post information using LLM Vision API

Uses Google Gemini Vision API to extract structured data from Facebook post screenshots.
Includes sentiment analysis based on reactions and comments.

Requirements:
- GOOGLE_API_KEY environment variable
- langchain-google-genai package
"""

import os
import json
import base64
import re
from typing import Dict, List, Any, Optional
from pathlib import Path
from loguru import logger

try:
    from langchain_google_genai import ChatGoogleGenerativeAI
    from langchain_core.messages import HumanMessage, SystemMessage
    HAS_LANGCHAIN = True
except ImportError:
    HAS_LANGCHAIN = False
    logger.warning("langchain-google-genai not installed. Vision extraction unavailable.")


class FacebookVisionExtractor:
    """
    Extract Facebook post information from screenshot using Gemini Vision API
    """
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize vision extractor
        
        Args:
            api_key: Google API key (defaults to GOOGLE_API_KEY env var)
        """
        if not HAS_LANGCHAIN:
            raise ImportError("langchain-google-genai is required for vision extraction")
        
        self.api_key = api_key or os.getenv("GOOGLE_API_KEY")
        if not self.api_key:
            raise ValueError("GOOGLE_API_KEY environment variable is required")
        
        self.llm = ChatGoogleGenerativeAI(
            model=os.getenv("GEMINI_MODEL", "gemini-2.0-flash-exp"),
            google_api_key=self.api_key,
            temperature=0.1,  # Low temperature for consistent extraction
            convert_system_message_to_human=True
        )
        
        self.system_prompt = """Bạn là một chuyên gia trích xuất thông tin từ Facebook post.
Nhiệm vụ của bạn là phân tích screenshot và trả về JSON chính xác với format được yêu cầu.
Chỉ trả về JSON hợp lệ, không thêm text giải thích."""
    
    def extract_from_screenshot(
        self, 
        screenshot_path: str, 
        comments: List[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        """
        Extract post information from screenshot using Gemini Vision
        
        Args:
            screenshot_path: Path to screenshot image file
            comments: List of comments already extracted
            
        Returns:
            Dict with extracted post data or None if failed
        """
        try:
            # Read and encode image
            if not os.path.exists(screenshot_path):
                logger.error(f"Screenshot not found: {screenshot_path}")
                return None
            
            with open(screenshot_path, 'rb') as f:
                image_data = f.read()
            
            # Format comments for prompt
            comments_text = self._format_comments_for_prompt(comments)
            
            # Create user prompt
            user_prompt = self._create_extraction_prompt(comments_text)
            
            # Create messages with image
            # For Gemini via langchain, use base64 data URI format
            image_base64 = base64.b64encode(image_data).decode()
            
            messages = [
                SystemMessage(content=self.system_prompt),
                HumanMessage(
                    content=[
                        user_prompt,
                        {
                            "type": "image_url",
                            "image_url": f"data:image/png;base64,{image_base64}"
                        }
                    ]
                )
            ]
            
            # Call LLM
            logger.info("Calling Gemini Vision API for extraction...")
            response = self.llm.invoke(messages)
            response_text = response.content.strip()
            
            # Parse JSON from response
            extracted_data = self._parse_json_response(response_text)
            
            if extracted_data:
                # Post-process sentiment analysis: override if angry in top 3
                extracted_data['sentiment_analysis'] = self._analyze_sentiment(
                    extracted_data
                )
                logger.success("Successfully extracted post data from screenshot")
                return extracted_data
            else:
                logger.warning("Failed to parse JSON from LLM response")
                return None
                
        except Exception as e:
            logger.error(f"Error extracting from screenshot: {str(e)}", exc_info=True)
            return None
    
    def _format_comments_for_prompt(self, comments: List[Dict[str, Any]]) -> str:
        """Format comments list for prompt"""
        if not comments:
            return "Không có comments."
        
        formatted = []
        for i, comment in enumerate(comments[:50], 1):  # Limit to 50 comments
            author = comment.get('author', 'Unknown')
            content = comment.get('content', '')
            timestamp = comment.get('timestamp', '')
            formatted.append(f"{i}. {author}: {content} ({timestamp})")
        
        return "\n".join(formatted)
    
    def _create_extraction_prompt(self, comments_text: str) -> str:
        """Create prompt for extraction"""
        return f"""Hãy phân tích screenshot này và trả về JSON với format:
{{
  "author": "Tên tác giả",
  "content": "Nội dung post",
  "timestamp": "Thời gian đăng",
  "reactions": {{
    "total": số_lượng,
    "like": số_lượng,
    "love": số_lượng,
    "haha": số_lượng,
    "wow": số_lượng,
    "sad": số_lượng,
    "angry": số_lượng
  }},
  "top_3_reactions": ["reaction1", "reaction2", "reaction3"],
  "shares_count": số_lượng,
  "comments_count": số_lượng,
  "sentiment_analysis": "positive|neutral|negative"
}}

QUAN TRỌNG - Phân biệt các loại reactions:
- "like": Thumbs up icon (👍), màu xanh dương
- "love": Heart icon (❤️), màu đỏ/hồng
- "care": Care icon (🤗), màu vàng ôm trái tim đỏ
- "haha": Laughing icon (😂), màu vàng
- "wow": Surprised icon (😮), màu vàng
- "sad": Sad icon (😢), màu vàng
- "angry": Angry icon (😠), màu đỏ
  + Angry có biểu cảm giận dữ, mắt lông mày nhíu lại, màu đỏ
  + Wow có biểu cảm ngạc nhiên, mắt tròn, màu vàng
  + Sad có biểu cảm buồn, nước mắt, màu vàng

QUAN TRỌNG về top_3_reactions:
- Top 3 reactions thường nằm giữa phần nội dung post và comments, vì vậy cần quan sát kỹ để tránh lỗi.
- Phải là 3 reactions có số lượng NHIỀU NHẤT, sắp xếp theo thứ tự giảm dần
- Nếu "angry" có số lượng cao, PHẢI có trong top_3_reactions
- Chỉ liệt kê reactions thực sự có trong screenshot, không thêm reactions không có
- Nếu có ít hơn 3 reactions, thì trả về đúng các reactions có trong screenshot

QUAN TRỌNG về sentiment_analysis:
- Phân tích dựa trên:
  1. Reactions: Nếu "angry" thuộc top 3 reactions → RẤT CÓ THỂ là negative
  2. Comments: Đọc nội dung comments để đánh giá sentiment
  3. Kết hợp cả hai yếu tố để đưa ra kết luận:
     - "positive": Nhiều like/love/haha, comments tích cực, KHÔNG có angry trong top 3
     - "negative": Nhiều angry/sad trong top 3, comments tiêu cực, chỉ trích
     - "neutral": Không có dấu hiệu rõ ràng tích cực hay tiêu cực

Danh sách comments đã crawl:
{comments_text}

Chỉ trả về JSON hợp lệ, không thêm text giải thích."""
    
    def _parse_json_response(self, response_text: str) -> Optional[Dict[str, Any]]:
        """Parse JSON from LLM response"""
        try:
            # Try direct JSON parse first
            return json.loads(response_text)
        except json.JSONDecodeError:
            # Try to extract JSON from markdown code blocks
            json_match = re.search(r'```(?:json)?\s*(\{[\s\S]*\})\s*```', response_text)
            if json_match:
                try:
                    return json.loads(json_match.group(1))
                except:
                    pass
            
            # Try to find JSON object in text
            json_match = re.search(r'\{[\s\S]*\}', response_text)
            if json_match:
                try:
                    return json.loads(json_match.group(0))
                except:
                    pass
            
            logger.warning(f"Could not parse JSON from response: {response_text[:200]}")
            return None
    
    def _analyze_sentiment(
        self, 
        extracted_data: Dict[str, Any]
    ) -> str:
        """
        Analyze sentiment: Use LLM result, override to negative if angry in top 3
        
        Args:
            extracted_data: Data extracted from LLM (already contains sentiment_analysis)
            
        Returns:
            "positive", "neutral", or "negative"
        """
        try:
            # Get sentiment from LLM
            llm_sentiment = extracted_data.get('sentiment_analysis', 'neutral')
            
            # Get top 3 reactions
            top_3_reactions = extracted_data.get('top_3_reactions', [])
            
            # Simple rule: If angry is in top 3 reactions, override to negative
            if 'angry' in top_3_reactions:
                logger.info("Angry reaction detected in top 3, overriding sentiment to negative")
                return "negative"
            
            # Otherwise, use LLM's sentiment analysis
            return llm_sentiment
                
        except Exception as e:
            logger.warning(f"Error in sentiment analysis: {e}")
            return "neutral"  # Default safe value

