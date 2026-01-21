import os
import json
import instructor
from schemas.analysis import ContentAnalysis
from loguru import logger
from typing import Optional, Dict, Any, List
from tenacity import retry, stop_after_attempt, retry_if_exception_type, wait_exponential
from dotenv import load_dotenv

from core.llm import aihub_llm_factory, token_manager, TokenExpiredError

load_dotenv()


class LLMProcessor:
    def __init__(self):
        self.llm_factory = aihub_llm_factory
        self.token_manager = token_manager
        self.model_id = os.getenv("AIHUB_MODEL_ID", "445de189-9931-49c3-99aa-24c4f353e523")
        logger.info(f"LLMProcessor initialized with AIHub model: {self.model_id}")
    
    def _create_instructor_client(self):
        """Create instructor client with fresh token"""
        openai_client = self.llm_factory.create_openai_client()
        return instructor.from_openai(openai_client)

    def _build_analysis_prompt(self, text: str) -> str:
        allowed_sentiments = "positive | neutral | negative"
        allowed_intents = "complaint | inquiry | praise | news | spam | other"

        return (
            "ROLE: You are a senior social listening analyst.\n"
            "TASK: Convert one social media post into a single JSON object that matches the given schema.\n\n"
            "INSTRUCTIONS:\n"
            "1) Read the content carefully; it may include slang, sarcasm, emojis, abbreviations.\n"
            "2) Determine sentiment and intent from the author's perspective (not the brand's).\n"
            "3) Extract 3-8 concise topics (short phrases). Avoid duplicates.\n"
            "4) Write a ONE-SENTENCE summary, faithful to the text, no extra facts.\n\n"
            "CONSTRAINTS:\n"
            f"- sentiment must be one of: {allowed_sentiments}.\n"
            "- sentiment_score must be a float in [-1.0, 1.0]. Use: negative < -0.2, neutral [-0.2, 0.2], positive > 0.2.\n"
            f"- intent must be one of: {allowed_intents}.\n"
            "- If the content is too ambiguous/empty, choose: sentiment='neutral', sentiment_score=0.0, intent='other', topics=[].\n"
            "- Keep topics in the same language as the input when possible.\n\n"
            "OUTPUT FORMAT RULES:\n"
            "- Output ONLY valid JSON (no Markdown, no code fences, no extra keys).\n"
            "- The JSON object must contain exactly these keys: sentiment, sentiment_score, topics, summary, intent.\n\n"
            "CONTENT:\n"
            f"""{text}"""
        )

    def _build_post_analysis_prompt(self, data: Dict[str, Any]) -> str:
        """
        Build analysis prompt with post content, reactions, and comments.
        """
        allowed_sentiments = "positive | neutral | negative"
        allowed_intents = "complaint | inquiry | praise | news | spam | other"
        
        reactions = data.get("reactions", {})
        comments = data.get("comments", [])
        
        # Format reactions info
        reactions_text = (
            f"- Total reactions: {reactions.get('total', 0)}\n"
            f"- Like: {reactions.get('like', 0)}\n"
            f"- Love: {reactions.get('love', 0)}\n"
            f"- Care: {reactions.get('care', 0)}\n"
            f"- Haha: {reactions.get('haha', 0)}\n"
            f"- Wow: {reactions.get('wow', 0)}\n"
            f"- Sad: {reactions.get('sad', 0)}\n"
            f"- Angry: {reactions.get('angry', 0)}"
        )
        
        # Format comments (limit to first 50 to avoid token overflow)
        comments_text = ""
        if comments:
            comments_sample = comments[:50]
            comments_text = "\n".join([f"- {c}" for c in comments_sample])
            if len(comments) > 50:
                comments_text += f"\n... and {len(comments) - 50} more comments"
        else:
            comments_text = "(No comments available)"
        
        return (
            "ROLE: You are a senior social listening analyst specializing in brand monitoring.\n"
            "TASK: Analyze the social media post with its engagement data to determine sentiment, topics, and intent.\n\n"
            
            "ANALYSIS GUIDELINES:\n"
            "1) Read the POST CONTENT carefully; consider slang, sarcasm, emojis, abbreviations.\n"
            "2) Use REACTION DATA to inform sentiment analysis:\n"
            "   - High ANGRY reactions => Strong indicator of NEGATIVE sentiment\n"
            "   - High LOVE/CARE/WOW reactions => Strong indicator of POSITIVE sentiment\n"
            "   - Mostly LIKE reactions only => Usually indicates NEUTRAL sentiment\n"
            "   - High SAD reactions => May indicate negative or empathetic response\n"
            "   - High HAHA reactions => Could be positive (humor) or negative (mockery)\n"
            "3) Analyze COMMENTS to understand audience reception:\n"
            "   - Look for complaints, praises, questions in comments\n"
            "   - Comments reveal how audience perceives the post\n"
            "   - Negative comments with complaints => Reinforces negative sentiment\n"
            "   - Positive/supportive comments => Reinforces positive sentiment\n"
            "4) Determine intent from the POST AUTHOR's perspective (not commenters').\n"
            "5) Extract 3-8 concise topics from the post content.\n"
            "6) Write a ONE-SENTENCE summary, faithful to the text.\n\n"
            
            "CONSTRAINTS:\n"
            f"- sentiment must be one of: {allowed_sentiments}.\n"
            "- sentiment_score must be a float in [-1.0, 1.0]:\n"
            "  * negative: < -0.2 (use -0.8 to -1.0 for strong negative with angry reactions)\n"
            "  * neutral: -0.2 to 0.2\n"
            "  * positive: > 0.2 (use 0.8 to 1.0 for strong positive with love/care reactions)\n"
            f"- intent must be one of: {allowed_intents}.\n"
            "- Keep topics in the same language as the input.\n\n"
            
            "OUTPUT FORMAT:\n"
            "- Output ONLY valid JSON with keys: sentiment, sentiment_score, topics, summary, intent.\n\n"
            
            "=== POST DATA ===\n\n"
            f"PAGE/AUTHOR: {data.get('page_name', 'Unknown')}\n"
            f"TIME: {data.get('time', 'Unknown')}\n\n"
            
            f"POST CONTENT:\n{data.get('post_content', '')}\n\n"
            
            f"REACTION DATA:\n{reactions_text}\n\n"
            
            f"ENGAGEMENT:\n"
            f"- Comments: {data.get('comments_count', 0)}\n"
            f"- Shares: {data.get('shares_count', 0)}\n\n"
            
            f"SAMPLE COMMENTS:\n{comments_text}"
        )

    @retry(
        stop=stop_after_attempt(2),
        retry=retry_if_exception_type(TokenExpiredError),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        before_sleep=lambda retry_state: logger.warning(
            f"Token expired, refreshing and retrying... (attempt {retry_state.attempt_number})"
        )
    )
    async def analyze_text(self, text: str) -> Optional[ContentAnalysis]:
        """
        Analyze text using AIHub LLM to extract structured data.
        Includes automatic token refresh on 401 errors.
        """
        try:
            logger.info(f"Analyzing text of length {len(text)}")
            
            # Create fresh instructor client with current token
            client = self._create_instructor_client()
            
            # Using instructor to get structured output
            resp = client.chat.completions.create(
                model=self.model_id,
                response_model=ContentAnalysis,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are a senior social listening analyst."
                            " Return ONLY a JSON object that matches the provided schema exactly."
                            " No markdown, no extra keys."
                            " Follow constraints for sentiment, sentiment_score range, and intent enum."
                            " Summary must be one sentence and factual."
                        )
                    },
                    {
                        "role": "user",
                        "content": self._build_analysis_prompt(text)
                    }
                ],
                max_retries=2
            )
            return resp
            
        except Exception as e:
            error_str = str(e).lower()
            # Check for authentication errors (401)
            if "401" in error_str or "unauthorized" in error_str or "authentication" in error_str:
                logger.warning("Token expired or invalid, invalidating and retrying...")
                self.token_manager.invalidate_token()
                raise TokenExpiredError(f"Token expired: {e}")
            
            logger.error(f"LLM analysis failed: {e}")
            return None

    @retry(
        stop=stop_after_attempt(2),
        retry=retry_if_exception_type(TokenExpiredError),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        before_sleep=lambda retry_state: logger.warning(
            f"Token expired, refreshing and retrying... (attempt {retry_state.attempt_number})"
        )
    )
    async def analyze_post(self, data: Dict[str, Any]) -> Optional[ContentAnalysis]:
        """
        Analyze a social media post with reactions and comments data.
        Uses enriched prompt that considers:
        - Post content
        - Reaction breakdown (like, love, care, haha, wow, sad, angry)
        - Comment contents for sentiment validation
        
        Args:
            data: Dict containing post_content, reactions, comments, etc.
        
        Returns:
            ContentAnalysis with sentiment, topics, summary, and intent
        """
        try:
            post_content = data.get("post_content", "")
            comments_count = len(data.get("comments", []))
            logger.info(f"Analyzing post (content length: {len(post_content)}, comments: {comments_count})")
            
            # Create fresh instructor client with current token
            client = self._create_instructor_client()
            
            # Using instructor to get structured output
            resp = client.chat.completions.create(
                model=self.model_id,
                response_model=ContentAnalysis,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are a senior social listening analyst specializing in brand monitoring."
                            " Analyze social media posts considering content, reactions, and comments."
                            " Return ONLY a JSON object that matches the provided schema exactly."
                            " Use reaction data to validate sentiment:"
                            " - High angry reactions indicate negative sentiment"
                            " - High love/care/wow reactions indicate positive sentiment"
                            " - Mostly like reactions indicate neutral sentiment"
                            " Consider comment sentiment to reinforce your analysis."
                            " No markdown, no extra keys."
                        )
                    },
                    {
                        "role": "user",
                        "content": self._build_post_analysis_prompt(data)
                    }
                ],
                max_retries=2
            )
            return resp
            
        except Exception as e:
            error_str = str(e).lower()
            # Check for authentication errors (401)
            if "401" in error_str or "unauthorized" in error_str or "authentication" in error_str:
                logger.warning("Token expired or invalid, invalidating and retrying...")
                self.token_manager.invalidate_token()
                raise TokenExpiredError(f"Token expired: {e}")
            
            logger.error(f"LLM post analysis failed: {e}")
            return None


# Global instance
llm_processor = LLMProcessor()
