"""Verify DB <-> storage integrity (audit D-2). Read-only; never mutates.

Checks:
  - every Document's original object exists in storage
  - every DocumentPage's image object exists
  - stored original bytes still hash to the recorded SHA-256
    (catches corrupted/partial restores)
  - storage keys no DB row references (orphans)
  - audit log hash-chain intact (tamper evidence)

Exit code 0 = intact, 1 = violations found.

Usage: python scripts/ops/verify_integrity.py [--json] [--quiet]
Run from the repo root.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.db.session import SessionLocal  # noqa: E402
from app.services.audit.service import verify_chain  # noqa: E402
from app.services.storage import get_storage  # noqa: E402
from app.services.storage.integrity import verify_integrity  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="machine-readable report")
    parser.add_argument("--quiet", action="store_true", help="only report violations")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        report = verify_integrity(db, get_storage())
        chain = verify_chain(db)
    finally:
        db.close()

    payload = report.to_dict()
    payload["audit_chain"] = chain

    if args.json:
        print(json.dumps(payload, indent=2))
    elif not args.quiet:
        print(f"documents checked:        {payload['documents_checked']}")
        print(f"pages checked:            {payload['pages_checked']}")
        print(f"missing originals:        {len(payload['missing_originals'])}")
        print(f"missing page images:      {len(payload['missing_page_images'])}")
        print(f"sha256 mismatches:        {len(payload['sha_mismatches'])}")
        print(f"orphaned storage keys:    {len(payload['orphaned_keys'])}")
        print(f"audit chain intact:       {chain['intact']} ({chain['entries']} entries)")
        for item in payload["missing_originals"]:
            print(f"  MISSING original: {item['document_id']} -> {item['storage_key']}")
        for item in payload["missing_page_images"]:
            print(f"  MISSING page image: doc={item['document_id']} p{item['page_number']} -> {item['image_key']}")
        for item in payload["sha_mismatches"]:
            stored = item["stored_sha256"][:12]
            actual = item["actual_sha256"][:12]
            print(f"  SHA MISMATCH: {item['document_id']} stored={stored} actual={actual}")
        for key in payload["orphaned_keys"][:20]:
            print(f"  ORPHAN key: {key}")
        print(payload["note"])

    ok = report.ok and chain["intact"]
    if not ok and args.json:
        pass  # json consumers read the ok field
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
