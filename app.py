"""Flask application for Prakasam Business Directory (Localhost & Vercel Serverless compatible)."""

import csv
import io
import os
from flask import Flask, Response, jsonify, render_template, request
import psycopg

from collector import collector_manager, import_csv_bytes
from database import (
    DatabaseConfigError,
    NA,
    check_health,
    get_business_by_id,
    get_dashboard_stats,
    get_filter_options,
    get_recent_runs,
    get_setting,
    init_db,
    query_businesses,
    remove_duplicates,
    set_setting,
    today_iso,
    upsert_business,
)

IS_SERVERLESS = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16 MB CSV upload limit

EXPORT_COLUMNS = [
    ("business_name", "Business Name"),
    ("owner_name", "Owner Name"),
    ("category", "Business Category"),
    ("phone", "Business Phone Number"),
    ("whatsapp", "WhatsApp Business Number"),
    ("email", "Business Email"),
    ("address", "Complete Address"),
    ("town", "Town"),
    ("mandal", "Mandal"),
    ("pin_code", "PIN Code"),
    ("website_url", "Website URL"),
    ("google_maps_link", "Google Maps Link"),
    ("social_media_links", "Social Media Links"),
    ("rating", "Business Rating"),
    ("website_available", "Website Available"),
    ("data_source", "Data Source"),
    ("last_verified_date", "Last Verified Date"),
]


@app.after_request
def add_cors_headers(response):
    if request.path.startswith("/api/"):
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
        response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/api/<path:_subpath>", methods=["OPTIONS"])
def api_options(_subpath):
    return ("", 204)


@app.errorhandler(DatabaseConfigError)
def handle_db_config_error(exc):
    return jsonify({"error": str(exc), "code": "DATABASE_NOT_CONFIGURED"}), 503


@app.errorhandler(psycopg.Error)
def handle_pg_error(exc):
    return jsonify({"error": f"Database query failed: {exc}", "code": "DATABASE_ERROR"}), 503


@app.errorhandler(Exception)
def handle_unexpected_error(exc):
    if request.path.startswith("/api/"):
        return jsonify({"error": f"Internal server error: {exc}", "code": "INTERNAL_ERROR"}), 500
    raise exc


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/health", methods=["GET"])
def api_health():
    try:
        info = check_health()
        info["environment"] = "vercel" if IS_SERVERLESS else "localhost"
        return jsonify({"status": "ok", **info}), 200
    except DatabaseConfigError as exc:
        return jsonify(
            {
                "status": "error",
                "code": "DATABASE_NOT_CONFIGURED",
                "error": str(exc),
                "environment": "vercel" if IS_SERVERLESS else "localhost",
            }
        ), 503
    except Exception as exc:
        return jsonify(
            {
                "status": "error",
                "code": "DATABASE_UNREACHABLE",
                "error": str(exc),
                "environment": "vercel" if IS_SERVERLESS else "localhost",
            }
        ), 503


@app.route("/api/dashboard", methods=["GET"])
def api_dashboard():
    return jsonify(get_dashboard_stats())


@app.route("/api/filters", methods=["GET"])
def api_filters():
    return jsonify(get_filter_options())


@app.route("/api/businesses", methods=["GET"])
def api_list_businesses():
    filters = {
        "q": request.args.get("q", ""),
        "category": request.args.get("category", "all"),
        "town": request.args.get("town", "all"),
        "mandal": request.args.get("mandal", "all"),
        "phone_available": request.args.get("phone_available", "all"),
        "website_available": request.args.get("website_available", "all"),
    }
    try:
        page = int(request.args.get("page", 1))
        per_page = int(request.args.get("per_page", 25))
    except ValueError:
        page, per_page = 1, 25
    per_page = max(1, min(per_page, 100))
    return jsonify(query_businesses(filters, page=page, per_page=per_page))


@app.route("/api/businesses/<int:biz_id>", methods=["GET"])
def api_business_detail(biz_id: int):
    biz = get_business_by_id(biz_id)
    if not biz:
        return jsonify({"error": "Business not found"}), 404
    return jsonify(biz)


@app.route("/api/businesses", methods=["POST"])
def api_add_business():
    data = request.get_json(silent=True) or {}
    if not (data.get("business_name") or "").strip():
        return jsonify({"error": "Business Name is required"}), 400
    data.setdefault("data_source", "Manual Entry")
    data.setdefault("last_verified_date", today_iso())
    result = upsert_business(data)
    return jsonify({"status": result}), 201 if result == "inserted" else 200


@app.route("/api/export/csv", methods=["GET"])
def api_export_csv():
    filters = {
        "q": request.args.get("q", ""),
        "category": request.args.get("category", "all"),
        "town": request.args.get("town", "all"),
        "mandal": request.args.get("mandal", "all"),
        "phone_available": request.args.get("phone_available", "all"),
        "website_available": request.args.get("website_available", "all"),
    }
    result = query_businesses(filters, page=1, per_page=0)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Serial Number"] + [label for _, label in EXPORT_COLUMNS])

    for idx, row in enumerate(result["items"], start=1):
        writer.writerow([idx] + [row.get(col, NA) for col, _ in EXPORT_COLUMNS])

    filename = "prakasam_businesses.csv"
    if filters["website_available"] == "without_confirmed":
        filename = "prakasam_businesses_without_confirmed_websites.csv"

    return Response(
        "\ufeff" + output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.route("/api/export/template", methods=["GET"])
def api_export_template():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([label for _, label in EXPORT_COLUMNS])
    return Response(
        "\ufeff" + output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="prakasam_directory_import_template.csv"'},
    )


@app.route("/api/import/csv", methods=["POST"])
def api_import_csv():
    if "file" not in request.files:
        return jsonify({"error": "No CSV file uploaded"}), 400
    f = request.files["file"]
    if not f.filename:
        return jsonify({"error": "Empty filename"}), 400
    try:
        summary = import_csv_bytes(f.read())
        return jsonify({"message": "CSV import completed", "summary": summary})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except DatabaseConfigError as exc:
        return jsonify({"error": str(exc)}), 503
    except Exception as exc:
        return jsonify({"error": f"Failed to parse CSV: {exc}"}), 500


@app.route("/api/collect/status", methods=["GET"])
def api_collect_status():
    return jsonify(
        {
            "serverless_mode": IS_SERVERLESS,
            "active": collector_manager.get_status(),
            "recent_runs": get_recent_runs(8),
        }
    )


@app.route("/api/collect/osm", methods=["POST"])
def api_collect_osm():
    if IS_SERVERLESS:
        return jsonify(
            {
                "started": False,
                "serverless_mode": True,
                "message": (
                    "Long-running background collection is disabled inside Vercel serverless requests "
                    "to prevent timeouts. Run `python collect_worker.py --source osm` locally or in a scheduled worker "
                    "against the same Supabase DATABASE_URL, or use CSV Import."
                ),
            }
        ), 400
    data = request.get_json(silent=True) or {}
    scope = data.get("scope", "priority1")
    town = (data.get("town") or "").strip()
    ok, msg = collector_manager.start_osm_collection(scope=scope, custom_town=town)
    return jsonify({"started": ok, "message": msg}), 202 if ok else 409


@app.route("/api/collect/google", methods=["POST"])
def api_collect_google():
    if IS_SERVERLESS:
        return jsonify(
            {
                "started": False,
                "serverless_mode": True,
                "message": (
                    "Long-running Google Places batch collection is disabled inside Vercel serverless requests. "
                    "Run `python collect_worker.py --source google --town Ongole` externally against Supabase DATABASE_URL."
                ),
            }
        ), 400
    data = request.get_json(silent=True) or {}
    town = (data.get("town") or "Ongole").strip()
    category = (data.get("category") or "all").strip()
    ok, msg = collector_manager.start_google_places_collection(town=town, category=category)
    return jsonify({"started": ok, "message": msg}), 202 if ok else 400


@app.route("/api/collect/stop", methods=["POST"])
def api_collect_stop():
    if IS_SERVERLESS:
        return jsonify({"stopped": False, "serverless_mode": True})
    stopped = collector_manager.stop()
    return jsonify({"stopped": stopped})


@app.route("/api/deduplicate", methods=["POST"])
def api_deduplicate():
    removed = remove_duplicates()
    return jsonify({"removed": removed})


@app.route("/api/settings", methods=["GET"])
def api_get_settings():
    key = get_setting("google_places_api_key") or os.environ.get("GOOGLE_PLACES_API_KEY", "")
    masked = ""
    if key:
        masked = key[:4] + "****" + key[-4:] if len(key) > 8 else "****"
    return jsonify({"google_places_configured": bool(key), "google_places_key_masked": masked})


@app.route("/api/settings", methods=["POST"])
def api_save_settings():
    data = request.get_json(silent=True) or {}
    key = (data.get("google_places_api_key") or "").strip()
    set_setting("google_places_api_key", key)
    return jsonify({"saved": True, "google_places_configured": bool(key)})


if __name__ == "__main__":
    # Initialize schema if needed when running locally, without blocking if DB is already set up
    try:
        init_db()
    except Exception as exc:
        print(f"Warning during local init_db: {exc}")
    port = int(os.environ.get("PORT", 5000))
    app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)
