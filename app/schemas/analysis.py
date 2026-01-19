from pydantic import BaseModel, Field
from typing import List, Literal, Optional

class ContentAnalysis(BaseModel):
    """Schema for content analysis result from LLM"""
    
    sentiment: Literal['positive', 'neutral', 'negative'] = Field(
        ..., description="Dominant sentiment of the content"
    )
    sentiment_score: float = Field(
        ..., description="Sentiment score from -1.0 (negative) to 1.0 (positive)"
    )
    
    topics: List[str] = Field(
        ..., description="Main topics discussed (e.g., 'Customer Service', 'Pricing', 'Feature Request')"
    )
    
    summary: str = Field(..., description="Concise 1-sentence summary of the content")
    
    intent: Literal['complaint', 'inquiry', 'praise', 'news', 'spam', 'other'] = Field(
        ..., description="User intent classification"
    )

class ProcessedPost(BaseModel):
    """Schema for a fully processed post stored in DB"""
    original_id: str
    source: str
    url: str
    content: str
    author: Optional[str] = None
    crawled_at: str
    analysis: Optional[ContentAnalysis] = None
