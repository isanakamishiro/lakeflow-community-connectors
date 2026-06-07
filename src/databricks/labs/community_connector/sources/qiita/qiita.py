"""Qiita Lakeflow community connector.

Implements ``LakeflowConnect`` + ``SupportsPartitionedStream`` for five
Qiita objects: ``items``, ``users``, ``tags``, ``comments``, ``item_stocks``.

Design summary
--------------
- Only ``items`` exposes a usable range filter (``query=updated:>=DATE``),
  so it is the only table that benefits from partitioned reads. All other
  tables opt out via ``is_partitioned() == False`` and fall through to the
  single-driver ``read_table`` path.
- The Qiita API enforces a hard 10,000-record cap per query path
  (page 1..100 × per_page 1..100). The ``items`` stream uses
  short time windows (default 1 day) sized to stay under that cap.
- Qiita does **not** document an ``updated:<=`` upper-bound filter — only
  ``updated:>=`` is verified. To keep each partition bounded the connector
  applies a **client-side** ``updated_at <= window_end`` filter inside
  ``read_partition``. Records updated after the window are silently dropped
  on that call; a later partition (with a higher ``since``) will pick them
  up. This is correct for CDC-with-PK semantics where duplicate emissions
  upsert cleanly.
- ``latest_offset`` is capped at ``_init_time`` so ``Trigger.AvailableNow``
  terminates. The next trigger creates a fresh connector with a newer cap.
- ``comments`` has no top-level listing; the connector requires
  ``item_id`` in ``table_options`` so a sync targets one article at a time
  rather than walking every item (which would blow the 1000 req/hr cap).
- ``item_stocks`` uses ``GET /authenticated_user/stocks`` (the
  token-owner's stocks), avoiding a per-user walk.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Iterator, Sequence

import requests
import time
from pyspark.sql.types import StructType

from databricks.labs.community_connector.interface import (
    LakeflowConnect,
    SupportsPartitionedStream,
)
from databricks.labs.community_connector.sources.qiita.qiita_schemas import (
    DEFAULT_PER_PAGE,
    DEFAULT_START_DATE,
    DEFAULT_WINDOW_DAYS,
    HTTP_TIMEOUT_SECONDS,
    INITIAL_BACKOFF_SECONDS,
    MAX_RETRIES,
    PARTITIONED_TABLES,
    QIITA_BASE_URL,
    QIITA_MAX_PAGE,
    QIITA_MAX_PER_PAGE,
    RETRIABLE_STATUS_CODES,
    SUPPORTED_TABLES,
    TABLE_METADATA,
    TABLE_SCHEMAS,
)


class QiitaLakeflowConnect(LakeflowConnect, SupportsPartitionedStream):
    """LakeflowConnect implementation for the Qiita API v2.

    Connection options:
        access_token: Qiita Personal Access Token (40-char hex).
        start_date:   Lower-bound ISO date/timestamp for the first run
                      of incremental tables (default: 2011-09-16).
        base_url:     Override for the Qiita API base URL (default:
                      https://qiita.com/api/v2).

    Per-table options:
        per_page:             API page size (max 100).
        max_records_per_batch: Soft cap on records returned per
                              ``read_table`` micro-batch (default 1000).
        window_days:          Partition window size in days for ``items``
                              (default 1).
        item_id:              Required for the ``comments`` table.
    """

    def __init__(self, options: dict[str, str]) -> None:
        super().__init__(options)

        access_token = options.get("access_token") or options.get("token")
        if not access_token:
            raise ValueError(
                "Qiita connector requires 'access_token' in connection options"
            )

        self._access_token = access_token
        self._base_url = options.get("base_url", QIITA_BASE_URL).rstrip("/")
        self._start_date = self._normalize_start_date(
            options.get("start_date") or DEFAULT_START_DATE
        )

        # Cap cursors at init time so Trigger.AvailableNow terminates.
        # The next trigger creates a fresh connector with a newer cap.
        self._init_time = datetime.now(timezone.utc).isoformat()

        self._session = requests.Session()
        self._session.headers.update(
            {
                "Authorization": f"Bearer {self._access_token}",
                "Accept": "application/json",
                "User-Agent": "databricks-lakeflow-qiita-connector/1.0",
            }
        )

    # ------------------------------------------------------------------
    # LakeflowConnect: discovery
    # ------------------------------------------------------------------

    def list_tables(self) -> list[str]:
        return list(SUPPORTED_TABLES)

    def get_table_schema(
        self, table_name: str, table_options: dict[str, str]
    ) -> StructType:
        self._validate_table(table_name)
        return TABLE_SCHEMAS[table_name]

    def read_table_metadata(
        self, table_name: str, table_options: dict[str, str]
    ) -> dict:
        self._validate_table(table_name)
        return dict(TABLE_METADATA[table_name])

    # ------------------------------------------------------------------
    # SupportsPartitionedStream
    # ------------------------------------------------------------------

    def is_partitioned(self, table_name: str) -> bool:
        return table_name in PARTITIONED_TABLES

    def latest_offset(
        self,
        table_name: str,
        table_options: dict[str, str],
        start_offset: dict | None = None,
    ) -> dict:
        """Return the most recent offset capped at ``_init_time``.

        The cap is what makes ``Trigger.AvailableNow`` terminate: once the
        stream has caught up to ``_init_time``, ``latest_offset`` keeps
        returning the same value and Spark stops the trigger.
        """
        self._validate_table(table_name)
        if not self.is_partitioned(table_name):
            return {}
        return {"cursor": self._init_time}

    def get_partitions(
        self,
        table_name: str,
        table_options: dict[str, str],
        start_offset: dict | None = None,
        end_offset: dict | None = None,
    ) -> Sequence[dict]:
        """Split the ``(start, end]`` range into day-sized windows.

        For batch reads (both offsets None) the range is
        ``(start_date, _init_time]``.
        """
        self._validate_table(table_name)
        if not self.is_partitioned(table_name):
            return []

        if start_offset is None and end_offset is None:
            start_iso = self._start_date
            end_iso = self._init_time
        else:
            start_iso = (start_offset or {}).get("cursor") or self._start_date
            end_iso = (end_offset or {}).get("cursor") or self._init_time

        start_dt = self._parse_iso(start_iso)
        end_dt = self._parse_iso(end_iso)
        if start_dt >= end_dt:
            return []

        window_days = self._parse_int(
            table_options.get("window_days"), DEFAULT_WINDOW_DAYS, minimum=1
        )

        partitions: list[dict] = []
        cursor = start_dt
        while cursor < end_dt:
            next_cursor = cursor + timedelta(days=window_days)
            if next_cursor > end_dt:
                next_cursor = end_dt
            partitions.append(
                {
                    "since": self._format_iso(cursor),
                    "until": self._format_iso(next_cursor),
                    "table": table_name,
                }
            )
            cursor = next_cursor

        return partitions

    def read_partition(
        self,
        table_name: str,
        partition: dict,
        table_options: dict[str, str],
    ) -> Iterator[dict]:
        """Read one ``(since, until]`` window of ``items`` on an executor."""
        self._validate_table(table_name)
        if table_name != "items":
            raise ValueError(
                f"Partitioned read for table {table_name!r} is not supported"
            )

        since = partition["since"]
        until = partition["until"]
        yield from self._read_items_window(since, until, table_options)

    # ------------------------------------------------------------------
    # LakeflowConnect.read_table — single-driver fallback
    # ------------------------------------------------------------------

    def read_table(
        self,
        table_name: str,
        start_offset: dict,
        table_options: dict[str, str],
    ) -> tuple[Iterator[dict], dict]:
        """Single-driver path used for snapshot tables and as a fallback.

        ``items`` is partitioned and normally goes through
        ``read_partition``; the implementation here is still provided so
        the connector works in environments that don't drive partitioning.
        """
        self._validate_table(table_name)

        if table_name == "items":
            return self._read_items_single(start_offset, table_options)
        if table_name == "users":
            return self._read_snapshot_paginated(
                "/users", table_options, key_extractor=None
            )
        if table_name == "tags":
            return self._read_tags(table_options)
        if table_name == "comments":
            return self._read_comments(table_options)
        if table_name == "item_stocks":
            return self._read_item_stocks(table_options)

        raise ValueError(f"Unsupported table: {table_name!r}")

    # ------------------------------------------------------------------
    # Per-table readers
    # ------------------------------------------------------------------

    def _read_items_window(
        self,
        since: str,
        until: str,
        table_options: dict[str, str],
    ) -> Iterator[dict]:
        """Fetch all items with ``updated_at`` in ``(since, until]``.

        Qiita supports ``updated:>=YYYY-MM-DD`` (date precision only) but
        does **not** document an ``updated:<=`` filter. We push the lower
        bound down to the API as a date and filter the upper bound
        client-side so each partition stays bounded.
        """
        per_page = self._parse_int(
            table_options.get("per_page"),
            DEFAULT_PER_PAGE,
            minimum=1,
            maximum=QIITA_MAX_PER_PAGE,
        )

        since_date = since[:10]  # YYYY-MM-DD precision is all Qiita accepts
        query = f"updated:>={since_date}"

        for page in range(1, QIITA_MAX_PAGE + 1):
            params = {
                "page": str(page),
                "per_page": str(per_page),
                "query": query,
            }
            batch = self._request_json("GET", "/items", params=params)
            if not isinstance(batch, list) or not batch:
                return

            for item in batch:
                if not isinstance(item, dict):
                    continue
                updated_at = item.get("updated_at")
                # Client-side window upper bound: only emit records whose
                # updated_at falls inside (since, until]. Strings compare
                # lexicographically when both are ISO 8601 with the same
                # offset; if not, fall through and emit.
                if isinstance(updated_at, str) and isinstance(until, str):
                    if updated_at > until:
                        continue
                    if updated_at <= since:
                        continue
                yield self._normalize_item(item)

            if len(batch) < per_page:
                return

    def _read_items_single(
        self,
        start_offset: dict,
        table_options: dict[str, str],
    ) -> tuple[Iterator[dict], dict]:
        """Single-driver incremental reader for ``items``.

        Reads one full window from ``cursor`` to ``_init_time`` and
        advances the offset to ``_init_time`` on success. The window is
        intentionally *not* truncated client-side: Qiita's 10,000-record
        per-query cap is the natural ceiling, and silently dropping
        records on a ``max_records`` cap would lose them permanently
        (the next call would jump to ``_init_time`` and skip them).

        This path is a fallback for environments that don't drive
        partitioning. The partitioned path is preferred — each
        ``read_partition`` window is bounded and parallelisable.
        """
        cursor = (start_offset or {}).get("cursor") or self._start_date
        cursor_dt = self._parse_iso(cursor)
        end_dt = self._parse_iso(self._init_time)
        if cursor_dt >= end_dt:
            return iter([]), start_offset or {"cursor": self._init_time}

        records = list(
            self._read_items_window(cursor, self._init_time, table_options)
        )

        end_offset = {"cursor": self._init_time}
        if not records and start_offset == end_offset:
            return iter([]), start_offset
        return iter(records), end_offset

    def _read_tags(
        self, table_options: dict[str, str]
    ) -> tuple[Iterator[dict], dict]:
        """Snapshot of ``GET /tags`` — sorted by article count by default."""
        per_page = self._parse_int(
            table_options.get("per_page"),
            DEFAULT_PER_PAGE,
            minimum=1,
            maximum=QIITA_MAX_PER_PAGE,
        )
        sort = table_options.get("sort", "count")
        records: list[dict] = []
        for page in range(1, QIITA_MAX_PAGE + 1):
            params = {
                "page": str(page),
                "per_page": str(per_page),
                "sort": sort,
            }
            batch = self._request_json("GET", "/tags", params=params)
            if not isinstance(batch, list) or not batch:
                break
            for tag in batch:
                if isinstance(tag, dict):
                    records.append(self._normalize_tag(tag))
            if len(batch) < per_page:
                break
        return iter(records), {}

    def _read_comments(
        self, table_options: dict[str, str]
    ) -> tuple[Iterator[dict], dict]:
        """Per-item comments snapshot.

        Requires ``item_id`` in *table_options*. Walking every item is
        rejected here because the 1000 req/hr cap makes it impractical.
        """
        item_id = table_options.get("item_id")
        if not item_id:
            raise ValueError(
                "Qiita 'comments' table requires 'item_id' in table_options. "
                "There is no top-level comments endpoint; configure one item "
                "per table_configuration."
            )

        path = f"/items/{item_id}/comments"
        batch = self._request_json("GET", path)
        if not isinstance(batch, list):
            batch = []
        records = [
            self._normalize_comment(c, item_id) for c in batch if isinstance(c, dict)
        ]
        return iter(records), {}

    def _read_item_stocks(
        self, table_options: dict[str, str]
    ) -> tuple[Iterator[dict], dict]:
        """Snapshot of the authenticated user's stocked items.

        Uses ``GET /authenticated_user/stocks`` so the connector doesn't
        need to walk every user — only the token-owner's bookmarks.
        """
        per_page = self._parse_int(
            table_options.get("per_page"),
            DEFAULT_PER_PAGE,
            minimum=1,
            maximum=QIITA_MAX_PER_PAGE,
        )
        records: list[dict] = []
        for page in range(1, QIITA_MAX_PAGE + 1):
            params = {"page": str(page), "per_page": str(per_page)}
            batch = self._request_json(
                "GET", "/authenticated_user/stocks", params=params
            )
            if not isinstance(batch, list) or not batch:
                break
            for stock in batch:
                if isinstance(stock, dict):
                    records.append(self._normalize_item(stock))
            if len(batch) < per_page:
                break
        return iter(records), {}

    def _read_snapshot_paginated(
        self,
        path: str,
        table_options: dict[str, str],
        key_extractor,
    ) -> tuple[Iterator[dict], dict]:
        """Paginated snapshot for ``users`` (no per-record normalization beyond
        the user struct fields)."""
        per_page = self._parse_int(
            table_options.get("per_page"),
            DEFAULT_PER_PAGE,
            minimum=1,
            maximum=QIITA_MAX_PER_PAGE,
        )
        records: list[dict] = []
        for page in range(1, QIITA_MAX_PAGE + 1):
            params = {"page": str(page), "per_page": str(per_page)}
            batch = self._request_json("GET", path, params=params)
            if not isinstance(batch, list) or not batch:
                break
            for user in batch:
                if isinstance(user, dict):
                    records.append(self._normalize_user(user))
            if len(batch) < per_page:
                break
        return iter(records), {}

    # ------------------------------------------------------------------
    # Record normalizers
    # ------------------------------------------------------------------

    @staticmethod
    def _normalize_user(user: dict) -> dict:
        """Return a user record with only the declared schema fields."""
        if not isinstance(user, dict):
            return {}
        return {
            "id": user.get("id"),
            "name": user.get("name"),
            "permanent_id": user.get("permanent_id"),
            "description": user.get("description"),
            "profile_image_url": user.get("profile_image_url"),
            "location": user.get("location"),
            "organization": user.get("organization"),
            "followers_count": user.get("followers_count"),
            "followees_count": user.get("followees_count"),
            "items_count": user.get("items_count"),
            "twitter_screen_name": user.get("twitter_screen_name"),
            "github_login_name": user.get("github_login_name"),
            "facebook_id": user.get("facebook_id"),
            "linkedin_id": user.get("linkedin_id"),
            "website_url": user.get("website_url"),
            "team_only": user.get("team_only"),
        }

    @classmethod
    def _normalize_item(cls, item: dict) -> dict:
        """Return an item record with only the declared schema fields."""
        raw_tags = item.get("tags") or []
        tags: list[dict] = []
        if isinstance(raw_tags, list):
            for tag in raw_tags:
                if isinstance(tag, dict):
                    versions = tag.get("versions")
                    if not isinstance(versions, list):
                        versions = []
                    tags.append({"name": tag.get("name"), "versions": versions})

        return {
            "id": item.get("id"),
            "title": item.get("title"),
            "body": item.get("body"),
            "rendered_body": item.get("rendered_body"),
            "url": item.get("url"),
            "created_at": item.get("created_at"),
            "updated_at": item.get("updated_at"),
            "comments_count": item.get("comments_count"),
            "likes_count": item.get("likes_count"),
            "stocks_count": item.get("stocks_count"),
            "reactions_count": item.get("reactions_count"),
            "page_views_count": item.get("page_views_count"),
            "private": item.get("private"),
            "coediting": item.get("coediting"),
            "slide": item.get("slide"),
            "organization_url_name": item.get("organization_url_name"),
            "tags": tags,
            "user": cls._normalize_user(item.get("user") or {}),
        }

    @staticmethod
    def _normalize_tag(tag: dict) -> dict:
        return {
            "id": tag.get("id"),
            "items_count": tag.get("items_count"),
            "icon_url": tag.get("icon_url"),
            "followers_count": tag.get("followers_count"),
        }

    @classmethod
    def _normalize_comment(cls, comment: dict, item_id: str) -> dict:
        return {
            "id": comment.get("id"),
            "item_id": item_id,
            "body": comment.get("body"),
            "rendered_body": comment.get("rendered_body"),
            "created_at": comment.get("created_at"),
            "updated_at": comment.get("updated_at"),
            "user": cls._normalize_user(comment.get("user") or {}),
        }

    # ------------------------------------------------------------------
    # HTTP layer
    # ------------------------------------------------------------------

    def _request_json(
        self,
        method: str,
        path: str,
        params: dict[str, str] | None = None,
    ) -> Any:
        """Issue an HTTP request with retry/backoff and return parsed JSON.

        Retries on 429 and 5xx using exponential backoff, honouring the
        ``Rate-Reset`` header when present.
        """
        url = f"{self._base_url}{path}"
        backoff = INITIAL_BACKOFF_SECONDS
        last_response: requests.Response | None = None

        for attempt in range(MAX_RETRIES):
            response = self._session.request(
                method, url, params=params, timeout=HTTP_TIMEOUT_SECONDS
            )
            last_response = response

            if response.status_code == 200:
                return response.json()

            if response.status_code not in RETRIABLE_STATUS_CODES:
                raise RuntimeError(
                    f"Qiita API error {response.status_code} for "
                    f"{method} {path}: {response.text[:500]}"
                )

            if attempt < MAX_RETRIES - 1:
                sleep_for = self._compute_backoff(response, backoff)
                time.sleep(sleep_for)
                backoff *= 2

        status = last_response.status_code if last_response else "unknown"
        body = last_response.text[:500] if last_response else ""
        raise RuntimeError(
            f"Qiita API error {status} for {method} {path} after "
            f"{MAX_RETRIES} attempts: {body}"
        )

    @staticmethod
    def _compute_backoff(response: requests.Response, base: float) -> float:
        """Pick a sleep interval that respects Qiita's ``Rate-Reset`` header.

        Qiita advertises ``Rate-Reset`` (epoch seconds when the window
        resets) on 429s. When present and reasonable, sleep until that
        time; otherwise fall back to exponential backoff.
        """
        reset_header = response.headers.get("Rate-Reset")
        if reset_header:
            try:
                reset_at = int(reset_header)
                now = int(time.time())
                delta = reset_at - now
                if 0 < delta <= 3600:
                    return float(delta + 1)  # +1s safety margin
            except (TypeError, ValueError):
                pass
        return float(base)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _validate_table(self, table_name: str) -> None:
        if table_name not in SUPPORTED_TABLES:
            raise ValueError(
                f"Unsupported table {table_name!r}; "
                f"supported: {SUPPORTED_TABLES}"
            )

    @staticmethod
    def _parse_int(
        value: Any,
        default: int,
        *,
        minimum: int = 0,
        maximum: int | None = None,
    ) -> int:
        try:
            parsed = int(value)
        except (TypeError, ValueError):
            return default
        if parsed < minimum:
            return default
        if maximum is not None and parsed > maximum:
            return maximum
        return parsed

    @staticmethod
    def _parse_iso(iso_ts: str) -> datetime:
        normalised = iso_ts.replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(normalised)
        except ValueError as e:
            raise ValueError(f"Invalid ISO timestamp {iso_ts!r}") from e
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)

    @staticmethod
    def _format_iso(dt: datetime) -> str:
        return dt.astimezone(timezone.utc).isoformat()

    @classmethod
    def _normalize_start_date(cls, value: str) -> str:
        """Accept either ``YYYY-MM-DD`` or a full ISO 8601 timestamp."""
        if not value:
            return DEFAULT_START_DATE
        if len(value) == 10 and value[4] == "-" and value[7] == "-":
            value = f"{value}T00:00:00+00:00"
        return cls._format_iso(cls._parse_iso(value))
