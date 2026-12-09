from __future__ import annotations

import pytest

from agentledger.canonical import canonical_json, digest


def test_key_order_does_not_change_the_digest() -> None:
    assert digest({"a": 1, "b": 2}) == digest({"b": 2, "a": 1})


def test_canonical_json_is_compact_and_sorted() -> None:
    assert canonical_json({"b": 1, "a": 2}) == '{"a":2,"b":1}'


def test_non_finite_floats_are_rejected() -> None:
    with pytest.raises(ValueError):
        digest({"x": float("nan")})


def test_unicode_is_not_escaped() -> None:
    assert canonical_json({"k": "值"}) == '{"k":"值"}'
