import os
import time
import threading
import httpx
from typing import Optional
from langchain_openai import ChatOpenAI
from openai import OpenAI
from loguru import logger
from dotenv import load_dotenv

load_dotenv()


class TokenExpiredError(Exception):
    """Custom exception for token expiration (401 errors)"""
    pass


class AIHubTokenManager:
    """
    Token Manager for AIHub - handles token retrieval, caching and refresh
    Singleton pattern ensures only one instance exists
    """
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
            
        self.auth_url = os.getenv("AIHUB_AUTH_URL", "https://identity.aws.caip.vpbank.dev/api/v1/api-key/verify")
        self.client_id = os.getenv("AIHUB_CLIENT_ID")
        self.client_secret = os.getenv("AIHUB_CLIENT_SECRET")
        self.token_ttl = int(os.getenv("AIHUB_TOKEN_TTL", "3600")) 
        
        self._token: Optional[str] = None
        self._token_expiry: float = 0
        self._token_lock = threading.Lock()
        
        # Optional Redis client for distributed caching
        self.redis_client = self._init_redis()
        self.token_key = "aihub::token"
        
        self._initialized = True
        logger.info("AIHubTokenManager initialized")
    
    def _init_redis(self):
        """Initialize Redis client if available"""
        try:
            redis_url = os.getenv("REDIS_URL")
            if redis_url:
                import redis
                client = redis.from_url(redis_url)
                client.ping()
                logger.info("Redis client connected for token caching")
                return client
        except Exception as e:
            logger.warning(f"Redis not available, using in-memory cache: {e}")
        return None
    
    def _is_token_valid(self) -> bool:
        """Check if current token is still valid"""
        if not self._token:
            return False
        # Add 30s buffer before actual expiry
        return time.time() < (self._token_expiry - 30)
    
    def _fetch_token_from_auth_service(self) -> str:
        """Fetch new token from AIHub identity service"""
        if not self.client_id or not self.client_secret:
            raise ValueError("AIHUB_CLIENT_ID and AIHUB_CLIENT_SECRET must be set")
        
        with httpx.Client() as client:
            response = client.post(
                self.auth_url,
                headers={"Content-Type": "application/json"},
                json={
                    "Name": self.client_id,
                    "Secret": self.client_secret
                },
                timeout=30.0
            )
            response.raise_for_status()
            data = response.json()
            
            api_key = data.get('accessToken')
            if not api_key:
                raise ValueError("accessToken not found in response")
            
            return api_key
    
    def get_valid_token(self, force_refresh: bool = False) -> str:
        """
        Get a valid token, refreshing if necessary
        
        Args:
            force_refresh: Force token refresh even if current token is valid
        """
        with self._token_lock:
            # Check in-memory cache first
            if not force_refresh and self._is_token_valid():
                logger.debug("Using cached in-memory token")
                return self._token
            
            # Check Redis cache
            if not force_refresh and self.redis_client:
                try:
                    cached_token = self.redis_client.get(self.token_key)
                    if cached_token:
                        self._token = cached_token.decode() if isinstance(cached_token, bytes) else cached_token
                        self._token_expiry = time.time() + self.token_ttl
                        logger.info("Retrieved AIHub token from Redis cache")
                        return self._token
                except Exception as e:
                    logger.warning(f"Failed to get token from Redis: {e}")
            
            # Fetch new token from auth service
            logger.info("Fetching new token from AIHub identity service...")
            try:
                self._token = self._fetch_token_from_auth_service()
                self._token_expiry = time.time() + self.token_ttl
                
                # Cache in Redis if available
                if self.redis_client:
                    try:
                        self.redis_client.set(self.token_key, self._token, ex=self.token_ttl)
                        logger.info(f"Saved AIHub token to Redis cache with TTL {self.token_ttl}s")
                    except Exception as e:
                        logger.warning(f"Failed to cache token in Redis: {e}")
                
                logger.success("Successfully retrieved new AIHub token")
                return self._token
                
            except Exception as e:
                logger.error(f"Failed to get AIHub token: {e}")
                raise
    
    def invalidate_token(self):
        """Invalidate current token (call this on 401 errors)"""
        with self._token_lock:
            self._token = None
            self._token_expiry = 0
            if self.redis_client:
                try:
                    self.redis_client.delete(self.token_key)
                except Exception as e:
                    logger.warning(f"Failed to delete token from Redis: {e}")
            logger.info("Token invalidated")


# Global token manager instance
token_manager = AIHubTokenManager()


class AIHubLLMFactory:
    """
    Factory class for creating AIHub LLM clients
    Supports both LangChain ChatOpenAI and native OpenAI client
    """
    
    def __init__(self):
        self.base_url = os.getenv(
            "AIHUB_BASE_URL", 
            "https://aihub-python.aws.caip.vpbank.dev/api/v2/external/llm"
        )
        self.model_id = os.getenv(
            "AIHUB_MODEL_ID", 
            "445de189-9931-49c3-99aa-24c4f353e523"
        )
        self.temperature = float(os.getenv("AIHUB_TEMPERATURE", "0"))
        self.max_retries = int(os.getenv("AIHUB_MAX_RETRIES", "0"))
        self.token_manager = token_manager
    
    def create_langchain_llm(
        self, 
        model_id: Optional[str] = None,
        temperature: Optional[float] = None,
        **kwargs
    ) -> ChatOpenAI:
        """
        Create a LangChain ChatOpenAI instance configured for AIHub
        
        Args:
            temperature: Override default temperature
            model_id: Override default model ID
            **kwargs: Additional arguments to pass to ChatOpenAI
        
        Returns:
            ChatOpenAI instance
        """
        api_key = self.token_manager.get_valid_token()
        
        return ChatOpenAI(
            base_url=self.base_url,
            api_key=api_key,
            model=model_id or self.model_id,
            max_retries=self.max_retries,
            temperature=temperature if temperature is not None else self.temperature,
            **kwargs
        )
    
    def create_openai_client(self) -> OpenAI:
        """
        Create a native OpenAI client configured for AIHub
        Useful for instructor or other libraries that need OpenAI client
        
        Returns:
            OpenAI client instance
        """
        api_key = self.token_manager.get_valid_token()
        
        return OpenAI(
            base_url=self.base_url,
            api_key=api_key,
            max_retries=self.max_retries
        )
    
    def create_langchain_llm_with_tools(self, tools: list, **kwargs) -> ChatOpenAI:
        """
        Create a LangChain ChatOpenAI instance with tools bound
        
        Args:
            tools: List of tools to bind
            **kwargs: Additional arguments to pass to create_langchain_llm
        
        Returns:
            ChatOpenAI instance with tools bound
        """
        llm = self.create_langchain_llm(**kwargs)
        return llm.bind_tools(tools)


# Global factory instance
aihub_llm_factory = AIHubLLMFactory()
