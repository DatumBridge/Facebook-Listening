from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger
import sys

# Import routers
from api.routers.crawler import router as crawler_router
from api.routers.facebook_apify import router as facebook_apify_router
from api.routers.facebook_selenium import router as facebook_selenium_router
from api.routers.social import router as social_router
from api.routers.crisis import router as crisis_router
from api.routers.mcp import router as mcp_router

# Configure loguru
logger.remove()
logger.add(
    sys.stderr,
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
    level="INFO"
)
logger.add(
    "logs/api_{time:YYYY-MM-DD}.log",
    rotation="500 MB",
    retention="10 days",
    level="DEBUG"
)

def create_app() -> FastAPI:
    app = FastAPI(
        title="Social Listening Platform API",
        description="Refactored with Clean Architecture",
        version="3.1.0"
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Include Routers
    app.include_router(crawler_router, prefix="/api")
    app.include_router(facebook_apify_router, prefix="/api")
    app.include_router(facebook_selenium_router, prefix="/api")
    app.include_router(social_router, prefix="/api")
    app.include_router(crisis_router, prefix="/api")
    app.include_router(mcp_router, prefix="/api")

    @app.get("/")
    async def root():
        return {"status": "running", "service": "Social Listening API", "version": "3.1.0"}

    @app.get("/health")
    async def health_check():
        from datetime import datetime
        return {"status": "healthy", "timestamp": datetime.now().isoformat()}

    return app

app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
