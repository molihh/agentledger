"""Content-addressed blob storage."""

from __future__ import annotations

from pathlib import Path

from .canonical import sha256_hex
from .errors import BLOB_MISSING, LedgerError


class BlobStore:
    """Stores bytes under their own SHA-256, so identical content is written once."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def _path(self, sha: str) -> Path:
        return self.root / sha[:2] / sha

    def put(self, data: bytes) -> str:
        sha = sha256_hex(data)
        path = self._path(sha)
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        return sha

    def get(self, sha: str) -> bytes:
        path = self._path(sha)
        if not path.is_file():
            raise LedgerError(BLOB_MISSING, sha)
        return path.read_bytes()

    def has(self, sha: str) -> bool:
        return self._path(sha).is_file()
