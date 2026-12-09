"""Canonical serialisation and content addressing.

Every digest in AgentLedger is taken over this canonical form, so the same logical
value hashes identically on every platform and in every Python version.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical_json(value: Any) -> str:
    """Serialise ``value`` to the one byte sequence AgentLedger hashes and stores."""
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def canonical_bytes(value: Any) -> bytes:
    return canonical_json(value).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest(value: Any) -> str:
    """SHA-256 of the canonical JSON encoding of ``value``."""
    return sha256_hex(canonical_bytes(value))
