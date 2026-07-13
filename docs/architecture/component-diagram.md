# Component Diagram — Social Listening

```text
Studio / LangGraph
        │  MCP tools/call
        ▼
┌───────────────────────┐
│  mcp_server (FastMCP) │
│  check_apify_status   │
│  search_facebook      │
│  crawl_facebook_*     │
└───────────┬───────────┘
            │
            ▼
┌───────────────────────┐     APIFY_API_TOKEN
│ FacebookApifyCrawler  │──────────────────────► Apify Cloud
│  verify_connection    │                         (Actors + Datasets)
│  search / crawl_*     │
└───────────────────────┘
```

Config/auth failures raise before empty datasets are returned.
