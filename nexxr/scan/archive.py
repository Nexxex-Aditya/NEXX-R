"""Safe intake of an uploaded ZIP build.

Validates and extracts opaque archive bytes inside a restricted boundary (spec §06):
reject absolute/parent paths, symlinks, nested archives, duplicate/case-colliding names,
and files or totals over the configured limits; guard against zip-slip on extraction.
The build digest is the SHA-256 of the exact uploaded bytes — the immutable build identity.
"""

from __future__ import annotations

import hashlib
import io
import os
import zipfile
from dataclasses import dataclass

_S_IFLNK = 0o120000
_NESTED = (".zip", ".tar", ".gz", ".tgz", ".tar.gz", ".rar", ".7z")


@dataclass
class Limits:
    max_files: int = 5000
    max_file_bytes: int = 150 * 1024 * 1024
    max_total_bytes: int = 150 * 1024 * 1024
    max_zip_bytes: int = 25 * 1024 * 1024   # compressed ceiling


class ArchiveError(ValueError):
    """The archive violated an intake rule; reject it."""


def digest_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _unsafe_path(name: str) -> bool:
    n = name.replace("\\", "/")
    if n.startswith("/") or ".." in n.split("/"):
        return True
    return len(name) > 1 and name[1] == ":"   # drive-letter absolute (Windows)


def safe_extract(zip_bytes: bytes, dest: str, limits: Limits | None = None) -> dict:
    """Validate and extract into ``dest``. Returns {digest, files}. Raises ArchiveError."""
    limits = limits or Limits()
    if len(zip_bytes) > limits.max_zip_bytes:
        raise ArchiveError("archive exceeds the compressed size limit")
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        raise ArchiveError("not a valid ZIP archive") from exc

    members = [i for i in zf.infolist() if not i.filename.endswith("/")]
    if len(members) > limits.max_files:
        raise ArchiveError("archive has too many files")

    seen: set[str] = set()
    total = 0
    for info in members:
        name = info.filename
        if _unsafe_path(name):
            raise ArchiveError(f"unsafe path in archive: {name}")
        if name.lower().endswith(_NESTED):
            raise ArchiveError(f"nested archive not allowed: {name}")
        key = name.lower()
        if key in seen:
            raise ArchiveError(f"duplicate or case-colliding name: {name}")
        seen.add(key)
        if (info.external_attr >> 16) & 0o170000 == _S_IFLNK:
            raise ArchiveError(f"symlink not allowed: {name}")
        if info.file_size > limits.max_file_bytes:
            raise ArchiveError(f"file exceeds the per-file size limit: {name}")
        total += info.file_size
        if total > limits.max_total_bytes:
            raise ArchiveError("expanded archive exceeds the total size limit")

    root = os.path.realpath(dest)
    os.makedirs(root, exist_ok=True)
    for info in members:
        target = os.path.realpath(os.path.join(root, info.filename))
        if target != root and not target.startswith(root + os.sep):
            raise ArchiveError(f"path escapes the extraction root: {info.filename}")
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with zf.open(info) as src, open(target, "wb") as out:
            out.write(src.read())

    return {"digest": digest_bytes(zip_bytes), "files": len(members)}
