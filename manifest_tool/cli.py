'''Command-line interface for building and verifying manifests.'''

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import ManifestError, build_manifest, verify_manifest


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog='manifest')
    sub = parser.add_subparsers(dest='command', required=True)

    build = sub.add_parser('build', help='hash a directory and write a manifest')
    build.add_argument('root', type=Path)
    build.add_argument('--out', type=Path, required=True)
    build.add_argument('--db', type=Path, default=None)
    build.set_defaults(handler=_build)

    verify = sub.add_parser('verify', help='compare a manifest with a directory')
    verify.add_argument('root', type=Path)
    verify.add_argument('manifest', type=Path)
    verify.add_argument('--db', type=Path, default=None)
    verify.set_defaults(handler=_verify)
    return parser


def _build(args: argparse.Namespace) -> int:
    entries = build_manifest(args.root, args.out, args.db)
    print(f'wrote {len(entries)} entries to {args.out}')
    return 0


def _verify(args: argparse.Namespace) -> int:
    result = verify_manifest(args.root, args.manifest, args.db)
    if result.ok:
        print('manifest ok')
        return 0
    for label, values in (
        ('missing', result.missing),
        ('changed', result.changed),
        ('extra', result.extra),
    ):
        for value in values:
            print(f'{label}: {value}')
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        return int(args.handler(args))
    except ManifestError as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 2
