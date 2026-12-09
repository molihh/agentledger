from __future__ import annotations

from pathlib import Path

import pytest

from agentledger.errors import BLOB_MISSING, LedgerError
from agentledger.store import BlobStore


def test_put_is_content_addressed_and_deduplicated(tmp_path: Path) -> None:
    store = BlobStore(tmp_path)
    first = store.put(b"same")
    second = store.put(b"same")
    assert first == second
    assert len(list(tmp_path.rglob("*"))) == 2  # the shard directory and the blob


def test_round_trip(tmp_path: Path) -> None:
    store = BlobStore(tmp_path)
    assert store.get(store.put(b"payload")) == b"payload"


def test_missing_blob_raises(tmp_path: Path) -> None:
    with pytest.raises(LedgerError) as excinfo:
        BlobStore(tmp_path).get("0" * 64)
    assert excinfo.value.code == BLOB_MISSING
