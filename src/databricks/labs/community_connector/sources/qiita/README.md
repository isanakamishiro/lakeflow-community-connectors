# Lakeflow Qiita Community Connector

This documentation describes how to configure and use the **Qiita** Lakeflow community connector to ingest data from the [Qiita API v2](https://qiita.com/api/v2/docs) into Databricks. Qiita is a Japanese knowledge-sharing platform for developers, hosting technical articles, user profiles, tags, and comments.


## Prerequisites

- **Qiita account**: A Qiita user account at [https://qiita.com](https://qiita.com).
- **Personal Access Token**:
  - Generated from Qiita account settings and supplied to the connector as the `access_token` option.
  - Required scope: `read_qiita` (read public and private Qiita data for the authenticated user).
  - Format: a 40-character lowercase hexadecimal string.
- **Network access**: The environment running the connector must be able to reach `https://qiita.com/api/v2`.
- **Lakeflow / Databricks environment**: A workspace where you can register a Lakeflow community connector and run ingestion pipelines.


## Setup

### Required Connection Parameters

Provide the following **connection-level** options when configuring the connector. These correspond to the connection options exposed by the connector.

| Parameter | Type | Required | Description | Example |
|---|---|---|---|---|
| `access_token` | String | Yes | Qiita Personal Access Token with the `read_qiita` scope. Used as a Bearer token for API authentication. | `0123456789abcdef0123456789abcdef01234567` |
| `start_date` | String | Yes | Lower bound for the initial sync of the `items` (CDC) table, in ISO 8601 format (`YYYY-MM-DD` or full timestamp). Defaults to `2011-09-16` if left blank. | `2024-01-01T00:00:00+00:00` |
| `base_url` | String | No | Override for the Qiita API base URL. Defaults to `https://qiita.com/api/v2`. Typically only needed for testing or Qiita Team deployments. | `https://qiita.com/api/v2` |
| `externalOptionsAllowList` | String | Yes | Comma-separated list of table-specific option names that are allowed to be passed through to the connector. This connector requires table-specific options, so this parameter must be set. | `per_page,window_days,sort,item_id,max_records_per_batch` |

The full list of supported table-specific options for `externalOptionsAllowList` is:
`per_page,window_days,sort,item_id,max_records_per_batch`

> **Note**: Table-specific options such as `item_id`, `window_days`, or `sort` are **not** connection parameters. They are provided per-table via `table_configuration` in the pipeline specification. These option names must be included in `externalOptionsAllowList` for the connection to allow them.

### Obtaining the Required Parameters

- **Qiita Personal Access Token**:
  1. Sign in to Qiita at [https://qiita.com](https://qiita.com).
  2. Navigate to [https://qiita.com/settings/tokens/new](https://qiita.com/settings/tokens/new) (**Settings → Applications → Personal access tokens → Generate new token**).
  3. Enter a description for the token (e.g., `databricks-lakeflow-connector`).
  4. Select the **`read_qiita`** scope. Do not select `write_qiita` — the connector only performs read operations.
  5. Click **Generate token**.
  6. Copy the generated 40-character hexadecimal token immediately — Qiita will not show it again. Use this value as the `access_token` connection option.

- **`start_date`** (for incremental sync of `items`):
  - Use the earliest date from which you want to ingest articles.
  - If you want a full historical backfill, leave it at the default (`2011-09-16`, which predates the Qiita launch).
  - For a recent-only sync, set it to a recent cutoff (e.g., `2024-01-01`) to avoid scanning the entire archive.

- **Qiita Team / `base_url`** (optional):
  - This connector targets **Qiita (qiita.com) only**. Qiita Team (`team.qiita.com`) uses separate tokens and exposes additional fields not covered by this connector.

### Create a Unity Catalog Connection

A Unity Catalog connection for this connector can be created in two ways via the UI:

1. Follow the **Lakeflow Community Connector** UI flow from the **Add Data** page.
2. Select any existing Lakeflow Community Connector connection for this source or create a new one.
3. Set `externalOptionsAllowList` to `per_page,window_days,sort,item_id,max_records_per_batch` (required for this connector to pass table-specific options).

The connection can also be created using the standard Unity Catalog API.


## Supported Objects

The Qiita connector exposes a **static list** of five tables:

- `items`
- `users`
- `tags`
- `comments`
- `item_stocks`

### Object summary, primary keys, and ingestion mode

| Table | Description | Ingestion Type | Primary Key | Incremental Cursor | Notes |
|---|---|---|---|---|---|
| `items` | Technical articles published on Qiita | `cdc` | `id` (20-char hex string) | `updated_at` | Partitioned streaming reads using day-sized windows on `updated:>=` filter. |
| `users` | User profiles (recently-active users from `GET /users`) | `snapshot` | `id` (login username) | n/a | Full snapshot each sync. Use `permanent_id` (integer) as the stable identifier if username changes are a concern. |
| `tags` | Technology tags that categorize articles | `snapshot` | `id` (tag name, e.g. `Python`) | n/a | Sorted by article count by default. |
| `comments` | Comments on a single Qiita article | `snapshot` | `id` (20-char hex string) | n/a | **Requires `item_id` in `table_configuration`** — there is no top-level comments listing. |
| `item_stocks` | Articles stocked (bookmarked) by the token-owner | `snapshot` | `id` (item id) | n/a | Uses `GET /authenticated_user/stocks` — returns only the token-owner's bookmarks. Records share the `items` schema. |

### Incremental sync strategy for `items`

The `items` table is the only table that supports a usable range filter (Qiita's `query=updated:>=YYYY-MM-DD`), and is therefore the only table that participates in partitioned streaming reads.

- The connector splits the `(start_date, now]` range into day-sized windows (configurable via `window_days`) and reads each window in parallel.
- The lower bound is pushed down to the API as `query=updated:>=YYYY-MM-DD` (date precision only — Qiita does not accept finer-grained `updated:>=` values).
- The upper bound is applied **client-side** because Qiita does not document an `updated:<=` filter. Records updated after a window's upper bound are silently skipped on that partition and picked up by a later partition (CDC-with-PK semantics make this safe — duplicate emissions upsert cleanly).
- The cursor is capped at connector init time, so `Trigger.AvailableNow` terminates: once a stream catches up, the next trigger creates a fresh connector with a newer cap.

### Important caveats

- **10,000-record hard cap per query path**: Qiita enforces a maximum of page 1–100 × per_page 1–100 = **10,000 records** per query path. The `items` connector mitigates this by date-windowing, but if a single day produces more than 10,000 updates, records will be silently truncated. Reduce `window_days` (or shrink `start_date` increments) for very active periods.
- **No deletes feed**: Qiita does not expose a soft-delete flag or a deletions endpoint. The connector does **not** detect deleted items, users, or comments. If you need delete reconciliation, schedule a periodic full snapshot and compare missing IDs downstream.
- **Qiita vs Qiita Team**: Fields such as `coediting`, `reactions_count`, `group`, `team_membership`, and `organization_url_name` are Qiita Team–specific. On qiita.com they are typically `false` or `null`. This connector targets qiita.com only.
- **`page_views_count`**: Only populated when the authenticated user fetches their own articles. For other users' articles, this field is always `null`.


## Table Configurations

### Source & Destination

These are set directly under each `table` object in the pipeline spec:

| Option | Required | Description |
|---|---|---|
| `source_table` | Yes | Table name in the source system (one of `items`, `users`, `tags`, `comments`, `item_stocks`). |
| `destination_catalog` | No | Target catalog (defaults to pipeline's default). |
| `destination_schema` | No | Target schema (defaults to pipeline's default). |
| `destination_table` | No | Target table name (defaults to `source_table`). |

### Common `table_configuration` options

These are set inside the `table_configuration` map alongside any source-specific options:

| Option | Required | Description |
|---|---|---|
| `scd_type` | No | `SCD_TYPE_1` (default) or `SCD_TYPE_2`. Only applicable to tables with CDC or SNAPSHOT ingestion mode; APPEND_ONLY tables do not support this option. |
| `primary_keys` | No | List of columns to override the connector's default primary keys. |
| `sequence_by` | No | Column used to order records for SCD Type 2 change tracking. |

### Source-specific `table_configuration` options

| Option | Applicable Tables | Required | Description | Default |
|---|---|---|---|---|
| `per_page` | All tables | No | API page size (1–100). Larger values use fewer requests but each request is heavier. | `100` |
| `window_days` | `items` | No | Partition window size in days for the partitioned `items` stream. Reduce to `1` (or below) for high-volume days to avoid the 10,000-record per-window cap. | `1` |
| `sort` | `tags` | No | Tag sort order. Qiita supports `count` (most-tagged first) or `name` (alphabetical). | `count` |
| `item_id` | `comments` | **Yes** | The 20-character hex `items.id` whose comments should be ingested. There is no top-level comments listing on Qiita, so each `comments` table targets exactly one article. To ingest comments for multiple articles, configure one `table` entry per `item_id`. | — |
| `max_records_per_batch` | (reserved) | No | Soft cap on records returned per `read_table` micro-batch. | `1000` |


## Data Type Mapping

The connector maps Qiita JSON fields to Spark types as follows:

| Qiita JSON Type | Example Fields | Spark Type | Notes |
|---|---|---|---|
| string | `id`, `title`, `body`, `rendered_body`, `url` | `StringType` | Supports long Markdown / HTML bodies. |
| integer (32/64-bit) | `permanent_id`, `comments_count`, `likes_count`, `stocks_count`, `followers_count` | `LongType` | All numeric counters and IDs use `LongType` to avoid overflow. |
| boolean | `private`, `coediting`, `slide`, `team_only` | `BooleanType` | Qiita Team–specific flags are typically `false` on qiita.com. |
| ISO 8601 datetime (string) | `created_at`, `updated_at` | `StringType` | Stored as ISO 8601 strings (Qiita uses JST `+09:00`). Downstream consumers can cast to `TimestampType`. |
| object | `user` (on `items`, `comments`) | `StructType` | Nested user is preserved as a struct, not flattened. |
| array of objects | `items.tags[]` | `ArrayType(StructType(...))` | Each tag has a `name` and a `versions` array of strings. |
| array of strings | `items.tags[].versions` | `ArrayType(StringType)` | Often empty (no specific version tagged). |
| null | optional fields (`description`, `location`, `organization_url_name`, …) | nullable column | Missing nested objects are surfaced as `null`, not `{}`. |

Notable schema details:

- **`items.id`, `comments.id`**: 20-character lowercase hex strings (`^[0-9a-f]{20}$`).
- **`users.id` vs `users.permanent_id`**: `id` is the mutable login name. `permanent_id` is an immutable integer assigned at account creation — prefer it as the stable identifier when merging records.
- **`tags.id`**: The tag name itself (e.g., `"Python"`), not a numeric ID.
- **`items.page_views_count`**: Always `null` unless the article belongs to the token owner.


## How to Run

### Step 1: Clone/Copy the Source Connector Code

Use the Lakeflow Community Connector UI to copy or reference the Qiita connector source in your workspace. This will typically place the connector code (`qiita.py` and `qiita_schemas.py`) under a project path that Lakeflow can load.

### Step 2: Configure Your Pipeline

In your pipeline code (e.g. `ingest.py`), configure a `pipeline_spec` that references:

- A **Unity Catalog connection** that uses this Qiita connector.
- One or more **tables** to ingest, each with optional `table_configuration`.

Example `pipeline_spec` covering the typical ingestion mix:

```json
{
  "pipeline_spec": {
    "connection_name": "qiita_connection",
    "object": [
      {
        "table": {
          "source_table": "items",
          "table_configuration": {
            "window_days": "1",
            "per_page": "100"
          }
        }
      },
      {
        "table": {
          "source_table": "users",
          "table_configuration": {
            "per_page": "100"
          }
        }
      },
      {
        "table": {
          "source_table": "tags",
          "table_configuration": {
            "sort": "count",
            "per_page": "100"
          }
        }
      },
      {
        "table": {
          "source_table": "comments",
          "table_configuration": {
            "item_id": "a1b2c3d4e5f6a1b2c3d4"
          }
        }
      },
      {
        "table": {
          "source_table": "item_stocks",
          "table_configuration": {
            "per_page": "100"
          }
        }
      }
    ]
  }
}
```

- `connection_name` must point to the UC connection configured with your Qiita `access_token` (and optional `start_date` / `base_url`).
- For `comments`, **`item_id` is required**. To ingest comments for multiple articles, add one `table` entry per article you care about.
- `item_stocks` returns only the **token-owner's** stocked items — there is no per-user-stocks option in this connector (Qiita does not provide a top-level listing).
- (Optional) Customize the source connector code if needed for special use cases.

### Step 3: Run and Schedule the Pipeline

Run the pipeline using your standard Lakeflow / Databricks orchestration (e.g., a scheduled job or workflow). For the partitioned `items` stream:

- On the **first run**, the connector splits `(start_date, now]` into `window_days`-sized windows and reads each in parallel.
- On **subsequent runs**, the cursor is restored from the offset store and only newer windows are processed.
- Trigger.AvailableNow terminates correctly because `latest_offset` is capped at connector init time.

#### Best Practices

- **Start small**: Begin with a single table (e.g. `tags`, then `items` with a recent `start_date`) to validate configuration and data shape before backfilling history.
- **Respect the 1,000 req/hour rate limit**: Qiita allows 1,000 authenticated requests per hour per token. At `per_page=100`, that is up to 100,000 records/hour. Budget across all configured tables — don't exhaust the limit on `items` alone.
- **Tune `window_days` for active periods**: A single day on Qiita typically produces hundreds to low-thousands of article updates. If you see truncated results during high-traffic periods, lower `window_days` (or set it to `1` and split `start_date` segments).
- **Backfill carefully**: Backfilling the entire Qiita corpus (from 2011) requires thousands of API calls. Start with a recent `start_date` and lengthen the window only when the steady-state sync works.
- **Use `permanent_id` for joins**: When joining `users` to `items.user`, prefer `permanent_id` over `id` — Qiita usernames are mutable.
- **Comments are per-item**: Each `comments` table entry targets a single article. For large-scale comment ingestion, prefer a downstream job that selects high-value `item_id`s and adds dedicated `table` entries, rather than walking every item.

#### Troubleshooting

**Common Issues:**

- **Authentication failure / `401 Unauthorized`**:
  - Verify the `access_token` is exactly 40 hex characters and has not been revoked.
  - Confirm the token was generated with the `read_qiita` scope.
  - Re-generate the token at [https://qiita.com/settings/tokens/new](https://qiita.com/settings/tokens/new) if in doubt.
- **`comments` table fails with `requires 'item_id' in table_options`**:
  - The `comments` table requires an `item_id` in `table_configuration`. Qiita has no top-level comments listing endpoint — each table entry must target a specific article.
- **Rate limiting / `429 Too Many Requests`**:
  - The connector automatically retries on `429`, `500`, `502`, `503`, and `504` with exponential backoff (up to 5 attempts), and respects the `Rate-Reset` header when present.
  - If errors persist, reduce the number of concurrent tables, lengthen the schedule interval, or split work across tokens (Qiita rate-limits per token).
- **Truncated `items` results on high-volume days**:
  - Qiita caps any query path at 10,000 records. If `Total-Count` for a window exceeds 10,000, results are silently truncated. Lower `window_days` (default `1`) until each window's `Total-Count` stays under 10,000.
- **`page_views_count` is always `null`**:
  - This is expected for any article that is not authored by the token owner. Qiita only exposes view counts for the article's own author.
- **No new data on incremental sync**:
  - `latest_offset` is capped at connector init time. If nothing was updated since the last sync's cap, the next sync correctly returns no records — this is expected behavior.
- **Missing fields after deletion**:
  - Qiita exposes no deletes feed. The connector cannot tombstone removed articles. For delete reconciliation, schedule a periodic snapshot job and reconcile downstream.


## References

- Connector implementation: `src/databricks/labs/community_connector/sources/qiita/qiita.py`
- Connector schemas: `src/databricks/labs/community_connector/sources/qiita/qiita_schemas.py`
- Connector API documentation: `src/databricks/labs/community_connector/sources/qiita/qiita_api_doc.md`
- Official Qiita API documentation:
  - [Qiita API v2 reference (Japanese)](https://qiita.com/api/v2/docs)
  - [Qiita API v2 JSON Schema](https://qiita.com/api/v2/schema)
  - [Generate a personal access token](https://qiita.com/settings/tokens/new)
- [Lakeflow Community Connectors Repository](https://github.com/databrickslabs/lakeflow-community-connectors)
