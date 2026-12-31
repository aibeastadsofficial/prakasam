"""SQLite database initialization, deduplication, querying, and analytics."""

import os
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from prakasam_locations import BUSINESS_CATEGORIES, COMPANY_CATEGORIES, PRAKASAM_LOCATIONS

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prakasam_directory.db")
NA = "Not Available"


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=20.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db() -> None:
    conn = get_connection()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS businesses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                business_name TEXT NOT NULL,
                owner_name TEXT NOT NULL DEFAULT 'Not Available',
                category TEXT NOT NULL,
                phone TEXT NOT NULL DEFAULT 'Not Available',
                whatsapp TEXT NOT NULL DEFAULT 'Not Available',
                email TEXT NOT NULL DEFAULT 'Not Available',
                address TEXT NOT NULL DEFAULT 'Not Available',
                town TEXT NOT NULL DEFAULT 'Not Available',
                mandal TEXT NOT NULL DEFAULT 'Not Available',
                pin_code TEXT NOT NULL DEFAULT 'Not Available',
                website_url TEXT NOT NULL DEFAULT 'Not Available',
                google_maps_link TEXT NOT NULL DEFAULT 'Not Available',
                social_media_links TEXT NOT NULL DEFAULT 'Not Available',
                rating TEXT NOT NULL DEFAULT 'Not Available',
                website_available TEXT NOT NULL DEFAULT 'Unknown',
                data_source TEXT NOT NULL DEFAULT 'Not Available',
                source_id TEXT,
                last_verified_date TEXT NOT NULL DEFAULT 'Not Available',
                latitude REAL,
                longitude REAL,
                normalized_key TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_businesses_name ON businesses(business_name);
            CREATE INDEX IF NOT EXISTS idx_businesses_category ON businesses(category);
            CREATE INDEX IF NOT EXISTS idx_businesses_town ON businesses(town);
            CREATE INDEX IF NOT EXISTS idx_businesses_mandal ON businesses(mandal);
            CREATE INDEX IF NOT EXISTS idx_businesses_website_avail ON businesses(website_available);
            CREATE UNIQUE INDEX IF NOT EXISTS idx_businesses_source_id ON businesses(source_id) WHERE source_id IS NOT NULL;
            CREATE INDEX IF NOT EXISTS idx_businesses_norm_key ON businesses(normalized_key);

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS collection_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT NOT NULL,
                scope TEXT NOT NULL,
                status TEXT NOT NULL,
                fetched_count INTEGER NOT NULL DEFAULT 0,
                inserted_count INTEGER NOT NULL DEFAULT 0,
                updated_count INTEGER NOT NULL DEFAULT 0,
                duplicate_count INTEGER NOT NULL DEFAULT 0,
                message TEXT,
                started_at TEXT NOT NULL,
                finished_at TEXT
            );
            """
        )
        conn.commit()
    finally:
        conn.close()


def clean_val(value: Any, default: str = NA) -> str:
    if value is None:
        return default
    text = str(value).strip()
    if not text or text.lower() in {"none", "null", "nan", "n/a", "na", "-"}:
        return default
    return text


def normalize_phone(phone: Any) -> str:
    val = clean_val(phone)
    if val == NA:
        return NA
    # Keep original readable formatting if multiple numbers separated by ; or /
    return re.sub(r"\s+", " ", val).strip()


def normalize_url(url: Any) -> str:
    val = clean_val(url)
    if val == NA:
        return NA
    if not re.match(r"^https?://", val, re.IGNORECASE):
        if "." in val and " " not in val:
            val = "https://" + val
        else:
            return NA
    return val


def normalize_website_available(val: Any, website_url: str) -> str:
    if website_url != NA:
        return "Yes"
    raw = clean_val(val, "Unknown").lower()
    if raw in {"yes", "true", "1", "y"}:
        return "Yes"
    if raw in {"no", "false", "0", "n"}:
        return "No"
    return "Unknown"


def normalize_category(cat: Any) -> str:
    val = clean_val(cat, "Other small and large businesses")
    for c in BUSINESS_CATEGORIES:
        if c.lower() == val.lower():
            return c
    return "Other small and large businesses"


def build_normalized_key(name: str, town: str) -> str:
    n = re.sub(r"[^a-z0-9]", "", name.lower())
    t = re.sub(r"[^a-z0-9]", "", ("" if town == NA else town).lower())
    return f"{n}::{t}"


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def today_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def upsert_business(record: Dict[str, Any], conn: Optional[sqlite3.Connection] = None) -> str:
    """Insert or merge a business record with deduplication. Returns 'inserted', 'updated', or 'duplicate'."""
    own_conn = conn is None
    if own_conn:
        conn = get_connection()

    try:
        name = clean_val(record.get("business_name"))
        if name == NA:
            return "duplicate"

        owner_name = clean_val(record.get("owner_name"))
        category = normalize_category(record.get("category"))
        phone = normalize_phone(record.get("phone"))
        whatsapp = normalize_phone(record.get("whatsapp"))
        email = clean_val(record.get("email"))
        address = clean_val(record.get("address"))
        town = clean_val(record.get("town"))
        mandal = clean_val(record.get("mandal"))
        pin_code = clean_val(record.get("pin_code"))
        website_url = normalize_url(record.get("website_url"))
        google_maps_link = normalize_url(record.get("google_maps_link"))
        social_media_links = clean_val(record.get("social_media_links"))
        rating = clean_val(record.get("rating"))
        website_available = normalize_website_available(record.get("website_available"), website_url)
        data_source = clean_val(record.get("data_source"), "Manual / Unknown")
        source_id = clean_val(record.get("source_id"), "") or None
        last_verified_date = clean_val(record.get("last_verified_date"), today_iso())
        latitude = record.get("latitude")
        longitude = record.get("longitude")
        norm_key = build_normalized_key(name, town)
        ts = now_iso()

        existing = None
        if source_id:
            existing = conn.execute("SELECT * FROM businesses WHERE source_id = ?", (source_id,)).fetchone()
        if existing is None:
            existing = conn.execute("SELECT * FROM businesses WHERE normalized_key = ?", (norm_key,)).fetchone()
        if existing is None and phone != NA:
            digits = re.sub(r"\D", "", phone)[-10:]
            if len(digits) >= 8:
                existing = conn.execute(
                    "SELECT * FROM businesses WHERE LOWER(business_name) = LOWER(?) AND phone LIKE ?",
                    (name, f"%{digits}%"),
                ).fetchone()

        if existing:
            # Merge any newly discovered non-NA fields without overwriting valid existing data
            updates = {}
            field_pairs = [
                ("owner_name", owner_name),
                ("phone", phone),
                ("whatsapp", whatsapp),
                ("email", email),
                ("address", address),
                ("town", town),
                ("mandal", mandal),
                ("pin_code", pin_code),
                ("website_url", website_url),
                ("google_maps_link", google_maps_link),
                ("social_media_links", social_media_links),
                ("rating", rating),
            ]
            for col, new_val in field_pairs:
                if existing[col] == NA and new_val != NA:
                    updates[col] = new_val

            if existing["website_available"] == "Unknown" and website_available != "Unknown":
                updates["website_available"] = website_available
            elif existing["website_url"] == NA and website_url != NA:
                updates["website_available"] = "Yes"

            if existing["latitude"] is None and latitude is not None:
                updates["latitude"] = latitude
            if existing["longitude"] is None and longitude is not None:
                updates["longitude"] = longitude
            if existing["category"] == "Other small and large businesses" and category != "Other small and large businesses":
                updates["category"] = category

            if updates:
                updates["last_verified_date"] = last_verified_date
                updates["updated_at"] = ts
                set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
                conn.execute(
                    f"UPDATE businesses SET {set_clause} WHERE id = ?",
                    list(updates.values()) + [existing["id"]],
                )
                if own_conn:
                    conn.commit()
                return "updated"
            return "duplicate"

        conn.execute(
            """
            INSERT INTO businesses (
                business_name, owner_name, category, phone, whatsapp, email,
                address, town, mandal, pin_code, website_url, google_maps_link,
                social_media_links, rating, website_available, data_source,
                source_id, last_verified_date, latitude, longitude, normalized_key,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                name, owner_name, category, phone, whatsapp, email,
                address, town, mandal, pin_code, website_url, google_maps_link,
                social_media_links, rating, website_available, data_source,
                source_id, last_verified_date, latitude, longitude, norm_key,
                ts, ts,
            ),
        )
        if own_conn:
            conn.commit()
        return "inserted"
    finally:
        if own_conn:
            conn.close()


def remove_duplicates() -> int:
    """Remove any duplicate businesses based on normalized_key, keeping the richest record."""
    conn = get_connection()
    try:
        rows = conn.execute("SELECT id, normalized_key, phone, website_url, address FROM businesses ORDER BY id ASC").fetchall()
        seen: Dict[str, int] = {}
        to_delete: List[int] = []
        for row in rows:
            key = row["normalized_key"]
            if not key:
                continue
            if key in seen:
                to_delete.append(row["id"])
            else:
                seen[key] = row["id"]
        if to_delete:
            placeholders = ",".join("?" for _ in to_delete)
            conn.execute(f"DELETE FROM businesses WHERE id IN ({placeholders})", to_delete)
            conn.commit()
        return len(to_delete)
    finally:
        conn.close()


def build_filter_where(filters: Dict[str, str]) -> Tuple[str, List[Any]]:
    clauses: List[str] = []
    params: List[Any] = []

    q = (filters.get("q") or "").strip()
    if q:
        like = f"%{q}%"
        clauses.append("(business_name LIKE ? OR address LIKE ? OR town LIKE ? OR mandal LIKE ? OR phone LIKE ?)")
        params.extend([like, like, like, like, like])

    category = (filters.get("category") or "").strip()
    if category and category != "all":
        clauses.append("category = ?")
        params.append(category)

    town = (filters.get("town") or "").strip()
    if town and town != "all":
        clauses.append("town = ?")
        params.append(town)

    mandal = (filters.get("mandal") or "").strip()
    if mandal and mandal != "all":
        clauses.append("mandal = ?")
        params.append(mandal)

    phone_avail = (filters.get("phone_available") or "").strip().lower()
    if phone_avail == "yes":
        clauses.append("phone != ?")
        params.append(NA)
    elif phone_avail == "no":
        clauses.append("phone = ?")
        params.append(NA)

    web_avail = (filters.get("website_available") or "").strip()
    if web_avail == "Yes":
        clauses.append("website_available = 'Yes'")
    elif web_avail == "No":
        clauses.append("website_available = 'No'")
    elif web_avail == "Unknown":
        clauses.append("website_available = 'Unknown'")
    elif web_avail == "without_confirmed":
        clauses.append("website_available != 'Yes'")

    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return where_sql, params


def query_businesses(filters: Dict[str, str], page: int = 1, per_page: int = 25) -> Dict[str, Any]:
    conn = get_connection()
    try:
        where_sql, params = build_filter_where(filters)
        total = conn.execute(f"SELECT COUNT(*) FROM businesses {where_sql}", params).fetchone()[0]

        if per_page <= 0:
            rows = conn.execute(
                f"SELECT * FROM businesses {where_sql} ORDER BY id DESC",
                params,
            ).fetchall()
            total_pages = 1
        else:
            total_pages = max(1, (total + per_page - 1) // per_page)
            page = max(1, min(page, total_pages))
            offset = (page - 1) * per_page
            rows = conn.execute(
                f"SELECT * FROM businesses {where_sql} ORDER BY id DESC LIMIT ? OFFSET ?",
                params + [per_page, offset],
            ).fetchall()

        return {
            "items": [dict(r) for r in rows],
            "total": total,
            "page": page,
            "per_page": per_page,
            "total_pages": total_pages,
        }
    finally:
        conn.close()


def get_business_by_id(business_id: int) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM businesses WHERE id = ?", (business_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_dashboard_stats() -> Dict[str, Any]:
    conn = get_connection()
    try:
        total = conn.execute("SELECT COUNT(*) FROM businesses").fetchone()[0]
        clothing = conn.execute(
            "SELECT COUNT(*) FROM businesses WHERE category = 'Clothing and textile shops'"
        ).fetchone()[0]
        jewellery = conn.execute(
            "SELECT COUNT(*) FROM businesses WHERE category = 'Gold and jewellery shops'"
        ).fetchone()[0]
        retail = conn.execute(
            "SELECT COUNT(*) FROM businesses WHERE category = 'Retail shops'"
        ).fetchone()[0]
        company_placeholders = ",".join("?" for _ in COMPANY_CATEGORIES)
        companies = conn.execute(
            f"SELECT COUNT(*) FROM businesses WHERE category IN ({company_placeholders})",
            list(COMPANY_CATEGORIES),
        ).fetchone()[0]
        with_website = conn.execute(
            "SELECT COUNT(*) FROM businesses WHERE website_available = 'Yes'"
        ).fetchone()[0]
        without_confirmed_website = conn.execute(
            "SELECT COUNT(*) FROM businesses WHERE website_available != 'Yes'"
        ).fetchone()[0]

        cat_rows = conn.execute(
            "SELECT category, COUNT(*) as count FROM businesses GROUP BY category"
        ).fetchall()
        cat_map = {r["category"]: r["count"] for r in cat_rows}
        category_counts = [
            {"category": cat, "count": cat_map.get(cat, 0)}
            for cat in BUSINESS_CATEGORIES
        ]

        loc_rows = conn.execute(
            """
            SELECT
                CASE WHEN town != 'Not Available' THEN town ELSE mandal END as location,
                COUNT(*) as count
            FROM businesses
            GROUP BY location
            ORDER BY count DESC, location ASC
            """
        ).fetchall()
        location_counts = [{"location": r["location"], "count": r["count"]} for r in loc_rows]

        return {
            "total_businesses": total,
            "total_clothing_shops": clothing,
            "total_jewellery_shops": jewellery,
            "total_retail_shops": retail,
            "total_companies": companies,
            "businesses_with_websites": with_website,
            "businesses_without_confirmed_websites": without_confirmed_website,
            "category_counts": category_counts,
            "location_counts": location_counts,
        }
    finally:
        conn.close()


def get_filter_options() -> Dict[str, Any]:
    conn = get_connection()
    try:
        town_rows = conn.execute(
            "SELECT DISTINCT town FROM businesses WHERE town != ? ORDER BY town ASC", (NA,)
        ).fetchall()
        mandal_rows = conn.execute(
            "SELECT DISTINCT mandal FROM businesses WHERE mandal != ? ORDER BY mandal ASC", (NA,)
        ).fetchall()

        db_towns = {r["town"] for r in town_rows}
        db_mandals = {r["mandal"] for r in mandal_rows}
        all_towns = sorted(db_towns | {loc["town"] for loc in PRAKASAM_LOCATIONS})
        all_mandals = sorted(db_mandals | {loc["mandal"] for loc in PRAKASAM_LOCATIONS})

        return {
            "categories": BUSINESS_CATEGORIES,
            "towns": all_towns,
            "mandals": all_mandals,
            "db_towns": sorted(db_towns),
            "db_mandals": sorted(db_mandals),
        }
    finally:
        conn.close()


def get_setting(key: str, default: str = "") -> str:
    conn = get_connection()
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default
    finally:
        conn.close()


def set_setting(key: str, value: str) -> None:
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO settings (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (key, value, now_iso()),
        )
        conn.commit()
    finally:
        conn.close()


def create_collection_run(source: str, scope: str) -> int:
    conn = get_connection()
    try:
        cur = conn.execute(
            """
            INSERT INTO collection_runs (source, scope, status, started_at)
            VALUES (?, ?, 'running', ?)
            """,
            (source, scope, now_iso()),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def update_collection_run(
    run_id: int,
    status: str,
    fetched_count: int,
    inserted_count: int,
    updated_count: int,
    duplicate_count: int,
    message: str = "",
) -> None:
    conn = get_connection()
    try:
        finished_at = now_iso() if status in {"completed", "stopped", "error"} else None
        conn.execute(
            """
            UPDATE collection_runs
            SET status = ?, fetched_count = ?, inserted_count = ?,
                updated_count = ?, duplicate_count = ?, message = ?,
                finished_at = COALESCE(?, finished_at)
            WHERE id = ?
            """,
            (status, fetched_count, inserted_count, updated_count, duplicate_count, message, finished_at, run_id),
        )
        conn.commit()
    finally:
        conn.close()


def get_recent_runs(limit: int = 10) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM collection_runs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
