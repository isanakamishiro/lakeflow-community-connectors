# Qiita API Documentation

## Authorization

**Preferred Method: Personal Access Token (Bearer Token)**

Qiita supports two ways to obtain an access token:
1. **Personal Access Token** — generated via Qiita account settings at https://qiita.com/settings/tokens/new. Choose the `read_qiita` scope for read-only connector access.
2. **OAuth 2.0** — three-legged flow for user-delegated access. The connector stores `client_id`, `client_secret`, and `refresh_token`, then exchanges them for a short-lived access token at runtime. Not recommended for server-side connectors; use a Personal Access Token instead.

**Token format**: 40-character hexadecimal string.

**Header format**:
```
Authorization: Bearer {access_token}
```

**Scopes**:
| Scope | Description |
|-------|-------------|
| `read_qiita` | Read public and private Qiita data for the authenticated user |
| `write_qiita` | Write Qiita data (not needed for connector) |
| `read_qiita_team` | Read Qiita Team data (separate from qiita.com) |
| `write_qiita_team` | Write Qiita Team data (not needed for connector) |

**Example request**:
```bash
curl -H "Authorization: Bearer <your_token>" \
  "https://qiita.com/api/v2/authenticated_user"
```

**Note**: Requests without a token are allowed but limited to 60 requests/hour per IP. Authenticated requests allow 1,000 requests/hour per token. Use authentication for all connector calls.

**Alternative**: OAuth 2.0 token exchange — documented as a known alternative in case personal tokens are not permitted; see Known Quirks section below.


## Object List

The following objects are available via the Qiita API v2. The object list is static (not dynamically enumerable via an API call).

**In-scope objects (this document):**

| Object | Description | Listing Endpoint |
|--------|-------------|-----------------|
| `items` | Technical articles/posts published on Qiita | `GET /api/v2/items` |
| `users` | User profiles and account metadata | `GET /api/v2/users` |
| `tags` | Technology tags that categorize articles | `GET /api/v2/tags` |
| `comments` | Comments on articles (per-item child) | `GET /api/v2/items/:item_id/comments` |
| `item_stocks` | Articles stocked (bookmarked) by a user | `GET /api/v2/users/:user_id/stocks` |

**Deferred objects (Qiita Team-only, not available on qiita.com):**

| Object | Reason Deferred |
|--------|----------------|
| `reactions` | Emoji reactions — only available on Qiita Team, requires team access token |
| `groups` | Internal team groups — Qiita Team only |
| `templates` | Article templates — Qiita Team only |
| `team_memberships` | Team member list — Qiita Team only |

**Object hierarchy:**
- `items` embed a `user` object and an array of `tags` inline.
- `comments` are children of `items` — there is no top-level comments list; must walk item IDs.
- `item_stocks` are children of `users` — must walk user IDs.


## Object Schema

Schemas are static (no schema discovery API). All field types below are derived from the official JSON Schema at `https://qiita.com/api/v2/schema` and verified against live API responses.

---

### `items` (Articles)

Primary key: `id`

| Field | Type | Nullable | Description |
|-------|------|----------|-------------|
| `id` | string | No | Unique 20-character hex item ID |
| `title` | string | No | Article title |
| `body` | string | No | Article body in Markdown |
| `rendered_body` | string | No | Article body rendered as HTML |
| `url` | string | No | Canonical URL of the article |
| `created_at` | string (ISO 8601) | No | Creation timestamp |
| `updated_at` | string (ISO 8601) | No | Last update timestamp |
| `comments_count` | integer | No | Number of comments |
| `likes_count` | integer | No | Number of likes (Qiita only) |
| `stocks_count` | integer | No | Number of stocks (bookmarks) |
| `reactions_count` | integer | No | Emoji reactions count (Qiita Team only) |
| `page_views_count` | integer | Yes | View count (only for the author's own articles) |
| `private` | boolean | No | Whether the item is private (Qiita only) |
| `coediting` | boolean | No | Co-editing mode flag (Qiita Team only) |
| `slide` | boolean | No | Slide mode flag |
| `tags` | array of objects | No | List of tags (see Tag sub-object below) |
| `user` | object | No | Author user (see User sub-object) |
| `group` | object | Yes | Associated group (Qiita Team only, null on Qiita) |
| `organization_url_name` | string | Yes | URL name of associated organization |
| `team_membership` | object | Yes | Team membership details (Qiita Team only) |

**Tag sub-object within `items.tags[]`:**
| Field | Type | Description |
|-------|------|-------------|
| `name` | string | Tag identifier (e.g., `"Python"`) |
| `versions` | array of string | Version strings associated with this tag on the item |

**User sub-object within `items.user`:**
| Field | Type | Nullable | Description |
|-------|------|----------|-------------|
| `id` | string | No | User login ID |
| `name` | string | Yes | Display name |
| `permanent_id` | integer | No | Immutable numeric user ID |
| `profile_image_url` | string | No | Avatar URL |
| `description` | string | Yes | User bio |
| `organization` | string | Yes | Organization name |
| `location` | string | Yes | Location |
| `followers_count` | integer | No | Number of followers |
| `followees_count` | integer | No | Number of people followed |
| `items_count` | integer | No | Number of public articles |
| `twitter_screen_name` | string | Yes | Twitter handle |
| `github_login_name` | string | Yes | GitHub username |
| `facebook_id` | string | Yes | Facebook ID |
| `linkedin_id` | string | Yes | LinkedIn ID |
| `website_url` | string | Yes | Personal website URL |
| `team_only` | boolean | No | Whether the user is Qiita Team only |

**Sample JSON response for `GET /api/v2/items?per_page=1`:**
```json
[
  {
    "rendered_body": "<h1>Article content in HTML</h1>",
    "body": "# Article content in Markdown",
    "coediting": false,
    "comments_count": 0,
    "created_at": "2026-06-07T21:21:25+09:00",
    "group": null,
    "id": "a1b2c3d4e5f6a1b2c3d4",
    "likes_count": 5,
    "private": false,
    "reactions_count": 0,
    "stocks_count": 2,
    "tags": [
      {"name": "Python", "versions": ["3.10"]},
      {"name": "MLflow", "versions": []}
    ],
    "title": "MLflowで実践するLLMOps",
    "updated_at": "2026-06-07T21:21:25+09:00",
    "url": "https://qiita.com/author/items/a1b2c3d4e5f6a1b2c3d4",
    "user": {
      "description": "ML Engineer",
      "facebook_id": null,
      "followees_count": 10,
      "followers_count": 150,
      "github_login_name": "author",
      "id": "author",
      "items_count": 42,
      "linkedin_id": null,
      "location": "Tokyo",
      "name": "Example Author",
      "organization": "Example Corp",
      "permanent_id": 123456,
      "profile_image_url": "https://avatars.example.com/author",
      "team_only": false,
      "twitter_screen_name": "author_tw",
      "website_url": null
    },
    "page_views_count": null,
    "team_membership": null,
    "organization_url_name": null,
    "slide": false
  }
]
```

---

### `users` (User Profiles)

Primary key: `id`

| Field | Type | Nullable | Description |
|-------|------|----------|-------------|
| `id` | string | No | User login ID (username) |
| `name` | string | Yes | Display name |
| `permanent_id` | integer | No | Immutable numeric user ID |
| `description` | string | Yes | User bio/self-description |
| `profile_image_url` | string | No | Avatar image URL |
| `location` | string | Yes | User's location |
| `organization` | string | Yes | Organization affiliation |
| `followers_count` | integer | No | Number of followers |
| `followees_count` | integer | No | Number of accounts followed |
| `items_count` | integer | No | Total public articles posted |
| `twitter_screen_name` | string | Yes | Twitter/X handle |
| `github_login_name` | string | Yes | GitHub username |
| `facebook_id` | string | Yes | Facebook profile ID |
| `linkedin_id` | string | Yes | LinkedIn profile ID |
| `website_url` | string | Yes | Personal/professional website |
| `team_only` | boolean | No | Whether user belongs to a Qiita Team only |

**Authenticated user additional fields** (only from `GET /api/v2/authenticated_user`):
| Field | Type | Description |
|-------|------|-------------|
| `image_monthly_upload_limit` | integer | Monthly image upload byte limit |
| `image_monthly_upload_remaining` | integer | Remaining upload bytes this month |

**Sample JSON response for `GET /api/v2/users/:user_id`:**
```json
{
  "description": "Software engineer interested in distributed systems",
  "facebook_id": null,
  "followees_count": 25,
  "followers_count": 300,
  "github_login_name": "example_user",
  "id": "example_user",
  "items_count": 58,
  "linkedin_id": null,
  "location": "Tokyo, Japan",
  "name": "Example User",
  "organization": "Tech Company",
  "permanent_id": 789012,
  "profile_image_url": "https://avatars.example.com/example_user",
  "team_only": false,
  "twitter_screen_name": "example_tw",
  "website_url": "https://example.com"
}
```

---

### `tags` (Technology Tags)

Primary key: `id` (the tag name)

| Field | Type | Nullable | Description |
|-------|------|----------|-------------|
| `id` | string | No | Tag identifier (e.g., `"Python"`, `"JavaScript"`) — this is the tag name |
| `followers_count` | integer | No | Number of users following this tag |
| `items_count` | integer | No | Number of articles tagged with this tag |
| `icon_url` | string | Yes | URL of the tag icon image |

**Sample JSON response for `GET /api/v2/tags/:tag_id`:**
```json
{
  "followers_count": 48000,
  "icon_url": "https://s3-ap-northeast-1.amazonaws.com/qiita-tag-image/...",
  "id": "Python",
  "items_count": 120000
}
```

---

### `comments` (Item Comments)

Primary key: `id`
Parent object: `items` (accessed via `GET /api/v2/items/:item_id/comments`)

| Field | Type | Nullable | Description |
|-------|------|----------|-------------|
| `id` | string | No | Unique comment ID |
| `body` | string | No | Comment body in Markdown |
| `rendered_body` | string | No | Comment body rendered as HTML |
| `created_at` | string (ISO 8601) | No | Creation timestamp |
| `updated_at` | string (ISO 8601) | No | Last update timestamp |
| `user` | object | No | Commenter's user profile (same schema as User sub-object above) |

**Sample JSON response for `GET /api/v2/items/:item_id/comments`:**
```json
[
  {
    "body": "Great article! Very helpful.",
    "created_at": "2026-05-01T10:00:00+09:00",
    "id": "abc123def456abc123de",
    "rendered_body": "<p>Great article! Very helpful.</p>",
    "updated_at": "2026-05-01T10:00:00+09:00",
    "user": {
      "id": "commenter_user",
      "name": "Commenter",
      "permanent_id": 345678,
      "profile_image_url": "https://avatars.example.com/commenter_user",
      "description": null,
      "followers_count": 10,
      "followees_count": 5,
      "items_count": 3,
      "team_only": false,
      "location": null,
      "organization": null,
      "github_login_name": null,
      "twitter_screen_name": null,
      "facebook_id": null,
      "linkedin_id": null,
      "website_url": null
    }
  }
]
```

---

### `item_stocks` (User Stocks / Bookmarks)

This is not a distinct object type — it is a list of `items` (same schema as `items`) stocked by a given user. Retrieved via `GET /api/v2/users/:user_id/stocks`.

Primary key: item `id`
Parent object: `users`


## Get Object Primary Keys

| Object | Primary Key | Type | Notes |
|--------|-------------|------|-------|
| `items` | `id` | string | 20-character hex string, e.g., `"a1b2c3d4e5f6a1b2c3d4"` |
| `users` | `id` | string | Login username, e.g., `"example_user"`. Also has `permanent_id` (integer) which is more stable if usernames change |
| `tags` | `id` | string | The tag name itself, e.g., `"Python"` |
| `comments` | `id` | string | 20-character hex string |
| `item_stocks` | `id` (of the item) | string | Same as `items.id` |

**Note on `users.id` vs `users.permanent_id`**: The `id` field is the mutable login name. The `permanent_id` is an immutable integer assigned at account creation. Use `permanent_id` as the stable identifier when merging/deduplicating user records across syncs.


## Object Ingestion Type

| Object | Ingestion Type | Notes |
|--------|---------------|-------|
| `items` | `cdc` | `updated_at` is present on each record. The search `query` parameter supports `created:>=YYYY-MM-DD` for filtering by creation date. The `updated:>=` filter is also supported (confirmed via live API test returning results). Use `updated_at` as the cursor field and filter via `query=updated:>=YYYY-MM-DD` for incremental syncs. |
| `users` | `snapshot` | No filter or sort-by-updated parameter exists on `GET /api/v2/users`. Must do a full snapshot on each sync. |
| `tags` | `snapshot` | No incremental filter. `GET /api/v2/tags` returns tags sorted by `count` or `name` only. Full snapshot required. |
| `comments` | `snapshot` (per item) | No top-level comment listing. Must walk each item's comments. No incremental filter. |
| `item_stocks` | `snapshot` (per user) | No top-level stocks listing. Must walk each user's stocks. No incremental filter. |

**Key caveat for `items` CDC**: The max addressable result set per query path is **10,000 records** (page 1–100 × per_page 1–100). For connectors targeting the full public Qiita corpus, date windowing via the `query` parameter is mandatory. See the Read API section.


## Read API for Data Retrieval

### Base URL

```
https://qiita.com/api/v2
```

### Authentication Header (all requests)

```
Authorization: Bearer {access_token}
```

### Rate Limits

| Auth State | Limit | Reset Window | Headers |
|------------|-------|-------------|---------|
| Authenticated | 1,000 requests/hour | Rolling per token | `Rate-Limit`, `Rate-Remaining`, `Rate-Reset` (epoch) |
| Unauthenticated | 60 requests/hour | Rolling per IP | Same headers |

**Connector guidance**: Always authenticate. At 1,000 req/hour, fetching items with `per_page=100` allows ~100,000 items per hour before hitting rate limits. Budget across all streams — don't exhaust the limit on items alone.

---

### Pagination

All list endpoints use **offset-based (page + per_page) pagination**.

| Parameter | Type | Range | Default | Description |
|-----------|------|-------|---------|-------------|
| `page` | integer | 1–100 | 1 | Page number |
| `per_page` | integer | 1–100 | 20 | Records per page |

**Hard cap**: Maximum 100 pages × 100 records = **10,000 records** per query path.

**Response headers**:
- `Total-Count`: Total number of matching records (use to calculate total pages needed)
- `Link`: Contains `rel="first"`, `rel="prev"`, `rel="next"`, `rel="last"` page URLs

**Pagination loop (Python pseudocode)**:
```python
page = 1
per_page = 100
while True:
    response = get(f"/api/v2/items", params={"page": page, "per_page": per_page, "query": query})
    records = response.json()
    if not records:
        break
    yield from records
    if len(records) < per_page:
        break  # last page
    page += 1
    if page > 100:
        break  # hard cap reached — need date windowing
```

---

### GET /api/v2/items — List / Search Articles

**Method**: GET  
**Path**: `/api/v2/items`  
**Default sort**: Newest first by `created_at` (descending)

**Query parameters**:
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `page` | integer | No | Page number (1–100) |
| `per_page` | integer | No | Records per page (1–100, default 20) |
| `query` | string | No | Full-text and filter query string |

**Query syntax** (for the `query` parameter):
| Filter | Example | Description |
|--------|---------|-------------|
| Full-text | `python machine learning` | Free-text keyword search |
| By user | `user:someuser` | Articles by a specific user |
| By tag | `tag:Python` | Articles tagged with a specific tag |
| By tag (OR) | `tag:Python OR tag:Ruby` | Articles with either tag |
| By creation date | `created:>=2024-01-01` | Articles created on or after date |
| By creation date range | `created:>=2024-01-01 created:<=2024-12-31` | Date window |
| By updated date | `updated:>=2024-06-01` | Articles updated on or after date (confirmed via live test) |
| By stock count | `stocks:>=100` | Articles with at least N stocks |

**Incremental sync strategy for `items`**:
1. On initial load: paginate through all date windows using `query=created:>=YYYY-MM-DD created:<=YYYY-MM-DD` with 1-month windows to stay under the 10,000-record cap per window.
2. On incremental runs: use `query=updated:>=<last_sync_datetime>` and paginate through results, advancing the window as needed.
3. Store the maximum `updated_at` from the last successful sync as the cursor.

**Lookback window**: Add a 1-hour lookback (subtract 1 hour from the cursor) to account for late-arriving records and clock skew.

**Example requests**:
```bash
# Full-text search
GET /api/v2/items?query=qiita+user%3AQiita&page=1&per_page=100

# Incremental — updated since cursor
GET /api/v2/items?query=updated%3A%3E%3D2024-06-01T00%3A00%3A00%2B09%3A00&page=1&per_page=100

# Date-windowed initial load
GET /api/v2/items?query=created%3A%3E%3D2023-01-01+created%3A%3C%3D2023-01-31&page=1&per_page=100
```

---

### GET /api/v2/items/:item_id — Get Single Article

**Method**: GET  
**Path**: `/api/v2/items/:item_id`  
**Parameters**: None beyond path param `item_id`  
**Use case**: Fetch full details (including `page_views_count`) for a known item ID.

---

### GET /api/v2/authenticated_user/items — Authenticated User's Articles

**Method**: GET  
**Path**: `/api/v2/authenticated_user/items`  
**Parameters**: `page`, `per_page`  
**Note**: Returns the authenticated user's own items, including `page_views_count` (which is null for other users' items). Useful for connectors that sync a single user's content.

---

### GET /api/v2/users — List All Users

**Method**: GET  
**Path**: `/api/v2/users`  
**Default sort**: TBD (not documented; observed to return recently-active users)  
**Parameters**: `page`, `per_page`  
**Limitation**: No filter or date-based cursor. Full snapshot only. The 10,000-record cap applies.

---

### GET /api/v2/users/:user_id — Get User Profile

**Method**: GET  
**Path**: `/api/v2/users/:user_id`  
**Parameters**: Path param `user_id` (login name)

---

### GET /api/v2/users/:user_id/items — User's Articles

**Method**: GET  
**Path**: `/api/v2/users/:user_id/items`  
**Parameters**: `page`, `per_page`  
**Default sort**: Newest first  
**Use case**: Fetch all articles by a specific user; useful for user-scoped connectors.

---

### GET /api/v2/users/:user_id/followers — User Followers

**Method**: GET  
**Path**: `/api/v2/users/:user_id/followers`  
**Parameters**: `page`, `per_page`  
**Response schema**: Array of User objects (same as `users` schema)

---

### GET /api/v2/users/:user_id/followees — User Followees

**Method**: GET  
**Path**: `/api/v2/users/:user_id/followees`  
**Parameters**: `page`, `per_page`  
**Response schema**: Array of User objects

---

### GET /api/v2/tags — List Tags

**Method**: GET  
**Path**: `/api/v2/tags`  
**Parameters**:
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `page` | integer | No | Page number (1–100) |
| `per_page` | integer | No | Records per page (1–100, default 20) |
| `sort` | string | No | Sort order: `count` (by items_count, default) or `name` (alphabetical) |

**Note**: The 10,000-record cap applies. Qiita has hundreds of thousands of tags; use `sort=count` and paginate to get the most popular tags first. If comprehensive tag coverage is needed, iterate alphabetically using repeated queries.

---

### GET /api/v2/tags/:tag_id — Get Tag Details

**Method**: GET  
**Path**: `/api/v2/tags/:tag_id`  
**Parameters**: Path param `tag_id` (the tag name, URL-encoded)  
**Example**: `GET /api/v2/tags/Python`

---

### GET /api/v2/tags/:tag_id/items — Articles by Tag

**Method**: GET  
**Path**: `/api/v2/tags/:tag_id/items`  
**Parameters**: `page`, `per_page`  
**Default sort**: Newest first  
**Use case**: Fetch all articles tagged with a specific tag.

---

### GET /api/v2/items/:item_id/comments — Comments on an Article

**Method**: GET  
**Path**: `/api/v2/items/:item_id/comments`  
**Parameters**: None (no pagination parameters documented; returns all comments)  
**Default sort**: Newest first  
**Limitation**: No top-level comment listing endpoint exists. To ingest all comments, the connector must first enumerate all items, then fetch comments for each item individually. At 1,000 req/hour, ingesting comments for 10,000+ articles will require careful rate-limit management spread across multiple sync cycles.

---

### GET /api/v2/users/:user_id/stocks — User's Stocked Items

**Method**: GET  
**Path**: `/api/v2/users/:user_id/stocks`  
**Parameters**: `page`, `per_page`  
**Response schema**: Array of Item objects (same schema as `items`)  
**Limitation**: Same per-user walk problem as comments.

---

### GET /api/v2/authenticated_user — Authenticated User Profile

**Method**: GET  
**Path**: `/api/v2/authenticated_user`  
**Parameters**: None  
**Response schema**: User object with additional `image_monthly_upload_limit` and `image_monthly_upload_remaining` fields.

---

### Handling Deleted Records

The Qiita API provides **no soft-delete flag and no deletions feed**. There is no way to detect deleted items, users, or comments through the API.

**Recommended approach**: For `items` (CDC), records that no longer appear in incremental sync results should be treated as potentially deleted. A periodic full snapshot (e.g., weekly) can be compared against the existing table to identify missing IDs and hard-delete them.


## Field Type Mapping

| API Type | JSON Representation | Spark / Delta Type | Notes |
|----------|--------------------|--------------------|-------|
| string | `"text"` | `StringType` | General text fields |
| integer | `42` | `LongType` | Counts, permanent_id |
| boolean | `true` / `false` | `BooleanType` | Flags like `private`, `coediting` |
| string (ISO 8601) | `"2024-06-01T10:00:00+09:00"` | `TimestampType` | `created_at`, `updated_at` — parse with timezone awareness; Qiita uses JST (+09:00) |
| string (URL) | `"https://..."` | `StringType` | URLs are strings |
| array of objects | `[{...}, {...}]` | `ArrayType(StructType(...))` | `tags` array within items |
| object | `{...}` | `StructType(...)` | Nested `user`, `group` objects |
| null | `null` | nullable column | Many optional string/integer fields are nullable |

**Special field behaviors**:
- `items.id`: Pattern `/^[0-9a-f]{20}$/` — 20-character lowercase hex string.
- `users.permanent_id`: Assigned at account creation; never changes even if the `id` (username) is changed.
- `tags.id`: The tag name itself (e.g., `"Python"`) — not a numeric ID.
- `items.page_views_count`: Only populated for the article author's own articles; always `null` for other users' articles fetched without auth or when fetching another user's items.
- `items.tags[].versions`: An array of version strings; empty array `[]` is common (meaning no specific version was tagged).
- Timestamps use ISO 8601 with timezone offset (typically `+09:00` for JST). Normalize to UTC when storing.

---

## Known Quirks

1. **10,000-record hard cap**: The API enforces a maximum of page 100 × per_page 100. Any query path that matches more than 10,000 records requires date-window sharding. This is the most significant architectural constraint for full-corpus ingestion.

2. **No `updated_at` sort order**: The `GET /api/v2/items` endpoint sorts by `created_at` descending only. There is no `sort=updated_at` option. The `updated:>=` query filter works (confirmed: `query=updated:>=2099-01-01` returns `[]`; `query=created:>=2099-01-01` also returns `[]`), but results are still sorted by `created_at`. Incremental windows using `updated:>=` must be sized so that the total matching records stay below the 10,000-record hard cap. For example, on a high-traffic day when thousands of articles are edited, a single `updated:>=yesterday` query may hit the cap and silently truncate results. Size windows narrowly (e.g., hourly or daily) and verify `Total-Count` header is below 10,000 per window before consuming results.

3. **Comments require item walking**: There is no `GET /api/v2/comments` top-level endpoint. Comment ingestion is rate-limit-intensive and should be implemented as a separate, lower-priority stream.

4. **OAuth 2.0 alternative**: If personal access tokens are not available, the connector can use the OAuth 2.0 flow: store `client_id` + `client_secret` + `refresh_token` and POST to `https://qiita.com/api/v2/access_tokens` at runtime to obtain a bearer token. However, the Qiita OAuth flow is user-facing (not a client_credentials grant), so `refresh_token` rotation logic is needed.

5. **`users` list is not ordered or filterable**: `GET /api/v2/users` has no sort or filter options. The observed order appears to be recently active users, but this is not documented. Full snapshot is the only reliable strategy.

6. **Qiita vs. Qiita Team**: Qiita (qiita.com) and Qiita Team (team.qiita.com) are separate products with separate auth tokens. Fields like `coediting`, `reactions_count`, `group`, and `team_membership` are Qiita Team-specific and will typically be `null` or `false` on qiita.com. This connector targets qiita.com only.

7. **`page_views_count` visibility**: This field is only populated when the authenticated user fetches their own articles via `GET /api/v2/authenticated_user/items`. It is `null` for all other article fetches.

---

## Research Log

| Source Type | URL | Accessed (UTC) | Confidence | What it confirmed |
|-------------|-----|----------------|------------|-------------------|
| Official API Docs | https://qiita.com/api/v2/docs | 2026-06-07 | High | All endpoints, auth, rate limits, pagination |
| Official JSON Schema | https://qiita.com/api/v2/schema | 2026-06-07 | High | Complete field types for User, Item, Comment, Tag |
| Live API Response | https://qiita.com/api/v2/items?query=updated%3A%3E%3D2024-01-01&per_page=1 | 2026-06-07 | High | Confirmed `updated:>=` filter works; `updated_at` field present |
| Live API Response | https://qiita.com/api/v2/items?query=updated%3A%3E%3D2099-01-01&per_page=3 | 2026-06-07 | High | Returns `[]` — confirms `updated:>=` filter is genuinely applied (not silently ignored) |
| Live API Response | https://qiita.com/api/v2/items?query=created%3A%3E%3D2099-01-01&per_page=3 | 2026-06-07 | High | Returns `[]` — confirms `created:>=` filter is genuinely applied |
| Live API Response | https://qiita.com/api/v2/items?per_page=3&page=1 | 2026-06-07 | High | Confirmed default sort (newest-first by created_at), full field list |
| Live API Response | https://qiita.com/api/v2/users?per_page=3&page=1 | 2026-06-07 | High | Confirmed user object field list |
| Community Implementation | https://linuxtut.com/en/5074df5fcb81d890897b/ | 2026-06-07 | Medium | Pagination logic, rate limit headers (Rate-Limit, Rate-Remaining, Rate-Reset) |
| Community Article | https://qiita.com/yonex/items/d3ade7c1ae9897536b28 | 2026-06-07 | Medium | Confirmed `created:>=`, `stocks:>=` query filters; search operators consistent with web UI |
| Swagger Definition | https://gist.github.com/keitaoouchi/e65352efa0ff8957062e568ecf907151 | 2026-06-07 | Medium | Cross-reference for endpoint paths and shared parameters |
| Airbyte Connector Catalog | https://docs.airbyte.com/integrations | 2026-06-07 | Low | No Qiita connector found — no reference implementation available |
| Fivetran Connector Directory | https://www.fivetran.com/connectors | 2026-06-07 | Low | No Qiita connector found — no reference implementation available |

**Note on absence of Airbyte/Fivetran reference**: No existing Qiita connector was found on Airbyte or Fivetran. This document is a primary research artifact. All schemas and behaviors were verified against the official Qiita API docs and live API responses.
