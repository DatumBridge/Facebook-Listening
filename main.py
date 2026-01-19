from app.main import app
import uvicorn
import argparse
from loguru import logger

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Social Listening Platform")
    parser.add_argument(
        "--mode",
        choices=["api", "mcp-crawler", "mcp-social", "all"],
        default="api",
        help="Run mode: 'api' for FastAPI, 'mcp-crawler' for Crawler MCP, 'mcp-social' for Social Listening MCP"
    )
    parser.add_argument("--host", default="0.0.0.0", help="API host")
    parser.add_argument("--port", type=int, default=8000, help="API port")
    
    args = parser.parse_args()
    
    if args.mode == "api":
        logger.info("Starting FastAPI server...")
        uvicorn.run(app, host=args.host, port=args.port)
    
    elif args.mode == "mcp-crawler":
        from mcp_servers.crawler_mcp import mcp as crawler_mcp
        logger.info("Starting Crawler MCP Server...")
        crawler_mcp.run()
    
    elif args.mode == "mcp-social":
        from mcp_servers.social_listening_mcp import mcp as social_listening_mcp
        logger.info("Starting Social Listening MCP Server...")
        social_listening_mcp.run()
    
    elif args.mode == "all":
        logger.info("Starting all services...")
        uvicorn.run(app, host=args.host, port=args.port)
