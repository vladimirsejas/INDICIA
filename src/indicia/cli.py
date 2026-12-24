"""Command-line entry point for the local INDICIA application."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .acquisition import DownloadManager, DownloadRequest
from .catalog import default_catalog
from .data import audit_frame, read_dataset


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="indicia", description="Discover, acquire, and inspect research data.")
    commands = parser.add_subparsers(dest="command", required=True)

    download = commands.add_parser("download", help="Download one explicitly selected HTTP(S) resource.")
    download.add_argument("--source-id", required=True)
    download.add_argument("--url", required=True)
    download.add_argument("--output", required=True, type=Path)
    download.add_argument("--sha256")
    download.add_argument("--max-bytes", type=int, default=2_000_000_000)
    download.add_argument("--timeout", type=int, default=60)
    download.add_argument("--overwrite", action="store_true")

    catalog = commands.add_parser("catalog", help="List the curated source catalog.")
    catalog.add_argument("action", choices=["list"], nargs="?", default="list")
    catalog.add_argument("--json", action="store_true")

    inspect = commands.add_parser("inspect", help="Inspect a local CSV or Parquet dataset.")
    inspect.add_argument("path", type=Path)
    inspect.add_argument("--key", help="Optional comma-separated columns used to audit duplicate keys.")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)

    if args.command == "download":
        receipt = DownloadManager().download(
            DownloadRequest(
                source_id=args.source_id,
                url=args.url,
                destination=args.output,
                expected_sha256=args.sha256,
                max_bytes=args.max_bytes,
                timeout=args.timeout,
                overwrite=args.overwrite,
            )
        )
        print(json.dumps(receipt.to_dict(), ensure_ascii=False, indent=2))
        return 0

    if args.command == "catalog":
        records = [record.__dict__ for record in default_catalog()]
        if args.json:
            print(json.dumps(records, ensure_ascii=False, indent=2))
        else:
            for record in records:
                print(f"{record['institution']} | {record['dataset_id']} | {record['name']}")
                print(f"  {record['source_url']}")
        return 0

    if args.command == "inspect":
        frame = read_dataset(args.path)
        result = {
            "path": str(args.path.resolve()),
            "rows": int(len(frame)),
            "columns": [
                {"name": str(name), "dtype": str(dtype), "missing": int(frame[name].isna().sum())}
                for name, dtype in frame.dtypes.items()
            ],
        }
        if args.key:
            keys = [item.strip() for item in args.key.split(",") if item.strip()]
            result["key_audit"] = audit_frame(frame, key_columns=keys)
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        return 0

    return 2
