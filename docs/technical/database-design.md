# Database Design

MongoDB collection `posts` stores analyzed Facebook posts for `get_posts` / save tools.

Apify crawl results are not persisted unless a workflow explicitly calls save tools.

No schema change in this Apify fail-fast update.
