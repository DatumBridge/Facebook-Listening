# Social Listening Platform

A comprehensive AI-powered platform for Facebook content extraction, social listening analytics, and automated analysis using LangGraph agents.

## ✨ Features

- **AI Agent with LangGraph**: Autonomous agent that can crawl, analyze, and store Facebook posts
- **AIHub LLM Integration**: Enterprise-grade LLM with automatic token management and refresh
- **Facebook Crawling via Apify**:
    - Profiles, Pages, and Posts
    - Extract reactions, comments, and metadata
    - 2-day historical data support
- **Intelligent Analysis**:
    - Sentiment analysis (Positive/Negative/Neutral)
    - Topic extraction
    - Intent classification (complaint/inquiry/praise/news/spam)
    - Automated summarization
- **Data Persistence**: MongoDB integration with automatic deduplication
- **MCP Servers**: Built-in [Model Context Protocol](https://modelcontextprotocol.io/) servers for AI integration
- **Interactive CLI**: Chat-based interface for natural language queries

## 🚀 Quick Start - MCP Server

**Model Context Protocol (MCP) Server** cho phép tích hợp trực tiếp với Claude Desktop và các AI clients khác.

### Cài đặt và Chạy MCP Server

```bash
# 1. Cài đặt dependencies
pip install -r requirements_mcp.txt

# 2. Cấu hình environment variables (tạo file .env)
APIFY_API_TOKEN=your_apify_token
MONGODB_URI=mongodb://localhost:27017/social_listening

# Validate token after start (MCP tool):
#   check_apify_status  → expect status "ok"
# If crawl/search return a tool error mentioning APIFY_API_TOKEN, fix the secret and restart.
# See docs/technical/configuration.md

# 3. Chạy MCP Server 
# HTTP/SSE Server
bash mcp_server_entrypoint.sh 
# Stdio Server
cd app
python mcp_server.py
```

### Tích hợp với Claude Desktop

Thêm vào file `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "social-listening": {
      "command": "python",
      "args": ["D:/Python/social_listening/main.py", "--mode", "mcp-social"],
      "env": {
        "PYTHONPATH": "D:/Python/social_listening"
      }
    }
  }
}
```

**Vị trí file config:**
- Windows: `%APPDATA%\Claude\claude_desktop_config.json`
- macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`

Sau khi cấu hình, restart Claude Desktop để sử dụng các tools: `crawl_facebook_profile`, `crawl_facebook_group`, `crawl_facebook_comments`, `search_facebook_posts`, `save_processed_posts`, `get_recent_posts`.

## 🏗️ Project Structure

```
social_listening/
├── app/
│   ├── agents/                    # LangGraph AI Agents
│   │   └── social_listening_agent.py  # Main orchestration agent
│   ├── core/                      # Core Infrastructure
│   │   ├── llm.py                 # AIHub LLM Factory & Token Manager
│   │   ├── database.py            # MongoDB connection
│   │   └── exceptions.py          # Custom exceptions
│   ├── domain/                    # Business Logic Layer
│   │   ├── crawler/               # Crawler implementations
│   │   │   ├── apify_crawler/     # Apify-based crawlers
│   │   │   │   └── facebook.py    # Facebook Apify crawler
│   │   │   └── selenium_crawler/  # Selenium-based crawlers (legacy)
│   │   └── processor/             # Data processing
│   │       └── llm_processor.py   # LLM-based content analysis
│   ├── schemas/                   # Pydantic Models
│   │   ├── analysis.py            # Analysis schemas
│   │   ├── facebook.py            # Facebook schemas
│   │   └── crawler.py             # Crawler schemas
│   ├── services/                  # Service Layer
│   │   ├── facebook_apify_service.py
│   │   └── facebook_crawler_service.py
│   ├── tools/                     # LangChain Tools for Agent
│   │   ├── crawler_tool.py        # Crawling tools
│   │   ├── storage_tool.py        # Database tools
│   │   └── analysis_tool.py       # Analysis tools
│   ├── api/routers/               # FastAPI Endpoints
│   ├── main.py                    # FastAPI app factory
│   └── agent_cli.py               # Interactive CLI
├── dashboard/                     # Streamlit Dashboard
│   └── app.py
├── main.py                        # Entry point
├── requirements.txt
└── .env.example
```

## 🚀 Getting Started

### Prerequisites

- Python 3.10+
- MongoDB (for data storage)
- Redis (optional, for distributed token caching)
- Apify API Token (for Facebook crawling)
- AIHub credentials (for LLM access)

### Installation

```bash
# Clone the repository
git clone <repository-url>
cd social_listening

# Create virtual environment
python -m venv .venv
.venv\Scripts\activate  # Windows
# or
source .venv/bin/activate  # Linux/Mac

# Install dependencies
pip install -r requirements.txt
```

### Configuration

Create a `.env` file based on `.env.example`:

```bash
# Required - Apify Token
APIFY_API_TOKEN=your_apify_token_here

# Required - Database
MONGODB_URI=mongodb://localhost:27017/social_listening

# Required - AIHub Configuration
AIHUB_BASE_URL=https://aihub-python.aws.caip.vpbank.dev/api/v2/external/llm
AIHUB_MODEL_ID=default-model-id
AIHUB_TEMPERATURE=0
AIHUB_MAX_RETRIES=0

# Required - AIHub Authentication
AIHUB_AUTH_URL=https://identity.aws.caip.vpbank.dev/client/connect
AIHUB_CLIENT_ID=your_client_id
AIHUB_CLIENT_SECRET=your_client_secret
AIHUB_TOKEN_TTL=3600

# Optional - Redis for distributed caching
REDIS_URL=redis://localhost:6379
```

### Running the Application

**1. Interactive CLI (Recommended for testing)**
```bash
cd app
python agent_cli.py
```

Example queries:
```
> crawl dữ liệu 2 ngày gần đây của page Techcombank: https://facebook.com/Techcombank và phân tích
> Lấy 10 bài post gần nhất từ database
> Phân tích sentiment của các bài post về Techcombank
```

**2. FastAPI Server**
```bash
python main.py --mode api
```
- Access Swagger UI: http://localhost:8000/docs
- Access ReDoc: http://localhost:8000/redoc

**3. Streamlit Dashboard**
```bash
streamlit run dashboard/app.py
```

**4. MCP Server (for Claude Desktop integration)**
```bash
python main.py --mode mcp-social
```

## 🤖 AI Agent Architecture

### LangGraph Agent Flow

The social listening agent uses a graph-based workflow:

```
User Query → Agent (LLM) → Tool Selection → Tool Execution → Agent → Response
                   ↑                                            ↓
                   └────────────── Loop if needed ──────────────┘
```

### Available Tools

1. **crawl_facebook_profile**: Crawl posts from a Facebook page/profile
   - Extracts content, author, reactions, comments
   - Supports date filtering (e.g., last 2 days)

2. **search_facebook_posts**: Search for posts by keyword
   - Full-text search across Facebook
   - Returns relevant posts with metadata

3. **analyze_posts_batch**: Analyze posts using LLM
   - Sentiment analysis (positive/negative/neutral)
   - Topic extraction (3-8 key topics)
   - Intent classification
   - One-sentence summary
   - **Rate-limited**: Processes 5 posts at a time with 2s delay

4. **save_processed_posts**: Save analyzed posts to MongoDB
   - Automatic deduplication by post ID
   - Stores analysis results with raw data

5. **get_recent_posts**: Retrieve posts from database
   - Optional sentiment filtering
   - Sorted by crawl date

### Token Management

The platform uses a sophisticated token management system:

- **Singleton Pattern**: One token manager instance across all services
- **Multi-tier Caching**: In-memory → Redis → Auth service
- **Auto-refresh**: Tokens refresh automatically 30s before expiry
- **Retry Logic**: Automatic retry on 401 errors with `tenacity`
- **Thread-safe**: Handles concurrent requests safely

## 🔧 Key Components

### 1. AIHub LLM Factory (`core/llm.py`)
- Creates LangChain `ChatOpenAI` instances
- Creates native `OpenAI` clients for instructor
- Manages AIHub authentication tokens
- Provides unified interface for all LLM operations

### 2. LLM Processor (`domain/processor/llm_processor.py`)
- Structured output extraction using `instructor`
- Converts unstructured text → structured `ContentAnalysis`
- Handles rate limiting and retries

### 3. Facebook Apify Crawler (`domain/crawler/apify_crawler/facebook.py`)
- Interfaces with Apify's Facebook crawler
- Handles pagination and result limits
- Extracts posts, comments, reactions

### 4. Social Listening Agent (`agents/social_listening_agent.py`)
- Orchestrates multi-step workflows
- Decides which tools to use based on user intent
- Maintains conversation context

## 🤖 MCP Integration

This platform exposes tools for AI Agents (like Claude) via Model Context Protocol.

**Available MCP Tools:**
- `crawl_facebook_profile`: Crawl Facebook content
- `search_facebook_posts`: Search by keyword
- `analyze_posts_batch`: AI-powered sentiment analysis
- `save_processed_posts`: Store to database
- `get_recent_posts`: Retrieve historical data

### Claude Desktop Integration

Configure `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "social-listening": {
      "command": "python",
      "args": ["D:/Python/social_listening/main.py", "--mode", "mcp-social"],
      "env": {
        "PYTHONPATH": "D:/Python/social_listening"
      }
    }
  }
}
```

After configuration, restart Claude Desktop and the tools will be available in the chat interface.

## 📊 Usage Examples

### Example 1: Analyze a Facebook Page

```python
# Via CLI
> crawl dữ liệu 2 ngày gần đây của page Techcombank: https://facebook.com/Techcombank và tóm tắt, đưa ra phân tích của từng post và xu hướng.

# Agent will:
# 1. Crawl ~20 posts from Techcombank page
# 2. Analyze each post for sentiment, topics, intent
# 3. Save to database
# 4. Provide summary with trends
```

### Example 2: Search and Analyze

```python
> Tìm các bài post về "chuyển khoản" và phân tích sentiment

# Agent will:
# 1. Search Facebook for posts containing "chuyển khoản"
# 2. Analyze sentiment of results
# 3. Provide summary
```

### Example 3: Retrieve Historical Data

```python
> Lấy 10 bài post gần nhất có sentiment negative

# Agent will:
# 1. Query database with sentiment filter
# 2. Return 10 most recent negative posts
```

## ⚠️ Important Notes

### Rate Limiting

**LLM Analysis (analyze_posts_batch)**
- Processes 5 posts at a time
- 2-second delay between batches
- Content truncated to 4000 chars (~1000 tokens)
- AIHub limit: 100,000 tokens/minute

**Facebook Crawling**
- Apify rate limits apply based on your plan
- Recommend limit=10-20 posts per request

### Token Optimization

✅ **Good Practice:**
```python
# Only send text content to LLM
analysis = await llm_processor.analyze_text(post["content"])
```

❌ **Bad Practice (causes 429 errors):**
```python
# Don't send entire raw post with HTML/images
analysis = await llm_processor.analyze_text(json.dumps(post))  # Can be 50k+ tokens!
```

### Error Handling

The agent automatically handles:
- **401 (Unauthorized)**: Auto-refresh token and retry
- **429 (Rate Limit)**: Logged with retry recommendation
- **Network errors**: Logged and gracefully failed

## 🛠️ Development

### Adding New Tools

1. Create tool function in `app/tools/`:
```python
from langchain_core.tools import tool

@tool("my_new_tool")
async def my_new_tool(param: str) -> str:
    """Tool description for the LLM."""
    # Implementation
    return result
```

2. Add to tools list:
```python
from tools.my_tool import my_new_tool
ALL_TOOLS = [..., my_new_tool]
```

The agent will automatically discover and use the new tool.

### Customizing LLM Behavior

Edit `app/core/llm.py` to change:
- Model ID (different AIHub models)
- Temperature (creativity vs. consistency)
- Token limits
- Retry strategies

## Troubleshooting (MCBP / LangGraph)

### `get_posts` fails with `limit` / `int_parsing` / `input_value='limit'`

This is usually **not** a bug in this MCP server's `get_posts` schema. The
workflow executor sent the string `"limit"` (the parameter name) instead of an
integer. Fix is in LangGraph tool-parameter binding and design conversion
(identity `parameterMapping`); see DatumBridge ADR-0003.

Correct call shape:

```json
{"limit": 10, "sentiment": "negative"}
```

Incorrect (causes the error):

```json
{"limit": "limit"}
```

In Studio: set a static integer for `limit`, bind it to an upstream number
field, or leave it unbound to use the default (`10`).

### `search_facebook` fails with `query` / `string_type` / `input_value=None`

`query` is **required**. The workflow sent `null` (unbound or unresolved
upstream). Bind `query` to a static search phrase or an upstream string output
in Studio; do not leave it empty/null.

### Crawl/search always returns zero results (or now a clear Apify error)

**Most common cause:** missing or invalid `APIFY_API_TOKEN` on the
`social-listening` deployment.

1. Confirm the secret is set in the running container/process (not only in
   `.env.example`). Locally: copy `.env.example` → `.env` and fill the token.
2. Restart the MCP server after changing env.
3. Call MCP tool `check_apify_status`. Expect `status: "ok"`.
4. If the tool errors with `APIFY_API_TOKEN is not set` or `rejected the API
   token`, fix the secret at
   [Apify Integrations](https://console.apify.com/account/integrations).
5. If status is ok but results are still empty, the Apify actor run succeeded
   with no rows (query/page genuinely empty or actor limits) — check Apify
   console run history for the actor.
6. If **Apify Console shows dataset rows** but MCP still returns
   `results_count: 0`, redeploy the field-mapping fix and compare pod logs for
   `raw_items=` vs `mapped=`. Also remember `get_posts` only reads MongoDB after
   `save_posts` — it will stay empty if the workflow never saved.

Docs: `docs/technical/configuration.md`, `docs/adr/ADR-0001.md`.
