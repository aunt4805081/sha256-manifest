'''Core manifest scanning, serialization, and SQLite storage.'''

from __future__ import annotations

import hashlib
import os
import sqlite3
from pathlib import Path
from typing import Iterable, NamedTuple

CHUNK_SIZE = 1024 * 1024
SKIP_DIRS = {'__pycache__', '.git', '.hg', '.svn'}
SKIP_SUFFIXES = {'.tmp', '.part', '.swp', '.lock'}


class ManifestError(RuntimeError):
    '''Raised when a manifest or input directory cannot be processed.'''


class Entry(NamedTuple):
    path: str
    digest: str
    size: int


class Verification(NamedTuple):
    ok: bool
    missing: tuple[str, ...]
    changed: tuple[str, ...]
    extra: tuple[str, ...]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open('rb') as handle:
            for block in iter(lambda: handle.read(CHUNK_SIZE), b''):
                digest.update(block)
    except OSError as exc:
        raise ManifestError(f'cannot read {path}: {exc}') from exc
    return digest.hexdigest()


def _skip_file(name: str) -> bool:
    return name.startswith('.') or Path(name).suffix.lower() in SKIP_SUFFIXES


def scan_directory(root: Path, excluded: Iterable[str] = ()) -> list[Entry]:
    root = Path(root)
    if not root.is_dir():
        raise ManifestError(f'not a directory: {root}')
    blocked = {item.replace(os.sep, '/') for item in excluded}
    entries: list[Entry] = []
    for current, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            name for name in dirnames
            if name not in SKIP_DIRS and not name.startswith('.')
        )
        base = Path(current)
        for name in sorted(filenames):
            if _skip_file(name):
                continue
            full = base / name
            if full.is_symlink() or not full.is_file():
                continue
            relative = full.relative_to(root).as_posix()
            if relative in blocked:
                continue
            size = full.stat().st_size
            entries.append(Entry(relative, sha256_file(full), size))
    return entries


def write_manifest(entries: Iterable[Entry], out_path: Path) -> None:
    out_path = Path(out_path)
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open('w', encoding='utf-8', newline='\n') as handle:
            for entry in sorted(entries, key=lambda item: item.path):
                handle.write(f'{entry.digest}  {entry.path}\n')
    except OSError as exc:
        raise ManifestError(f'cannot write manifest: {exc}') from exc


def read_manifest(manifest_path: Path) -> list[Entry]:
    manifest_path = Path(manifest_path)
    try:
        lines = manifest_path.read_text(encoding='utf-8').splitlines()
    except OSError as exc:
        raise ManifestError(f'cannot read manifest: {exc}') from exc
    entries: list[Entry] = []
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            raise ManifestError(f'line {number}: expected digest and path')
        digest, relative = parts[0].lower(), parts[1]
        if len(digest) != 64 or any(ch not in '0123456789abcdef' for ch in digest):
            raise ManifestError(f'line {number}: invalid sha256 digest')
        entries.append(Entry(relative, digest, 0))
    return entries


class ManifestStore:
    '''SQLite-backed index of the most recent manifest entries.'''

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self.db_path)
        self._connection.execute(
            'CREATE TABLE IF NOT EXISTS files ('
            'path TEXT PRIMARY KEY, digest TEXT NOT NULL, '
            'size INTEGER NOT NULL, checked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)'
        )
        self._connection.commit()

    def replace(self, entries: Iterable[Entry]) -> None:
        rows = [(item.path, item.digest, item.size) for item in entries]
        with self._connection:
            self._connection.execute('DELETE FROM files')
            self._connection.executemany(
                'INSERT INTO files(path, digest, size) VALUES (?, ?, ?)', rows
            )

    def entries(self) -> list[Entry]:
        cursor = self._connection.execute(
            'SELECT path, digest, size FROM files ORDER BY path'
        )
        return [Entry(*row) for row in cursor.fetchall()]

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> 'ManifestStore':
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()


def _relative_exclusions(root: Path, paths: Iterable[Path | None]) -> set[str]:
    root = Path(root).resolve()
    blocked: set[str] = set()
    for path in paths:
        if path is None:
            continue
        try:
            blocked.add(Path(path).resolve().relative_to(root).as_posix())
        except ValueError:
            continue
    return blocked


def build_manifest(root: Path, out_path: Path, db_path: Path | None = None) -> list[Entry]:
    excluded = _relative_exclusions(root, [out_path, db_path])
    entries = scan_directory(root, excluded)
    write_manifest(entries, out_path)
    if db_path is not None:
        with ManifestStore(db_path) as store:
            store.replace(entries)
    return entries


def verify_manifest(
    root: Path, manifest_path: Path, db_path: Path | None = None
) -> Verification:
    expected = read_manifest(manifest_path)
    excluded = _relative_exclusions(root, [manifest_path, db_path])
    actual = {item.path: item for item in scan_directory(root, excluded)}
    expected_map = {item.path: item for item in expected}
    missing = tuple(sorted(path for path in expected_map if path not in actual))
    changed = tuple(sorted(
        path for path in expected_map
        if path in actual and expected_map[path].digest != actual[path].digest
    ))
    extra = tuple(sorted(path for path in actual if path not in expected_map))
    if db_path is not None:
        with ManifestStore(db_path) as store:
            store.replace(actual.values())
    return Verification(
        not missing and not changed and not extra, missing, changed, extra
    )
