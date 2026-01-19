import os
import instructor
from schemas.analysis import ContentAnalysis
from loguru import logger
from typing import Optional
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


# Global instance
llm_processor = LLMProcessor()
