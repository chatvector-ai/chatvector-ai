#!/usr/bin/env python3
"""Export ingested chunk text for conv-robust corpus files (optional scoring aid)."""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
from pathlib import Path

CORPUS_FILES = frozenset(
    {
        "product-alpha.txt",
        "product-beta.txt",
        "product-gamma.txt",
        "policy-harbor.txt",
        "policy-keel.txt",
        "service-north.txt",
        "service-south.txt",
        "catalog-glossary.txt",
    }
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent / "data",
    )
    parser.add_argument(
        "--container",
        default=os.environ.get("PHASE6_CONV_DB_CONTAINER", "chatvector-ai-db-1"),
    )
    args = parser.parse_args()
    args.root.mkdir(parents=True, exist_ok=True)
    sql = (
        "select d.file_name, c.chunk_index, c.chunk_text "
        "from document_chunks c join documents d on d.id = c.document_id "
        "order by 1, 2;"
    )
    cmd = [
        "docker",
        "exec",
        args.container,
        "sh",
        "-c",
        f'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" --csv -c "{sql}"',
    ]
    raw = subprocess.check_output(cmd, text=True)
    csv_path = args.root / "chunks.csv"
    csv_path.write_text(raw, encoding="utf-8")
    rows = list(csv.DictReader(csv_path.open(encoding="utf-8")))
    filtered = [r for r in rows if r.get("file_name") in CORPUS_FILES]
    json_path = args.root / "chunks.json"
    json_path.write_text(
        json.dumps(
            [
                {
                    "file": r["file_name"],
                    "index": int(r["chunk_index"]),
                    "text": r["chunk_text"],
                }
                for r in filtered
            ],
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"wrote {csv_path} ({len(rows)} rows, {len(filtered)} conv corpus)")


if __name__ == "__main__":
    main()