from fastapi import APIRouter
from services.web_crawler_service import web_crawler_service
from services.facebook_crawler_service import facebook_crawler_service
from services.search_service import search_service

router = APIRouter(prefix="/mcp", tags=["MCP Servers"])

@router.get("/info")
async def mcp_server_info():
    """
    Get information about available MCP servers and their tools.
    """
    return {
        "mcp_servers": [
            {
                "name": "Crawler MCP Server",
                "module": "mcp_servers.crawler_mcp",
                "run_command": "python -m mcp_servers.crawler_mcp",
                "tools": [
                    {
                        "name": "crawl_url",
                        "description": "Crawl a web or Facebook URL",
                        "parameters": ["url", "source_type", "crawl_type", "max_depth", "scroll_count"]
                    },
                    {
                        "name": "check_crawl_status",
                        "description": "Check status of a crawl job",
                        "parameters": ["job_id", "source_type"]
                    },
                    {
                        "name": "list_crawl_jobs",
                        "description": "List all crawl jobs",
                        "parameters": ["source_type", "status", "limit"]
                    }
                ]
            },
            {
                "name": "Social Listening MCP Server",
                "module": "mcp_servers.social_listening_mcp",
                "run_command": "python -m mcp_servers.social_listening_mcp",
                "tools": [
                    {
                        "name": "search_keyword",
                        "description": "Search keywords across web and Facebook",
                        "parameters": ["keyword", "sources", "limit"]
                    },
                    {
                        "name": "analyze_sentiment",
                        "description": "Analyze sentiment of text",
                        "parameters": ["text"]
                    },
                    {
                        "name": "generate_report",
                        "description": "Generate social listening report",
                        "parameters": ["keyword", "sources", "limit"]
                    }
                ]
            }
        ]
    }
