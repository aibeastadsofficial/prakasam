"""Migrate all existing local SQLite records (or JSON backup) into Supabase PostgreSQL."""

import json
import os
import sqlite3
import sys

from dotenv import load_dotenv

load_dotenv()

from database import get_connection, get_dashboard_stats, init_db, upsert_business

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SQLITE_PATH = os.path.join(BASE_DIR, "prakasam_directory.db")
BACKUP_JSON_PATH = os.path.join(BASE_DIR, "backups", "prakasam_businesses_backup.json")


def load_source_records():
    if os.path.exists(SQLITE_PATH):
        print(f"Reading records from local SQLite: {SQLITE_PATH}")
        conn = sqlite3.connect(SQLITE_PATH)
        conn.row_factory = sqlite3.Row
        rows = [dict(r) for r in conn.execute("SELECT * FROM businesses ORDER BY id ASC").fetchall()]
        conn.close()
        return rows
    if os.path.exists(BACKUP_JSON_PATH):
        print(f"Reading records from backup JSON: {BACKUP_JSON_PATH}")
        with open(BACKUP_JSON_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    raise FileNotFoundError(
        "Neither prakasam_directory.db nor backups/prakasam_businesses_backup.json was found."
    )


def main():
    records = load_source_records()
    print(f"Found {len(records)} source business records to migrate.")

    print("Applying Supabase PostgreSQL schema and RLS policies...")
    init_db()

    inserted = 0
    updated = 0
    duplicates = 0

    with get_connection() as pg_conn:
        for idx, rec in enumerate(records, start=1):
            res = upsert_business(rec, conn=pg_conn)
            if res == "inserted":
                inserted += 1
            elif res == "updated":
                updated += 1
            else:
                duplicates += 1
            if idx % 50 == 0:
                pg_conn.commit()
                print(f"Processed {idx}/{len(records)} records...")
        pg_conn.commit()

    stats = get_dashboard_stats()
    print("\nMigration completed!")
    print(f"  Inserted:   {inserted}")
    print(f"  Updated:    {updated}")
    print(f"  Duplicates: {duplicates}")
    print("\nVerified Cloud Database Counts:")
    print(f"  Total Businesses:               {stats['total_businesses']}")
    print(f"  Clothing & Textile Shops:       {stats['total_clothing_shops']}")
    print(f"  Gold & Jewellery Shops:         {stats['total_jewellery_shops']}")
    print(f"  Retail Shops:                   {stats['total_retail_shops']}")
    print(f"  Companies:                      {stats['total_companies']}")
    print(f"  With Websites:                  {stats['businesses_with_websites']}")
    print(f"  Without Confirmed Websites:     {stats['businesses_without_confirmed_websites']}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
