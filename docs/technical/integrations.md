# Integrations

## Apify

- Client: `apify-client` (`ApifyClientAsync`)
- Auth: Bearer token via `APIFY_API_TOKEN`
- Verification: `client.user().get()` in `verify_connection()`

## DatumBridge platform

- Registered as MCP server (HTTP) consumed by Studio / LangGraph tool nodes
- Related platform docs: `dtb-agent-kit/docs/technical/integrations.md`

## MongoDB

- Used by storage tools (`save_*`, `get_posts`)
- Independent of Apify; empty DB ≠ Apify failure
