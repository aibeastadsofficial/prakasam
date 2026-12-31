"""Supabase PostgreSQL database layer, deduplication, querying, health check, and analytics."""

import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from dotenv import load_dotenv
import psycopg
from psycopg.rows import dict_row

from prakasam_locations import BUSINESS_CATEGORIES, COMPANY_CATEGORIES, PRAKASAM_LOCATIONS

load_dotenv()

NA = "Not Available"
SCHEMA_SQL_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "supabase",
    "migrations",
    "001_init_prakasam.sql",
)


class DatabaseConfigError(RuntimeError):
    """Raised when cloud database configuration (DATABASE_URL / POSTGRES_URL) is missing."""


def get_database_url() -> str:
    """Resolve Supabase PostgreSQL connection string from environment variables."""
    raw = (
        os.environ.get("DATABASE_URL")
        or os.environ.get("POSTGRES_URL")
        or os.environ.get("SUPABASE_DB_URL")
        or ""
    ).strip()

    if not raw:
        raise DatabaseConfigError(
            "Database connection string is not configured. Set DATABASE_URL (or POSTGRES_URL) "
            "to your Supabase PostgreSQL URI."
        )

    if raw.startswith("postgres://"):
        raw = "postgresql://" + raw[len("postgres://"):]

    parsed = urlparse(raw)
    host = (parsed.hostname or "").lower()
    qs = parse_qs(parsed.query)
    # Require SSL for cloud databases (Supabase), unless already explicitly configured or localhost
    if "sslmode" not in qs and host not in {"localhost", "127.0.0.1", "::1"}:
        qs["sslmode"] = ["require"]
        new_query = urlencode(qs, doseq=True)
        raw = urlunparse(parsed._replace(query=new_query))

    return raw


def get_connection() -> psycopg.Connection:
    """Open a short-lived serverless-safe PostgreSQL connection (PgBouncer transaction pooler compatible)."""
    dsn = get_database_url()
    return psycopg.connect(
        dsn,
        row_factory=dict_row,
        prepare_threshold=None,
        connect_timeout=10,
    )


def init_db() -> None:
    """Apply the idempotent PostgreSQL schema and RLS migration."""
    with open(SCHEMA_SQL_PATH, "r", encoding="utf-8") as f:
        schema_sql = f.read()
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(schema_sql)
        conn.commit()


def check_health() -> Dict[str, Any]:
    """Verify PostgreSQL connectivity and schema readiness."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 AS ok")
            cur.fetchone()
            cur.execute("SELECT COUNT(*) AS count FROM public.businesses")
            row = cur.fetchone()
            total = int(row["count"]) if row else 0
    return {"ok": True, "database": "postgresql", "total_businesses": total}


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


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def today_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _serialize_row(row: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(row)
    for k in ("created_at", "updated_at", "started_at", "finished_at"):
        if isinstance(out.get(k), datetime):
            out[k] = out[k].strftime("%Y-%m-%d %H:%M:%S")
    return out


def upsert_business(record: Dict[str, Any], conn: Optional[psycopg.Connection] = None) -> str:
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
        ts = now_utc()

        with conn.cursor() as cur:
            existing = None
            if source_id:
                cur.execute("SELECT * FROM public.businesses WHERE source_id = %s", (source_id,))
                existing = cur.fetchone()
            if existing is None:
                cur.execute("SELECT * FROM public.businesses WHERE normalized_key = %s", (norm_key,))
                existing = cur.fetchone()
            if existing is None and phone != NA:
                digits = re.sub(r"\D", "", phone)[-10:]
                if len(digits) >= 8:
                    cur.execute(
                        "SELECT * FROM public.businesses WHERE LOWER(business_name) = LOWER(%s) AND phone LIKE %s",
                        (name, f"%{digits}%"),
                    )
                    existing = cur.fetchone()

            if existing:
                updates: Dict[str, Any] = {}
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
                if (
                    existing["category"] == "Other small and large businesses"
                    and category != "Other small and large businesses"
                ):
                    updates["category"] = category

                if updates:
                    updates["last_verified_date"] = last_verified_date
                    updates["updated_at"] = ts
                    set_clause = ", ".join(f"{k} = %s" for k in updates.keys())
                    cur.execute(
                        f"UPDATE public.businesses SET {set_clause} WHERE id = %s",
                        list(updates.values()) + [existing["id"]],
                    )
                    if own_conn:
                        conn.commit()
                    return "updated"
                return "duplicate"

            cur.execute(
                """
                INSERT INTO public.businesses (
                    business_name, owner_name, category, phone, whatsapp, email,
                    address, town, mandal, pin_code, website_url, google_maps_link,
                    social_media_links, rating, website_available, data_source,
                    source_id, last_verified_date, latitude, longitude, normalized_key,
                    created_at, updated_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s
                )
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
    """Remove any duplicate businesses based on normalized_key, keeping the earliest record."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM public.businesses a
                USING public.businesses b
                WHERE a.id > b.id
                  AND a.normalized_key IS NOT NULL
                  AND a.normalized_key = b.normalized_key
                """
            )
            removed = cur.rowcount or 0
        conn.commit()
        return removed


def build_filter_where(filters: Dict[str, str]) -> Tuple[str, List[Any]]:
    clauses: List[str] = []
    params: List[Any] = []

    q = (filters.get("q") or "").strip()
    if q:
        like = f"%{q}%"
        clauses.append(
            "(business_name ILIKE %s OR address ILIKE %s OR town ILIKE %s OR mandal ILIKE %s OR phone ILIKE %s)"
        )
        params.extend([like, like, like, like, like])

    category = (filters.get("category") or "").strip()
    if category and category != "all":
        clauses.append("category = %s")
        params.append(category)

    town = (filters.get("town") or "").strip()
    if town and town != "all":
        clauses.append("town = %s")
        params.append(town)

    mandal = (filters.get("mandal") or "").strip()
    if mandal and mandal != "all":
        clauses.append("mandal = %s")
        params.append(mandal)

    phone_avail = (filters.get("phone_available") or "").strip().lower()
    if phone_avail == "yes":
        clauses.append("phone != %s")
        params.append(NA)
    elif phone_avail == "no":
        clauses.append("phone = %s")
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
    with get_connection() as conn:
        with conn.cursor() as cur:
            where_sql, params = build_filter_where(filters)
            cur.execute(f"SELECT COUNT(*) AS cnt FROM public.businesses {where_sql}", params)
            total = int(cur.fetchone()["cnt"])

            if per_page <= 0:
                cur.execute(
                    f"SELECT * FROM public.businesses {where_sql} ORDER BY id DESC",
                    params,
                )
                rows = cur.fetchall()
                total_pages = 1
            else:
                total_pages = max(1, (total + per_page - 1) // per_page)
                page = max(1, min(page, total_pages))
                offset = (page - 1) * per_page
                cur.execute(
                    f"SELECT * FROM public.businesses {where_sql} ORDER BY id DESC LIMIT %s OFFSET %s",
                    params + [per_page, offset],
                )
                rows = cur.fetchall()

            return {
                "items": [_serialize_row(r) for r in rows],
                "total": total,
                "page": page,
                "per_page": per_page,
                "total_pages": total_pages,
            }


def get_business_by_id(business_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM public.businesses WHERE id = %s", (business_id,))
            row = cur.fetchone()
            return _serialize_row(row) if row else None


def get_dashboard_stats() -> Dict[str, Any]:
    with get_connection() as conn:
        with conn.cursor() as cur:
            company_list = list(COMPANY_CATEGORIES)
            cur.execute(
                """
                SELECT
                    COUNT(*) AS total_businesses,
                    COUNT(*) FILTER (WHERE category = 'Clothing and textile shops') AS total_clothing_shops,
                    COUNT(*) FILTER (WHERE category = 'Gold and jewellery shops') AS total_jewellery_shops,
                    COUNT(*) FILTER (WHERE category = 'Retail shops') AS total_retail_shops,
                    COUNT(*) FILTER (WHERE category = ANY(%s)) AS total_companies,
                    COUNT(*) FILTER (WHERE website_available = 'Yes') AS businesses_with_websites,
                    COUNT(*) FILTER (WHERE website_available != 'Yes') AS businesses_without_confirmed_websites
                FROM public.businesses
                """,
                (company_list,),
            )
            agg = cur.fetchone()

            cur.execute(
                "SELECT category, COUNT(*) AS count FROM public.businesses GROUP BY category"
            )
            cat_map = {r["category"]: int(r["count"]) for r in cur.fetchall()}
            category_counts = [
                {"category": cat, "count": cat_map.get(cat, 0)}
                for cat in BUSINESS_CATEGORIES
            ]

            cur.execute(
                """
                SELECT
                    CASE WHEN town != 'Not Available' THEN town ELSE mandal END AS location,
                    COUNT(*) AS count
                FROM public.businesses
                GROUP BY location
                ORDER BY count DESC, location ASC
                """
            )
            location_counts = [
                {"location": r["location"], "count": int(r["count"])}
                for r in cur.fetchall()
            ]

            return {
                "total_businesses": int(agg["total_businesses"]),
                "total_clothing_shops": int(agg["total_clothing_shops"]),
                "total_jewellery_shops": int(agg["total_jewellery_shops"]),
                "total_retail_shops": int(agg["total_retail_shops"]),
                "total_companies": int(agg["total_companies"]),
                "businesses_with_websites": int(agg["businesses_with_websites"]),
                "businesses_without_confirmed_websites": int(agg["businesses_without_confirmed_websites"]),
                "category_counts": category_counts,
                "location_counts": location_counts,
            }


def get_filter_options() -> Dict[str, Any]:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT DISTINCT town FROM public.businesses WHERE town != %s ORDER BY town ASC",
                (NA,),
            )
            db_towns = {r["town"] for r in cur.fetchall()}

            cur.execute(
                "SELECT DISTINCT mandal FROM public.businesses WHERE mandal != %s ORDER BY mandal ASC",
                (NA,),
            )
            db_mandals = {r["mandal"] for r in cur.fetchall()}

            all_towns = sorted(db_towns | {loc["town"] for loc in PRAKASAM_LOCATIONS})
            all_mandals = sorted(db_mandals | {loc["mandal"] for loc in PRAKASAM_LOCATIONS})

            return {
                "categories": BUSINESS_CATEGORIES,
                "towns": all_towns,
                "mandals": all_mandals,
                "db_towns": sorted(db_towns),
                "db_mandals": sorted(db_mandals),
            }


def get_setting(key: str, default: str = "") -> str:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT value FROM public.settings WHERE key = %s", (key,))
            row = cur.fetchone()
            return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.settings (key, value, updated_at)
                VALUES (%s, %s, %s)
                ON CONFLICT (key) DO UPDATE
                SET value = EXCLUDED.value, updated_at = EXCLUDED.updated_at
                """,
                (key, value, now_utc()),
            )
        conn.commit()


def create_collection_run(source: str, scope: str) -> int:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.collection_runs (source, scope, status, started_at)
                VALUES (%s, %s, 'running', %s)
                RETURNING id
                """,
                (source, scope, now_utc()),
            )
            run_id = int(cur.fetchone()["id"])
        conn.commit()
        return run_id


def update_collection_run(
    run_id: int,
    status: str,
    fetched_count: int,
    inserted_count: int,
    updated_count: int,
    duplicate_count: int,
    message: str = "",
) -> None:
    finished_at = now_utc() if status in {"completed", "stopped", "error"} else None
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE public.collection_runs
                SET status = %s, fetched_count = %s, inserted_count = %s,
                    updated_count = %s, duplicate_count = %s, message = %s,
                    finished_at = COALESCE(%s, finished_at)
                WHERE id = %s
                """,
                (
                    status, fetched_count, inserted_count,
                    updated_count, duplicate_count, message,
                    finished_at, run_id,
                ),
            )
        conn.commit()


def get_recent_runs(limit: int = 10) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM public.collection_runs ORDER BY id DESC LIMIT %s",
                (limit,),
            )
            return [_serialize_row(r) for r in cur.fetchall()]
