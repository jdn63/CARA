#!/usr/bin/env python
"""
Write a new dated snapshot for one or more yearly data sources.

Usage (from the project root):

    # Pull fresh data from the publisher, then freeze it into a snapshot:
    python scripts/refresh_snapshot.py svi --fetch --version "SVI 2024"

    # Freeze what is already in the database cache (no download):
    python scripts/refresh_snapshot.py all

    # List the snapshot sources and the files currently in use:
    python scripts/refresh_snapshot.py --list

What it does
------------
1. With --fetch, it runs the source's existing refresh function (the
   same code the scheduler used to run), which downloads the data and
   writes it to the database cache.
2. It reads that data back from the database cache and writes it to
   data/snapshots/<source>/<today>.json together with the publisher,
   dataset version, source link and download date.

The app always reads the newest dated file, so after this script runs
the new numbers are live on the next app restart. Check the change
with scripts/score_from_snapshots.py before and after, and commit the
new file. Old snapshot files are kept so past scores can be
reproduced. See docs/DATA_SNAPSHOTS.md for the full yearly routine.
"""

import argparse
import importlib
import json
import logging
import os
import pickle
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
logger = logging.getLogger("refresh_snapshot")


def _json_safe(value):
    """Fail loudly on anything that will not survive a JSON round trip."""
    return json.loads(json.dumps(value, default=_reject))


def _reject(obj):
    if isinstance(obj, datetime):
        return obj.isoformat()
    raise TypeError(f"Value of type {type(obj).__name__} cannot be stored in a snapshot")


def export_per_county(db, source_id):
    from sqlalchemy import text
    rows = db.session.execute(text(
        "SELECT county_name, data FROM data_source_cache "
        "WHERE source_type = :st AND is_valid AND county_name IS NOT NULL "
        "ORDER BY county_name, fetched_at DESC"
    ), {"st": source_id}).fetchall()
    records = {}
    for county, data in rows:
        # First row per county is the newest, matching get_cached_data().
        if county not in records:
            records[county] = _json_safe(data)
    return records


def export_kv(db, prefixes):
    from sqlalchemy import text
    now = datetime.utcnow()
    records = {}
    for p in prefixes:
        rows = db.session.execute(text(
            "SELECT cache_key, value, expires_at FROM persistent_kv_cache "
            "WHERE cache_key LIKE :p ORDER BY cache_key"
        ), {"p": p.replace("_", "\\_") + "%"}).fetchall()
        for key, value, expires_at in rows:
            if expires_at is not None and now > expires_at:
                logger.warning("Skipping expired cache entry %s", key)
                continue
            records[key] = _json_safe(pickle.loads(value))
    return records


def write_snapshot(source_id, records, version=None, note=None, date=None):
    from utils.snapshots import SNAPSHOT_SOURCES, source_dir
    from utils.source_registry import CANONICAL_SOURCES
    spec = SNAPSHOT_SOURCES[source_id]
    date = date or datetime.now().strftime("%Y-%m-%d")
    meta = {
        "source_id": source_id,
        "display_name": CANONICAL_SOURCES[source_id].display_name,
        "publisher": spec["publisher"],
        "dataset_version": version or spec["dataset_version"],
        "source_url": spec["source_url"],
        "release_cadence": spec["release_cadence"],
        "downloaded": date,
        "exported_from": "CARA database cache via scripts/refresh_snapshot.py",
        "refresh_function": f"{CANONICAL_SOURCES[source_id].module}."
                            f"{CANONICAL_SOURCES[source_id].function}",
        "record_count": len(records),
    }
    if note:
        meta["note"] = note
    os.makedirs(source_dir(source_id), exist_ok=True)
    path = os.path.join(source_dir(source_id), f"{date}.json")
    with open(path, "w") as f:
        json.dump({"meta": meta, "kind": spec["kind"], "records": records},
                  f, indent=1, sort_keys=True)
        f.write("\n")
    return path


def main():
    from utils.snapshots import SNAPSHOT_SOURCES, inventory

    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sources", nargs="*", help="source ids, or 'all'")
    ap.add_argument("--fetch", action="store_true",
                    help="download fresh data from the publisher first")
    ap.add_argument("--version", help="dataset version label, e.g. 'SVI 2024'")
    ap.add_argument("--note", help="free-text note stored in the file")
    ap.add_argument("--list", action="store_true", help="list snapshot sources")
    args = ap.parse_args()

    if args.list:
        for sid, meta in inventory().items():
            print(f"{sid:16s} {meta.get('downloaded', 'MISSING'):10s} "
                  f"{meta.get('dataset_version', '')}  ({meta.get('file')})")
        return 0

    sources = list(SNAPSHOT_SOURCES) if args.sources in (["all"], []) else args.sources
    unknown = [s for s in sources if s not in SNAPSHOT_SOURCES]
    if unknown:
        print(f"Unknown snapshot source(s): {', '.join(unknown)}")
        print(f"Known: {', '.join(SNAPSHOT_SOURCES)}")
        return 2
    if args.version and len(sources) != 1:
        print("--version applies to a single source; name one source.")
        return 2

    # The DB export must see the database, not the snapshot layer.
    os.environ["CARA_DISABLE_SNAPSHOTS"] = "1"
    from main import app
    from core import db
    from utils.source_registry import CANONICAL_SOURCES

    with app.app_context():
        for sid in sources:
            spec = SNAPSHOT_SOURCES[sid]
            if args.fetch:
                cs = CANONICAL_SOURCES[sid]
                fn = getattr(importlib.import_module(cs.module), cs.function)
                print(f"{sid}: downloading via {cs.module}.{cs.function} ...")
                summary = fn()
                print(f"{sid}: refresh summary: {summary}")
            if spec["kind"] == "per_county":
                records = export_per_county(db, sid)
            else:
                records = export_kv(db, spec["prefixes"])
            if not records:
                print(f"{sid}: NOTHING in the database cache; no snapshot written.")
                continue
            path = write_snapshot(sid, records, version=args.version, note=args.note)
            print(f"{sid}: wrote {len(records)} records to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
