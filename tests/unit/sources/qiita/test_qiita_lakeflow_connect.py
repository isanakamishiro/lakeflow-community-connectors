"""Tests for the Qiita LakeflowConnect connector.

Runs against the in-process source simulator described by
``source_simulator/specs/qiita/``. The simulator serves five endpoints:

  * ``GET /api/v2/items`` — articles (CDC by ``updated_at``).
  * ``GET /api/v2/items/{item_id}/comments`` — per-article comments.
  * ``GET /api/v2/users`` — user profiles (snapshot).
  * ``GET /api/v2/tags`` — technology tags (snapshot).
  * ``GET /api/v2/authenticated_user/stocks`` — token-owner's bookmarks.

Stand-in credentials below are values of the right shape; the simulator
never validates them.
"""

from databricks.labs.community_connector.sources.qiita.qiita import (
    QiitaLakeflowConnect,
)
from tests.unit.sources.test_partition_suite import (
    SupportsPartitionedStreamTests,
)
from tests.unit.sources.test_suite import LakeflowConnectTests


class TestQiitaConnector(LakeflowConnectTests, SupportsPartitionedStreamTests):
    connector_class = QiitaLakeflowConnect
    simulator_source = "qiita"
    sample_records = 50

    # Stand-in credentials — simulator does not validate them.
    replay_config = {
        "access_token": "0" * 40,
    }

    # The ``comments`` table has no top-level listing in the Qiita API;
    # the connector requires ``item_id`` in ``table_options`` to target a
    # single article. Point at an item that exists in the items corpus so
    # the simulator's ``/items/{item_id}/comments`` handler resolves.
    table_configs = {
        "comments": {"item_id": "quebec-4-pk0"},
    }
