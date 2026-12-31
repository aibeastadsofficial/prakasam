"""Standalone CLI worker for long-running Prakasam business data collection.

Run this locally, in GitHub Actions, or on a cron host against the shared Supabase DATABASE_URL
so long-running data collection stays outside Vercel serverless request handlers.
"""

import argparse
import os
import sys
import time

from dotenv import load_dotenv

load_dotenv()

from collector import fetch_google_places_for_query, fetch_osm_for_location
from database import (
    create_collection_run,
    get_connection,
    get_setting,
    init_db,
    update_collection_run,
    upsert_business,
)
from prakasam_locations import BUSINESS_CATEGORIES, PRAKASAM_LOCATIONS


def run_osm(scope: str, town: str) -> None:
    if town:
        targets = [loc for loc in PRAKASAM_LOCATIONS if loc["town"].lower() == town.lower()]
        if not targets:
            raise ValueError(f"Unknown town/mandal: {town}")
    elif scope == "ongole":
        targets = [loc for loc in PRAKASAM_LOCATIONS if loc["town"] == "Ongole"]
    elif scope == "priority1":
        targets = [loc for loc in PRAKASAM_LOCATIONS if loc["priority"] == 1]
    elif scope == "priority1_2":
        targets = [loc for loc in PRAKASAM_LOCATIONS if loc["priority"] <= 2]
    else:
        targets = list(PRAKASAM_LOCATIONS)

    run_id = create_collection_run("OpenStreetMap (CLI Worker)", town or scope)
    fetched = inserted = updated = duplicates = 0
    try:
        for idx, loc in enumerate(targets, start=1):
            print(f"[{idx}/{len(targets)}] Fetching OSM data for {loc['town']}...")
            records = fetch_osm_for_location(loc)
            with get_connection() as conn:
                for rec in records:
                    res = upsert_business(rec, conn=conn)
                    if res == "inserted":
                        inserted += 1
                    elif res == "updated":
                        updated += 1
                    else:
                        duplicates += 1
                conn.commit()
            fetched += len(records)
            update_collection_run(run_id, "running", fetched, inserted, updated, duplicates)
            print(f"  -> fetched={len(records)}, total inserted={inserted}, duplicates={duplicates}")
            if idx < len(targets):
                time.sleep(1.5)
        msg = f"Completed: {inserted} inserted, {updated} updated, {duplicates} duplicates."
        update_collection_run(run_id, "completed", fetched, inserted, updated, duplicates, msg)
        print(msg)
    except Exception as exc:
        update_collection_run(run_id, "error", fetched, inserted, updated, duplicates, str(exc))
        raise


def run_google(town: str, category: str) -> None:
    api_key = os.environ.get("GOOGLE_PLACES_API_KEY") or get_setting("google_places_api_key")
    if not api_key:
        raise RuntimeError("GOOGLE_PLACES_API_KEY not found in environment or settings table.")

    loc = next((l for l in PRAKASAM_LOCATIONS if l["town"].lower() == town.lower()), None)
    if not loc:
        loc = {"town": town, "mandal": town}

    categories = BUSINESS_CATEGORIES[:10] if category == "all" else [category]
    run_id = create_collection_run("Google Places API (CLI Worker)", f"{loc['town']} ({category})")
    fetched = inserted = updated = duplicates = 0
    try:
        for idx, cat in enumerate(categories, start=1):
            query_text = f"{cat} in {loc['town']}, Prakasam District, Andhra Pradesh, India"
            print(f"[{idx}/{len(categories)}] Fetching Google Places: {query_text}")
            records = fetch_google_places_for_query(api_key, query_text, loc["town"], loc["mandal"], cat)
            with get_connection() as conn:
                for rec in records:
                    res = upsert_business(rec, conn=conn)
                    if res == "inserted":
                        inserted += 1
                    elif res == "updated":
                        updated += 1
                    else:
                        duplicates += 1
                conn.commit()
            fetched += len(records)
            update_collection_run(run_id, "running", fetched, inserted, updated, duplicates)
            time.sleep(0.5)
        msg = f"Completed: {inserted} inserted, {updated} updated, {duplicates} duplicates."
        update_collection_run(run_id, "completed", fetched, inserted, updated, duplicates, msg)
        print(msg)
    except Exception as exc:
        update_collection_run(run_id, "error", fetched, inserted, updated, duplicates, str(exc))
        raise


def main():
    parser = argparse.ArgumentParser(description="Prakasam Business Directory background data collector")
    parser.add_argument("--source", choices=["osm", "google"], default="osm")
    parser.add_argument("--scope", choices=["ongole", "priority1", "priority1_2", "all"], default="priority1")
    parser.add_argument("--town", default="", help="Specific town/mandal name")
    parser.add_argument("--category", default="all", help="Google Places category or 'all'")
    args = parser.parse_args()

    init_db()
    if args.source == "osm":
        run_osm(args.scope, args.town)
    else:
        run_google(args.town or "Ongole", args.category)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
