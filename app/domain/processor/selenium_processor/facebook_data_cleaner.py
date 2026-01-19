# ==================== FACEBOOK DATA CLEANER ====================
"""
Facebook Data Cleaner - Clean and structure Facebook post data for data warehouse.

Includes:
- Content cleaning and normalization
- Reaction extraction (total and by type)
- Comment processing with sentiment analysis
- Overall post sentiment calculation

Requirements:
pip install transformers torch underthesea
"""

import re
import json
import os
from datetime import datetime
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, asdict, field
from loguru import logger

# Optional: HuggingFace transformers for advanced Vietnamese sentiment
try:
    from transformers import pipeline, AutoTokenizer, AutoModelForSequenceClassification
    import torch
    HAS_TRANSFORMERS = True
except ImportError:
    HAS_TRANSFORMERS = False
    logger.warning("transformers not installed. Advanced Vietnamese sentiment unavailable.")


# ==================== DATA CLASSES ====================

@dataclass
class ReactionDetails:
    """Reaction counts by type"""
    total: int = 0
    like: int = 0
    love: int = 0
    haha: int = 0
    wow: int = 0
    sad: int = 0
    angry: int = 0


@dataclass
class SentimentResult:
    """Sentiment analysis result"""
    score: float = 0.0  # -1.0 to 1.0
    label: str = "neutral"  # positive, neutral, negative
    confidence: float = 0.0


@dataclass
class CommentData:
    """Structured comment data"""
    id: str = ""
    author: str = ""
    content: str = ""
    timestamp: str = ""
    sentiment: Optional[SentimentResult] = None
    reactions_count: int = 0
    replies: List['CommentData'] = field(default_factory=list)


@dataclass
class CleanedPostData:
    """Cleaned and structured Facebook post data"""
    post_id: str = ""
    url: str = ""
    author: str = ""
    content: str = ""
    timestamp: str = ""
    crawled_at: str = ""
    
    reactions: ReactionDetails = field(default_factory=ReactionDetails)
    shares_count: int = 0
    comments_count: int = 0
    
    comments: List[CommentData] = field(default_factory=list)
    
    # Overall sentiment based on comments
    sentiment_analysis: Dict[str, Any] = field(default_factory=dict)
    
    # Images
    images: List[str] = field(default_factory=list)


# ==================== VIETNAMESE SENTIMENT ANALYZER ====================

class VietnameseSentimentAnalyzer:
    """
    Sentiment analyzer with Vietnamese language support.
    
    Modes:
    - simple: Keyword-based analysis (fast, no dependencies)
    - advanced: HuggingFace transformer model (more accurate, requires GPU/CPU)
    """
    
    # Vietnamese positive keywords
    POSITIVE_WORDS = [
        'tốt', 'hay', 'tuyệt', 'xuất sắc', 'đẹp', 'thích', 'yêu', 'tuyệt vời',
        'tuyệt hảo', 'hoàn hảo', 'chất lượng', 'ủng hộ', 'cảm ơn', 'cám ơn',
        'hài lòng', 'vui', 'vui vẻ', 'hạnh phúc', 'tích cực', 'ổn', 'ok', 'nice',
        'good', 'great', 'excellent', 'amazing', 'wonderful', 'love', 'like',
        'best', 'awesome', 'fantastic', 'perfect', 'happy', 'satisfied',
        'recommend', 'đỉnh', 'max', 'xịn', 'ngon', 'cool', 'pro', 'win',
        'giỏi', 'chuẩn', 'phê', 'mê', '❤️', '👍', '💚', '💙', '🎉', '👏', '🥰',
        'chúc mừng', 'thành công', 'may mắn', 'thuận lợi', 'tin tưởng'
    ]
    
    # Vietnamese negative keywords
    NEGATIVE_WORDS = [
        'tệ', 'dở', 'chán', 'ghét', 'thất vọng', 'kém', 'tồi', 'xấu', 'lừa đảo',
        'lừa', 'gian', 'scam', 'fake', 'giả', 'thua', 'lỗ', 'mất', 'hỏng',
        'chậm', 'lag', 'bug', 'lỗi', 'phàn nàn', 'khó chịu', 'bực', 'cáu',
        'tức', 'bad', 'terrible', 'awful', 'horrible', 'hate', 'disappointing',
        'worst', 'fail', 'failed', 'sucks', 'useless', 'waste', 'angry', 'sad',
        'không thích', 'không ổn', 'không tốt', 'không hay', 'cực kỳ tệ',
        'đừng', 'tránh', 'cảnh báo', 'nguy hiểm', '😡', '👎', '💀', '😤', '😠',
        'phốt', 'bóc phốt', 'vấn đề', 'sự cố', 'khủng hoảng', 'rủi ro'
    ]
    
    # Intensifiers (amplify sentiment)
    INTENSIFIERS = {
        'rất': 1.5, 'cực kỳ': 2.0, 'quá': 1.5, 'siêu': 1.8, 'vô cùng': 2.0,
        'extremely': 2.0, 'very': 1.5, 'really': 1.5, 'so': 1.3, 'too': 1.2
    }
    
    # Negators (flip sentiment)
    NEGATORS = ['không', 'chẳng', 'chả', 'đâu', 'no', 'not', "don't", "doesn't"]
    
    def __init__(self, mode: str = "simple"):
        """
        Initialize analyzer.
        
        Args:
            mode: "simple" for keyword-based, "advanced" for HuggingFace model
        """
        self.mode = mode
        self.model = None
        self.tokenizer = None
        
        if mode == "advanced" and HAS_TRANSFORMERS:
            self._load_advanced_model()
    
    def _load_advanced_model(self):
        """Load HuggingFace Vietnamese sentiment model"""
        try:
            # Use a Vietnamese-trained sentiment model
            model_name = "uitnlp/visobert"  # or "vinai/phobert-base" + fine-tuned
            
            # Try to load a pre-trained Vietnamese sentiment model
            # Alternative: "cardiffnlp/twitter-xlm-roberta-base-sentiment"
            try:
                self.model = pipeline(
                    "sentiment-analysis",
                    model="cardiffnlp/twitter-xlm-roberta-base-sentiment",
                    tokenizer="cardiffnlp/twitter-xlm-roberta-base-sentiment",
                    device=0 if torch.cuda.is_available() else -1
                )
                logger.info("Loaded multilingual sentiment model (XLM-RoBERTa)")
            except Exception as e:
                logger.warning(f"Failed to load XLM-RoBERTa, trying fallback: {e}")
                # Fallback to distilbert multilingual
                self.model = pipeline(
                    "sentiment-analysis",
                    model="nlptown/bert-base-multilingual-uncased-sentiment",
                    device=0 if torch.cuda.is_available() else -1
                )
                logger.info("Loaded multilingual sentiment model (mBERT)")
                
        except Exception as e:
            logger.error(f"Failed to load sentiment model: {e}")
            self.mode = "simple"
            logger.info("Falling back to simple keyword-based analysis")
    
    def analyze(self, text: str) -> SentimentResult:
        """
        Analyze sentiment of text.
        
        Returns:
            SentimentResult with score (-1 to 1), label, and confidence
        """
        if not text or not text.strip():
            return SentimentResult(score=0.0, label="neutral", confidence=0.0)
        
        text = text.strip().lower()
        
        if self.mode == "advanced" and self.model:
            return self._analyze_advanced(text)
        else:
            return self._analyze_simple(text)
    
    def _analyze_simple(self, text: str) -> SentimentResult:
        """Keyword-based sentiment analysis"""
        text_lower = text.lower()
        words = text_lower.split()
        
        positive_count = 0
        negative_count = 0
        intensity = 1.0
        is_negated = False
        
        for i, word in enumerate(words):
            # Check for negators
            if word in self.NEGATORS:
                is_negated = True
                continue
            
            # Check for intensifiers
            if word in self.INTENSIFIERS:
                intensity = self.INTENSIFIERS[word]
                continue
            
            # Check positive words
            for pos_word in self.POSITIVE_WORDS:
                if pos_word in text_lower:
                    if is_negated:
                        negative_count += intensity
                    else:
                        positive_count += intensity
                    break
            
            # Check negative words
            for neg_word in self.NEGATIVE_WORDS:
                if neg_word in text_lower:
                    if is_negated:
                        positive_count += intensity
                    else:
                        negative_count += intensity
                    break
            
            # Reset negation after processing
            is_negated = False
            intensity = 1.0
        
        # Calculate score
        total = positive_count + negative_count
        if total == 0:
            return SentimentResult(score=0.0, label="neutral", confidence=0.3)
        
        score = (positive_count - negative_count) / max(total, 1)
        score = max(-1.0, min(1.0, score))  # Clamp to [-1, 1]
        
        # Determine label
        if score > 0.1:
            label = "positive"
        elif score < -0.1:
            label = "negative"
        else:
            label = "neutral"
        
        # Confidence based on keyword counts
        confidence = min(1.0, total / 5)  # More keywords = higher confidence
        
        return SentimentResult(score=round(score, 3), label=label, confidence=round(confidence, 3))
    
    def _analyze_advanced(self, text: str) -> SentimentResult:
        """HuggingFace model-based sentiment analysis"""
        try:
            # Truncate long text
            text = text[:512]
            
            result = self.model(text)[0]
            
            label_map = {
                'POSITIVE': ('positive', 1),
                'NEGATIVE': ('negative', -1),
                'NEUTRAL': ('neutral', 0),
                # For nlptown model (1-5 stars)
                '1 star': ('negative', -0.8),
                '2 stars': ('negative', -0.4),
                '3 stars': ('neutral', 0.0),
                '4 stars': ('positive', 0.4),
                '5 stars': ('positive', 0.8),
            }
            
            raw_label = result['label'].upper()
            
            if raw_label in label_map:
                label, score_base = label_map[raw_label]
                score = score_base * result['score']
            else:
                # Check if it contains positive/negative keywords
                if 'POS' in raw_label:
                    label, score = 'positive', result['score']
                elif 'NEG' in raw_label:
                    label, score = 'negative', -result['score']
                else:
                    label, score = 'neutral', 0.0
            
            return SentimentResult(
                score=round(score, 3),
                label=label,
                confidence=round(result['score'], 3)
            )
            
        except Exception as e:
            logger.warning(f"Advanced analysis failed, falling back to simple: {e}")
            return self._analyze_simple(text)
    
    def analyze_batch(self, texts: List[str]) -> List[SentimentResult]:
        """Analyze multiple texts"""
        return [self.analyze(text) for text in texts]


# ==================== FACEBOOK DATA CLEANER ====================

class FacebookDataCleaner:
    """
    Clean and structure Facebook post data for data warehouse.
    """
    
    def __init__(self, sentiment_mode: str = "simple"):
        """
        Initialize cleaner.
        
        Args:
            sentiment_mode: "simple" for keyword-based, "advanced" for HuggingFace
        """
        self.sentiment_analyzer = VietnameseSentimentAnalyzer(mode=sentiment_mode)
    
    def clean_post_data(
        self,
        raw_data: Dict[str, Any],
        max_comments: int = 100,
        analyze_sentiment: bool = True
    ) -> CleanedPostData:
        """
        Clean and structure raw Facebook post data.
        
        Args:
            raw_data: Raw post data from crawler
            max_comments: Maximum comments to process (0 = no limit)
            analyze_sentiment: Whether to analyze sentiment for comments
            
        Returns:
            CleanedPostData object with structured data
        """
        logger.info("Cleaning Facebook post data...")
        
        # Initialize cleaned data
        cleaned = CleanedPostData()
        
        # Extract basic info
        cleaned.url = raw_data.get('url', '')
        cleaned.post_id = self._extract_post_id(cleaned.url)
        cleaned.author = self._clean_text(raw_data.get('author', ''))
        cleaned.timestamp = raw_data.get('timestamp', '')
        cleaned.crawled_at = raw_data.get('crawled_at', datetime.now().isoformat())
        cleaned.images = raw_data.get('images', [])
        
        # Clean content
        raw_content = raw_data.get('content', '')
        cleaned.content = self._clean_post_content(raw_content)
        
        # Extract reactions
        cleaned.reactions = self._extract_reactions(raw_data)
        
        # Extract share count
        cleaned.shares_count = self._extract_share_count(raw_data)
        
        # Process comments
        raw_comments = raw_data.get('comments', [])
        
        # Apply comment limit
        if max_comments > 0 and len(raw_comments) > max_comments:
            logger.info(f"Limiting comments from {len(raw_comments)} to {max_comments} most recent")
            raw_comments = raw_comments[-max_comments:]  # Get most recent
        
        cleaned.comments_count = len(raw_comments)
        
        if analyze_sentiment:
            cleaned.comments = self._process_comments_with_sentiment(raw_comments)
            cleaned.sentiment_analysis = self._calculate_overall_sentiment(cleaned.comments)
        else:
            cleaned.comments = self._process_comments_simple(raw_comments)
        
        logger.success(f"Cleaned post data: {cleaned.post_id}")
        
        return cleaned
    
    def _extract_post_id(self, url: str) -> str:
        """Extract post ID from Facebook URL"""
        if not url:
            return ""
        
        patterns = [
            r'fbid=(\d+)',  # Photo URLs
            r'/posts/(\d+)',  # Standard post URLs
            r'story_fbid=(\d+)',  # Story URLs
            r'/permalink/(\d+)',  # Permalink URLs
            r'pfbid(\w+)',  # New pfbid format
        ]
        
        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1)
        
        # Fallback: hash the URL
        import hashlib
        return hashlib.md5(url.encode()).hexdigest()[:12]
    
    def _clean_text(self, text: str) -> str:
        """Basic text cleaning"""
        if not text:
            return ""
        
        # Remove extra whitespace
        text = re.sub(r'\s+', ' ', text)
        
        # Strip
        text = text.strip()
        
        return text
    
    def _clean_post_content(self, content: str) -> str:
        """Clean post content, removing UI elements and noise"""
        if not content:
            return ""
        
        # Remove common Facebook UI text
        ui_patterns = [
            r'\d+d$',  # "3d" timestamp
            r'Like$',
            r'Reply$',
            r'See translation$',
            r'See Translation$',
            r'\d+ Replies?$',
            r'View \d+ more comments?',
            r'Xem thêm \d+ bình luận',
            r'All reactions:',
            r'^\d+$',  # Pure numbers (reaction counts)
            r'Most relevant',
            r'Newest',
            r'All comments',
        ]
        
        lines = content.split('\n')
        cleaned_lines = []
        
        for line in lines:
            line = line.strip()
            
            # Skip empty lines
            if not line:
                continue
            
            # Skip lines that match UI patterns
            skip = False
            for pattern in ui_patterns:
                if re.search(pattern, line, re.IGNORECASE):
                    skip = True
                    break
            
            if not skip and len(line) > 2:
                cleaned_lines.append(line)
        
        # Take first meaningful paragraph as content
        # (later lines are usually comments that got included)
        if cleaned_lines:
            # Find the main content - usually the first substantial text
            main_content = []
            for i, line in enumerate(cleaned_lines):
                # Stop if we hit what looks like a comment author name
                if i > 0 and len(line.split()) <= 3 and not any(c in line for c in '.!?,:'):
                    # Might be a commenter name
                    break
                main_content.append(line)
                if len(main_content) >= 3:  # Limit to first 3 paragraphs
                    break
            
            return '\n'.join(main_content)
        
        return ""
    
    def _extract_reactions(self, raw_data: Dict[str, Any]) -> ReactionDetails:
        """Extract reaction counts from raw data"""
        reactions = ReactionDetails()
        
        # Check for structured reactions data
        if 'reactions' in raw_data and isinstance(raw_data['reactions'], dict):
            r = raw_data['reactions']
            reactions.total = r.get('total', 0)
            reactions.like = r.get('like', 0)
            reactions.love = r.get('love', 0)
            reactions.haha = r.get('haha', 0)
            reactions.wow = r.get('wow', 0)
            reactions.sad = r.get('sad', 0)
            reactions.angry = r.get('angry', 0)
        
        # Try to parse from string
        elif 'reactions' in raw_data and isinstance(raw_data['reactions'], str):
            reactions = self._parse_reactions_string(raw_data['reactions'])
        
        # Try to extract from content
        elif 'content' in raw_data:
            content = raw_data['content']
            # Look for patterns like "1.2K" or "1,234" before reaction types
            match = re.search(r'([\d,.]+[KMk]?)\s*(?:reactions?|lượt|thả)', content)
            if match:
                reactions.total = self._parse_count(match.group(1))
        
        return reactions
    
    def _parse_reactions_string(self, reactions_str: str) -> ReactionDetails:
        """Parse reactions from string format"""
        reactions = ReactionDetails()
        
        # Try to parse various formats
        # Format 1: "1.2K" or "1,234"
        total_match = re.search(r'([\d,.]+[KMk]?)', reactions_str)
        if total_match:
            reactions.total = self._parse_count(total_match.group(1))
        
        # Format 2: "Like: 100, Love: 50, ..."
        type_patterns = {
            'like': r'like\D*(\d+)',
            'love': r'love\D*(\d+)',
            'haha': r'haha\D*(\d+)',
            'wow': r'wow\D*(\d+)',
            'sad': r'sad\D*(\d+)',
            'angry': r'angry\D*(\d+)',
        }
        
        for rtype, pattern in type_patterns.items():
            match = re.search(pattern, reactions_str, re.IGNORECASE)
            if match:
                setattr(reactions, rtype, int(match.group(1)))
        
        return reactions
    
    def _parse_count(self, count_str: str) -> int:
        """Parse count string like '1.2K' or '1,234' to integer"""
        if not count_str:
            return 0
        
        count_str = count_str.strip().upper()
        
        # Remove commas
        count_str = count_str.replace(',', '')
        
        # Handle K/M suffixes
        multiplier = 1
        if count_str.endswith('K'):
            multiplier = 1000
            count_str = count_str[:-1]
        elif count_str.endswith('M'):
            multiplier = 1000000
            count_str = count_str[:-1]
        
        try:
            return int(float(count_str) * multiplier)
        except ValueError:
            return 0
    
    def _extract_share_count(self, raw_data: Dict[str, Any]) -> int:
        """Extract share count from raw data"""
        # Check for direct share count
        if 'shares_count' in raw_data:
            return raw_data['shares_count']
        
        # Try to extract from content
        content = raw_data.get('content', '')
        match = re.search(r'([\d,.]+[KMk]?)\s*(?:shares?|lượt chia sẻ|chia sẻ)', content, re.IGNORECASE)
        if match:
            return self._parse_count(match.group(1))
        
        return 0
    
    def _process_comments_simple(self, raw_comments: List[Dict]) -> List[CommentData]:
        """Process comments without sentiment analysis"""
        comments = []
        
        for i, raw in enumerate(raw_comments):
            comment = CommentData(
                id=str(i),
                author=self._clean_text(raw.get('author', '')),
                content=self._clean_comment_content(raw.get('content', '')),
                timestamp=raw.get('timestamp', ''),
                reactions_count=raw.get('reactions_count', 0)
            )
            
            if comment.content:  # Only add if has content
                comments.append(comment)
        
        return comments
    
    def _process_comments_with_sentiment(self, raw_comments: List[Dict]) -> List[CommentData]:
        """Process comments with sentiment analysis"""
        comments = []
        
        for i, raw in enumerate(raw_comments):
            content = self._clean_comment_content(raw.get('content', ''))
            
            if not content:
                continue
            
            # Analyze sentiment
            sentiment = self.sentiment_analyzer.analyze(content)
            
            comment = CommentData(
                id=str(i),
                author=self._clean_text(raw.get('author', '')),
                content=content,
                timestamp=raw.get('timestamp', ''),
                sentiment=sentiment,
                reactions_count=raw.get('reactions_count', 0)
            )
            
            comments.append(comment)
        
        return comments
    
    def _clean_comment_content(self, content: str) -> str:
        """Clean comment content"""
        if not content:
            return ""
        
        # Remove common suffixes
        patterns_to_remove = [
            r'\d+[hdwmy]$',  # Timestamp like "3d", "1w"
            r'\s*Like$',
            r'\s*Reply$',
            r'\s*See translation$',
            r'\s*Xem bản dịch$',
        ]
        
        for pattern in patterns_to_remove:
            content = re.sub(pattern, '', content, flags=re.IGNORECASE)
        
        # Remove author name if it appears at the start (duplicate)
        lines = content.split('\n')
        if len(lines) > 1 and len(lines[0].split()) <= 3:
            # First line might be author name, remove if very short
            content = '\n'.join(lines[1:])
        
        return self._clean_text(content)
    
    def _calculate_overall_sentiment(self, comments: List[CommentData]) -> Dict[str, Any]:
        """Calculate overall post sentiment based on comments"""
        if not comments:
            return {
                'overall_score': 0.0,
                'overall_label': 'neutral',
                'positive_comments_count': 0,
                'neutral_comments_count': 0,
                'negative_comments_count': 0,
                'positive_percentage': 0.0,
                'negative_percentage': 0.0,
                'analyzed_count': 0
            }
        
        positive_count = 0
        neutral_count = 0
        negative_count = 0
        total_score = 0.0
        
        for comment in comments:
            if comment.sentiment:
                total_score += comment.sentiment.score
                
                if comment.sentiment.label == 'positive':
                    positive_count += 1
                elif comment.sentiment.label == 'negative':
                    negative_count += 1
                else:
                    neutral_count += 1
        
        total = len(comments)
        avg_score = total_score / total if total > 0 else 0.0
        
        # Determine overall label
        if avg_score > 0.1:
            overall_label = 'positive'
        elif avg_score < -0.1:
            overall_label = 'negative'
        else:
            overall_label = 'neutral'
        
        return {
            'overall_score': round(avg_score, 3),
            'overall_label': overall_label,
            'positive_comments_count': positive_count,
            'neutral_comments_count': neutral_count,
            'negative_comments_count': negative_count,
            'positive_percentage': round(positive_count / total * 100, 1) if total > 0 else 0.0,
            'negative_percentage': round(negative_count / total * 100, 1) if total > 0 else 0.0,
            'analyzed_count': total
        }
    
    def to_dict(self, cleaned_data: CleanedPostData) -> Dict[str, Any]:
        """Convert CleanedPostData to dictionary for JSON serialization"""
        result = {
            'post_id': cleaned_data.post_id,
            'url': cleaned_data.url,
            'author': cleaned_data.author,
            'content': cleaned_data.content,
            'timestamp': cleaned_data.timestamp,
            'crawled_at': cleaned_data.crawled_at,
            'reactions': asdict(cleaned_data.reactions),
            'shares_count': cleaned_data.shares_count,
            'comments_count': cleaned_data.comments_count,
            'comments': [],
            'sentiment_analysis': cleaned_data.sentiment_analysis,
            'images': cleaned_data.images
        }
        
        for comment in cleaned_data.comments:
            comment_dict = {
                'id': comment.id,
                'author': comment.author,
                'content': comment.content,
                'timestamp': comment.timestamp,
                'reactions_count': comment.reactions_count,
                'sentiment': asdict(comment.sentiment) if comment.sentiment else None,
                'replies': []
            }
            result['comments'].append(comment_dict)
        
        return result
    
    def clean_from_file(
        self,
        json_path: str,
        output_path: Optional[str] = None,
        max_comments: int = 100
    ) -> Dict[str, Any]:
        """
        Clean post data from JSON file and optionally save to new file.
        
        Args:
            json_path: Path to raw post JSON file
            output_path: Optional path to save cleaned data
            max_comments: Maximum comments to process
            
        Returns:
            Cleaned data as dictionary
        """
        with open(json_path, 'r', encoding='utf-8') as f:
            raw_data = json.load(f)
        
        cleaned = self.clean_post_data(raw_data, max_comments=max_comments)
        result = self.to_dict(cleaned)
        
        if output_path:
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
            logger.info(f"Saved cleaned data to: {output_path}")
        
        return result


# ==================== CONVENIENCE FUNCTIONS ====================

def clean_facebook_post(raw_data: Dict[str, Any], sentiment_mode: str = "simple", max_comments: int = 100) -> Dict[str, Any]:
    """
    Convenience function to clean Facebook post data.
    
    Args:
        raw_data: Raw post data from crawler
        sentiment_mode: "simple" or "advanced"
        max_comments: Maximum comments to process (0 = no limit)
        
    Returns:
        Cleaned and structured data dictionary
    """
    cleaner = FacebookDataCleaner(sentiment_mode=sentiment_mode)
    cleaned = cleaner.clean_post_data(raw_data, max_comments=max_comments)
    return cleaner.to_dict(cleaned)


# ==================== MAIN ====================

if __name__ == "__main__":
    import sys
    
    print("=" * 60)
    print("FACEBOOK DATA CLEANER")
    print("=" * 60)
    
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python facebook_data_cleaner.py <input_json> [output_json] [mode]")
        print("")
        print("Arguments:")
        print("  input_json   - Path to raw post data JSON file")
        print("  output_json  - Optional: Path for cleaned output (default: adds '_cleaned' suffix)")
        print("  mode         - Optional: 'simple' or 'advanced' sentiment analysis")
        print("")
        print("Example:")
        print("  python facebook_data_cleaner.py post_data.json")
        print("  python facebook_data_cleaner.py post_data.json cleaned_post.json advanced")
        sys.exit(0)
    
    input_path = sys.argv[1]
    output_path = sys.argv[2] if len(sys.argv) > 2 else input_path.replace('.json', '_cleaned.json')
    mode = sys.argv[3] if len(sys.argv) > 3 else 'simple'
    
    cleaner = FacebookDataCleaner(sentiment_mode=mode)
    result = cleaner.clean_from_file(input_path, output_path)
    
    print(f"\n✅ Cleaned data saved to: {output_path}")
    print(f"   - Post ID: {result['post_id']}")
    print(f"   - Comments: {result['comments_count']}")
    print(f"   - Sentiment: {result['sentiment_analysis'].get('overall_label', 'N/A')}")
