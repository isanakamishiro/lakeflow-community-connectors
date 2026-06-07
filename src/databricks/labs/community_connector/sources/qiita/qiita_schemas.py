"""Static schema definitions and metadata for the Qiita connector.

Field definitions are derived from the official Qiita API JSON Schema at
https://qiita.com/api/v2/schema and verified against live API responses
captured in ``qiita_api_doc.md``.
"""

from pyspark.sql.types import (
    ArrayType,
    BooleanType,
    LongType,
    StringType,
    StructField,
    StructType,
)


# ---------------------------------------------------------------------------
# Reusable nested struct definitions
# ---------------------------------------------------------------------------

# Qiita user sub-object — embedded in items, comments, item_stocks.
QIITA_USER_STRUCT = StructType(
    [
        StructField("id", StringType(), True),
        StructField("name", StringType(), True),
        StructField("permanent_id", LongType(), True),
        StructField("profile_image_url", StringType(), True),
        StructField("description", StringType(), True),
        StructField("organization", StringType(), True),
        StructField("location", StringType(), True),
        StructField("followers_count", LongType(), True),
        StructField("followees_count", LongType(), True),
        StructField("items_count", LongType(), True),
        StructField("twitter_screen_name", StringType(), True),
        StructField("github_login_name", StringType(), True),
        StructField("facebook_id", StringType(), True),
        StructField("linkedin_id", StringType(), True),
        StructField("website_url", StringType(), True),
        StructField("team_only", BooleanType(), True),
    ]
)

# Inline tag struct on items.tags[] — name + versions array.
ITEM_TAG_STRUCT = StructType(
    [
        StructField("name", StringType(), True),
        StructField("versions", ArrayType(StringType()), True),
    ]
)


# ---------------------------------------------------------------------------
# Table schemas
# ---------------------------------------------------------------------------

ITEMS_SCHEMA = StructType(
    [
        StructField("id", StringType(), False),
        StructField("title", StringType(), True),
        StructField("body", StringType(), True),
        StructField("rendered_body", StringType(), True),
        StructField("url", StringType(), True),
        StructField("created_at", StringType(), True),
        StructField("updated_at", StringType(), True),
        StructField("comments_count", LongType(), True),
        StructField("likes_count", LongType(), True),
        StructField("stocks_count", LongType(), True),
        StructField("reactions_count", LongType(), True),
        StructField("page_views_count", LongType(), True),
        StructField("private", BooleanType(), True),
        StructField("coediting", BooleanType(), True),
        StructField("slide", BooleanType(), True),
        StructField("organization_url_name", StringType(), True),
        StructField("tags", ArrayType(ITEM_TAG_STRUCT), True),
        StructField("user", QIITA_USER_STRUCT, True),
    ]
)

USERS_SCHEMA = StructType(
    [
        StructField("id", StringType(), False),
        StructField("name", StringType(), True),
        StructField("permanent_id", LongType(), True),
        StructField("description", StringType(), True),
        StructField("profile_image_url", StringType(), True),
        StructField("location", StringType(), True),
        StructField("organization", StringType(), True),
        StructField("followers_count", LongType(), True),
        StructField("followees_count", LongType(), True),
        StructField("items_count", LongType(), True),
        StructField("twitter_screen_name", StringType(), True),
        StructField("github_login_name", StringType(), True),
        StructField("facebook_id", StringType(), True),
        StructField("linkedin_id", StringType(), True),
        StructField("website_url", StringType(), True),
        StructField("team_only", BooleanType(), True),
    ]
)

TAGS_SCHEMA = StructType(
    [
        StructField("id", StringType(), False),
        StructField("items_count", LongType(), True),
        StructField("icon_url", StringType(), True),
        StructField("followers_count", LongType(), True),
    ]
)

COMMENTS_SCHEMA = StructType(
    [
        StructField("id", StringType(), False),
        StructField("item_id", StringType(), True),
        StructField("body", StringType(), True),
        StructField("rendered_body", StringType(), True),
        StructField("created_at", StringType(), True),
        StructField("updated_at", StringType(), True),
        StructField("user", QIITA_USER_STRUCT, True),
    ]
)

# Stocked items share the items schema (Qiita API returns Item objects).
ITEM_STOCKS_SCHEMA = ITEMS_SCHEMA


# ---------------------------------------------------------------------------
# Lookup tables consumed by the connector
# ---------------------------------------------------------------------------

SUPPORTED_TABLES = [
    "items",
    "users",
    "tags",
    "comments",
    "item_stocks",
]

TABLE_SCHEMAS = {
    "items": ITEMS_SCHEMA,
    "users": USERS_SCHEMA,
    "tags": TAGS_SCHEMA,
    "comments": COMMENTS_SCHEMA,
    "item_stocks": ITEM_STOCKS_SCHEMA,
}

# Metadata declares how each table is ingested.
# - items: CDC keyed on updated_at (the API exposes ``query=updated:>=YYYY-MM-DD``).
# - users / tags / comments / item_stocks: snapshot only; no incremental filter.
TABLE_METADATA = {
    "items": {
        "primary_keys": ["id"],
        "cursor_field": "updated_at",
        "ingestion_type": "cdc",
    },
    "users": {
        "primary_keys": ["id"],
        "cursor_field": None,
        "ingestion_type": "snapshot",
    },
    "tags": {
        "primary_keys": ["id"],
        "cursor_field": None,
        "ingestion_type": "snapshot",
    },
    "comments": {
        "primary_keys": ["id"],
        "cursor_field": None,
        "ingestion_type": "snapshot",
    },
    "item_stocks": {
        "primary_keys": ["id"],
        "cursor_field": None,
        "ingestion_type": "snapshot",
    },
}

# Tables that participate in partitioned streaming. Only ``items`` has a
# range filter (``updated:>=``); everything else is a per-call snapshot that
# falls back to the single-driver ``read_table`` path.
PARTITIONED_TABLES = {"items"}


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

QIITA_BASE_URL = "https://qiita.com/api/v2"
QIITA_MAX_PER_PAGE = 100
QIITA_MAX_PAGE = 100  # hard cap: page 1..100

DEFAULT_PER_PAGE = 100
DEFAULT_WINDOW_DAYS = 1
DEFAULT_MAX_RECORDS_PER_BATCH = 1000

# Earliest known activity on Qiita predates 2011 — use 2011-09-16 as a safe
# floor for the partitioned items stream when no start_date is supplied.
DEFAULT_START_DATE = "2011-09-16T00:00:00+00:00"

RETRIABLE_STATUS_CODES = {429, 500, 502, 503, 504}
MAX_RETRIES = 5
INITIAL_BACKOFF_SECONDS = 1.0
HTTP_TIMEOUT_SECONDS = 30
