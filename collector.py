"""Real business data collectors (OpenStreetMap Overpass API, Google Places API, CSV import)."""

import csv
import io
import math
import os
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import requests

from database import (
    NA,
    clean_val,
    create_collection_run,
    get_connection,
    get_setting,
    now_iso,
    today_iso,
    update_collection_run,
    upsert_business,
)
from prakasam_locations import BUSINESS_CATEGORIES, PRAKASAM_LOCATIONS

OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

USER_AGENT = "PrakasamBusinessDirectory/1.0 (Public District Directory; OpenStreetMap ODbL compliant)"


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def nearest_prakasam_location(lat: Optional[float], lon: Optional[float]) -> Tuple[str, str]:
    if lat is None or lon is None:
        return NA, NA
    best = None
    best_dist = 99999.0
    for loc in PRAKASAM_LOCATIONS:
        d = haversine_km(lat, lon, loc["lat"], loc["lon"])
        if d < best_dist:
            best_dist = d
            best = loc
    if best and best_dist <= 25.0:
        return best["town"], best["mandal"]
    return NA, NA


def map_osm_category(tags: Dict[str, str]) -> str:
    shop = (tags.get("shop") or "").lower()
    amenity = (tags.get("amenity") or "").lower()
    office = (tags.get("office") or "").lower()
    healthcare = (tags.get("healthcare") or "").lower()
    tourism = (tags.get("tourism") or "").lower()
    craft = (tags.get("craft") or "").lower()
    industrial = (tags.get("industrial") or "").lower()

    if shop in {"clothes", "fashion", "boutique", "fabric", "tailor", "shoes", "bag"} or craft == "tailor":
        return "Clothing and textile shops"
    if shop in {"jewelry", "jewellery", "watches", "gold"}:
        return "Gold and jewellery shops"
    if shop in {"supermarket", "convenience", "greengrocer", "grocery", "department_store", "general", "variety_store"}:
        return "Supermarkets and grocery stores"
    if shop in {"mobile_phone", "electronics", "computer", "hifi", "appliance", "radiotechnics", "telecommunication"}:
        return "Mobile and electronics shops"
    if shop in {"furniture", "carpet", "curtain", "bed", "kitchen"}:
        return "Furniture shops"
    if amenity in {"restaurant", "fast_food", "cafe", "food_court", "ice_cream", "pub", "bar"} or tourism in {"hotel", "motel", "guest_house", "resort", "lodge"}:
        return "Restaurants and hotels"
    if shop in {"bakery", "confectionery", "pastry", "chocolate", "tea", "coffee"}:
        return "Bakeries and sweet shops"
    if amenity in {"hospital", "clinic", "doctors", "dentist"} or healthcare in {"hospital", "clinic", "doctor", "dentist", "centre", "laboratory"}:
        return "Hospitals and clinics"
    if amenity == "pharmacy" or shop in {"chemist", "medical_supply", "optician"} or healthcare == "pharmacy":
        return "Medical and pharmacy shops"
    if shop in {"beauty", "hairdresser", "cosmetics", "massage", "perfumery"}:
        return "Beauty parlours and salons"
    if shop in {"car", "motorcycle", "car_repair", "car_parts", "tyres"}:
        return "Automobile showrooms"
    if office in {"estate_agent", "property_management"} or shop == "estate_agent":
        return "Real estate companies"
    if office in {"construction_company", "architect", "engineer"} or craft in {"builder", "roofer", "mason"}:
        return "Construction companies"
    if shop in {"hardware", "doityourself", "paint", "trade", "building_materials", "tiles"}:
        return "Hardware shops"
    if shop in {"electrical", "lighting"} or craft == "electrician":
        return "Electrical shops"
    if shop == "interior_decoration" or office == "interior_design":
        return "Interior designers"
    if amenity in {"school", "college", "university", "kindergarten", "training", "coaching"}:
        return "Educational institutions"
    if office in {"it", "software", "telecommunication", "research"}:
        return "Software and IT companies"
    if industrial or craft in {"sawmill", "metal_construction", "brewery"} or office == "company":
        return "Manufacturing companies"
    if shop in {"agrarian", "farm", "seeds", "fertilizer"} or landuse_is_agri(tags):
        return "Agricultural businesses"
    if shop == "travel_agency" or office == "travel_agent" or tourism == "information":
        return "Travel agencies"
    if shop == "wholesale" or tags.get("wholesale"):
        return "Wholesale businesses"
    if craft or amenity in {"car_wash", "laundry", "dry_cleaning", "printing", "photo"} or shop in {"laundry", "dry_cleaning", "copyshop", "repair", "bookmaker"} or office in {"accountant", "lawyer", "insurance", "tax_advisor"}:
        return "Local service providers"
    if shop:
        return "Retail shops"
    return "Other small and large businesses"


def landuse_is_agri(tags: Dict[str, str]) -> bool:
    name = (tags.get("name") or "").lower()
    return any(w in name for w in ("agro", "agri", "seeds", "fertilizer", "pesticide", "rice mill", "dairy"))


def refine_category_by_name(cat: str, name: str) -> str:
    low = name.lower()
    if cat in {"Retail shops", "Other small and large businesses"}:
        if any(k in low for k in ("jewel", "gold", "bullion", "silvers")):
            return "Gold and jewellery shops"
        if any(k in low for k in ("silk", "textile", "garment", "saree", "fashion", "cloth", "readymade", "mens wear", "tailor")):
            return "Clothing and textile shops"
        if any(k in low for k in ("super market", "supermarket", "kirana", "grocery", "mart", "provision")):
            return "Supermarkets and grocery stores"
        if any(k in low for k in ("mobile", "electronic", "cell", "laptop", "computer")):
            return "Mobile and electronics shops"
        if any(k in low for k in ("medical", "pharmacy", "pharma", "chemist", "apollo")):
            return "Medical and pharmacy shops"
        if any(k in low for k in ("hospital", "clinic", "nursing home", "dental", "diagnostic")):
            return "Hospitals and clinics"
        if any(k in low for k in ("hotel", "restaurant", "mess", "biryani", "tiffin", "dhaba", "cafe")):
            return "Restaurants and hotels"
        if any(k in low for k in ("bakery", "sweets", "sweet", "bakers")):
            return "Bakeries and sweet shops"
        if any(k in low for k in ("hardware", "sanitary", "paints", "plywood", "granite", "tiles")):
            return "Hardware shops"
        if any(k in low for k in ("electrical", "lights", "wires")):
            return "Electrical shops"
        if any(k in low for k in ("furniture", "mattress")):
            return "Furniture shops"
        if any(k in low for k in ("beauty", "parlour", "salon", "saloon", "spa")):
            return "Beauty parlours and salons"
        if any(k in low for k in ("motors", "automobiles", "showroom", "honda", "tvs", "hero", "maruti", "hyundai", "tata")):
            return "Automobile showrooms"
        if any(k in low for k in ("school", "college", "academy", "institute", "coaching")):
            return "Educational institutions"
        if any(k in low for k in ("travels", "tours", "holidays")):
            return "Travel agencies"
        if any(k in low for k in ("wholesale", "agencies", "traders", "distributors")):
            return "Wholesale businesses"
        if any(k in low for k in ("real estate", "estates", "properties", "developers", "ventures")):
            return "Real estate companies"
        if any(k in low for k in ("constructions", "builders", "infra", "projects")):
            return "Construction companies"
        if any(k in low for k in ("software", "infotech", "technologies", "it solutions")):
            return "Software and IT companies"
        if any(k in low for k in ("agro", "seeds", "fertilizer", "pesticides", "rice mill")):
            return "Agricultural businesses"
    return cat


def parse_osm_element(el: Dict[str, Any], default_town: str, default_mandal: str) -> Optional[Dict[str, Any]]:
    tags = el.get("tags") or {}
    name = clean_val(tags.get("name") or tags.get("name:en"))
    if name == NA:
        return None

    lat = el.get("lat")
    lon = el.get("lon")
    if lat is None and "center" in el:
        lat = el["center"].get("lat")
        lon = el["center"].get("lon")

    addr_parts = []
    for k in ("addr:housenumber", "addr:street", "addr:suburb", "addr:neighbourhood", "addr:place", "addr:village", "addr:city"):
        v = tags.get(k)
        if v and v not in addr_parts:
            addr_parts.append(v)
    if tags.get("addr:full"):
        address = clean_val(tags.get("addr:full"))
    else:
        address = ", ".join(addr_parts) if addr_parts else NA

    town = clean_val(tags.get("addr:city") or tags.get("addr:town") or tags.get("addr:village"), default_town)
    mandal = clean_val(tags.get("addr:subdistrict") or tags.get("addr:district"), default_mandal)
    if town == NA and lat is not None and lon is not None:
        town, mandal = nearest_prakasam_location(lat, lon)

    pin_code = clean_val(tags.get("addr:postcode"))
    phone = clean_val(tags.get("contact:phone") or tags.get("phone"))
    whatsapp = clean_val(tags.get("contact:whatsapp") or tags.get("whatsapp"))
    email = clean_val(tags.get("contact:email") or tags.get("email"))
    website = clean_val(tags.get("contact:website") or tags.get("website") or tags.get("url"))

    social_links = []
    for skey in ("contact:facebook", "facebook", "contact:instagram", "instagram", "contact:twitter", "twitter", "contact:youtube", "youtube"):
        sval = tags.get(skey)
        if sval:
            social_links.append(f"{skey.replace('contact:', '')}: {sval}")
    social_str = "; ".join(social_links) if social_links else NA

    owner_name = clean_val(tags.get("owner") or tags.get("operator"))
    maps_link = f"https://www.google.com/maps/search/?api=1&query={lat},{lon}" if (lat is not None and lon is not None) else NA

    cat = map_osm_category(tags)
    cat = refine_category_by_name(cat, name)

    el_type = el.get("type", "node")
    el_id = el.get("id")
    source_id = f"osm:{el_type}/{el_id}" if el_id else None

    return {
        "business_name": name,
        "owner_name": owner_name,
        "category": cat,
        "phone": phone,
        "whatsapp": whatsapp,
        "email": email,
        "address": address,
        "town": town,
        "mandal": mandal,
        "pin_code": pin_code,
        "website_url": website,
        "google_maps_link": maps_link,
        "social_media_links": social_str,
        "rating": NA,
        "website_available": "Yes" if website != NA else "Unknown",
        "data_source": "OpenStreetMap (Overpass API)",
        "source_id": source_id,
        "last_verified_date": today_iso(),
        "latitude": lat,
        "longitude": lon,
    }


def fetch_osm_for_location(loc: Dict[str, Any]) -> List[Dict[str, Any]]:
    lat = loc["lat"]
    lon = loc["lon"]
    radius = loc["radius_m"]
    query = f"""
    [out:json][timeout:25];
    (
      node["shop"]["name"](around:{radius},{lat},{lon});
      way["shop"]["name"](around:{radius},{lat},{lon});
      node["amenity"~"^(restaurant|cafe|fast_food|pharmacy|hospital|clinic|doctors|dentist|school|college|bank|fuel|hotel)$"]["name"](around:{radius},{lat},{lon});
      way["amenity"~"^(restaurant|cafe|fast_food|pharmacy|hospital|clinic|doctors|dentist|school|college|bank|fuel|hotel)$"]["name"](around:{radius},{lat},{lon});
      node["office"]["name"](around:{radius},{lat},{lon});
      way["office"]["name"](around:{radius},{lat},{lon});
      node["craft"]["name"](around:{radius},{lat},{lon});
      node["healthcare"]["name"](around:{radius},{lat},{lon});
      node["tourism"~"^(hotel|motel|guest_house|resort|travel_agency)$"]["name"](around:{radius},{lat},{lon});
    );
    out center;
    """
    last_err = None
    for endpoint in OVERPASS_ENDPOINTS:
        try:
            resp = requests.post(
                endpoint,
                data={"data": query},
                headers={"User-Agent": USER_AGENT},
                timeout=30,
            )
            if resp.status_code == 200:
                data = resp.json()
                elements = data.get("elements", [])
                records = []
                for el in elements:
                    rec = parse_osm_element(el, loc["town"], loc["mandal"])
                    if rec:
                        records.append(rec)
                return records
            last_err = f"HTTP {resp.status_code}"
        except Exception as exc:
            last_err = str(exc)
    raise RuntimeError(f"Overpass query failed for {loc['town']}: {last_err}")


def fetch_google_places_for_query(api_key: str, text_query: str, town: str, mandal: str, category: str) -> List[Dict[str, Any]]:
    """Query Google Places API (New v1 Text Search) cleanly and respectfully."""
    url = "https://places.googleapis.com/v1/places:searchText"
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": (
            "places.id,places.displayName,places.formattedAddress,"
            "places.nationalPhoneNumber,places.internationalPhoneNumber,"
            "places.websiteUri,places.googleMapsUri,places.rating,places.location"
        ),
    }
    payload = {
        "textQuery": text_query,
        "languageCode": "en",
        "regionCode": "IN",
        "pageSize": 20,
    }
    records: List[Dict[str, Any]] = []
    next_token = None
    for _ in range(3):  # up to 60 results per query respecting pagination & quota
        if next_token:
            payload["pageToken"] = next_token
        resp = requests.post(url, json=payload, headers=headers, timeout=20)
        if resp.status_code != 200:
            raise RuntimeError(f"Google Places API error ({resp.status_code}): {resp.text[:250]}")
        data = resp.json()
        for p in data.get("places", []):
            name = clean_val((p.get("displayName") or {}).get("text"))
            if name == NA:
                continue
            website = clean_val(p.get("websiteUri"))
            phone = clean_val(p.get("nationalPhoneNumber") or p.get("internationalPhoneNumber"))
            loc_obj = p.get("location") or {}
            rating_val = p.get("rating")
            records.append(
                {
                    "business_name": name,
                    "owner_name": NA,
                    "category": category,
                    "phone": phone,
                    "whatsapp": NA,
                    "email": NA,
                    "address": clean_val(p.get("formattedAddress")),
                    "town": town,
                    "mandal": mandal,
                    "pin_code": NA,
                    "website_url": website,
                    "google_maps_link": clean_val(p.get("googleMapsUri")),
                    "social_media_links": NA,
                    "rating": str(rating_val) if rating_val is not None else NA,
                    "website_available": "Yes" if website != NA else "No",
                    "data_source": "Google Places API",
                    "source_id": f"gplaces:{p.get('id')}" if p.get("id") else None,
                    "last_verified_date": today_iso(),
                    "latitude": loc_obj.get("latitude"),
                    "longitude": loc_obj.get("longitude"),
                }
            )
        next_token = data.get("nextPageToken")
        if not next_token:
            break
        time.sleep(2.0)
    return records


class CollectorManager:
    """Manages non-blocking background batch collection."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.state: Dict[str, Any] = {
            "status": "idle",
            "source": "",
            "scope": "",
            "current_target": "",
            "progress_pct": 0,
            "fetched": 0,
            "inserted": 0,
            "updated": 0,
            "duplicates": 0,
            "logs": [],
            "run_id": None,
        }

    def _log(self, msg: str) -> None:
        ts = now_iso().split(" ")[1]
        with self._lock:
            self.state["logs"].insert(0, f"[{ts}] {msg}")
            self.state["logs"] = self.state["logs"][:40]

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self.state, logs=list(self.state["logs"]))

    def stop(self) -> bool:
        if self.is_running():
            self._stop_event.set()
            with self._lock:
                self.state["status"] = "stopping"
            self._log("Stop requested. Finishing current batch...")
            return True
        return False

    def start_osm_collection(self, scope: str = "priority1", custom_town: str = "") -> Tuple[bool, str]:
        if self.is_running():
            return False, "A collection job is already running."

        if custom_town:
            targets = [loc for loc in PRAKASAM_LOCATIONS if loc["town"].lower() == custom_town.lower()]
            if not targets:
                return False, f"Unknown town/mandal: {custom_town}"
        elif scope == "ongole":
            targets = [loc for loc in PRAKASAM_LOCATIONS if loc["town"] == "Ongole"]
        elif scope == "priority1":
            targets = [loc for loc in PRAKASAM_LOCATIONS if loc["priority"] == 1]
        elif scope == "priority1_2":
            targets = [loc for loc in PRAKASAM_LOCATIONS if loc["priority"] <= 2]
        else:
            targets = list(PRAKASAM_LOCATIONS)

        self._stop_event.clear()
        run_id = create_collection_run("OpenStreetMap (Overpass API)", scope if not custom_town else custom_town)
        with self._lock:
            self.state.update(
                {
                    "status": "running",
                    "source": "OpenStreetMap (Overpass API)",
                    "scope": scope if not custom_town else custom_town,
                    "current_target": targets[0]["town"] if targets else "",
                    "progress_pct": 0,
                    "fetched": 0,
                    "inserted": 0,
                    "updated": 0,
                    "duplicates": 0,
                    "logs": [],
                    "run_id": run_id,
                }
            )

        self._thread = threading.Thread(
            target=self._run_osm_worker,
            args=(run_id, targets),
            daemon=True,
        )
        self._thread.start()
        return True, "Started OpenStreetMap batch collection in background."

    def _run_osm_worker(self, run_id: int, targets: List[Dict[str, Any]]) -> None:
        fetched_total = 0
        inserted_total = 0
        updated_total = 0
        dup_total = 0
        total_targets = max(1, len(targets))

        try:
            for idx, loc in enumerate(targets):
                if self._stop_event.is_set():
                    break
                with self._lock:
                    self.state["current_target"] = f"{loc['town']} ({loc['mandal']} Mandal)"
                    self.state["progress_pct"] = int((idx / total_targets) * 100)
                self._log(f"Querying OpenStreetMap for {loc['town']}...")

                try:
                    records = fetch_osm_for_location(loc)
                    conn = get_connection()
                    try:
                        for rec in records:
                            res = upsert_business(rec, conn=conn)
                            if res == "inserted":
                                inserted_total += 1
                            elif res == "updated":
                                updated_total += 1
                            else:
                                dup_total += 1
                        conn.commit()
                    finally:
                        conn.close()
                    fetched_total += len(records)
                    self._log(
                        f"{loc['town']}: fetched {len(records)} records (inserted {inserted_total}, duplicates {dup_total})."
                    )
                except Exception as exc:
                    self._log(f"Warning on {loc['town']}: {exc}")

                with self._lock:
                    self.state["fetched"] = fetched_total
                    self.state["inserted"] = inserted_total
                    self.state["updated"] = updated_total
                    self.state["duplicates"] = dup_total
                    self.state["progress_pct"] = int(((idx + 1) / total_targets) * 100)

                update_collection_run(
                    run_id, "running", fetched_total, inserted_total, updated_total, dup_total
                )
                if idx + 1 < total_targets and not self._stop_event.is_set():
                    time.sleep(1.5)  # Respect Overpass API rate limits

            final_status = "stopped" if self._stop_event.is_set() else "completed"
            msg = f"Finished {final_status}: {inserted_total} inserted, {updated_total} updated, {dup_total} duplicates."
            update_collection_run(
                run_id, final_status, fetched_total, inserted_total, updated_total, dup_total, msg
            )
            with self._lock:
                self.state["status"] = final_status
                self.state["current_target"] = "Done"
            self._log(msg)
        except Exception as exc:
            update_collection_run(
                run_id, "error", fetched_total, inserted_total, updated_total, dup_total, str(exc)
            )
            with self._lock:
                self.state["status"] = "error"
            self._log(f"Collection failed: {exc}")

    def start_google_places_collection(self, town: str, category: str = "all") -> Tuple[bool, str]:
        if self.is_running():
            return False, "A collection job is already running."

        api_key = get_setting("google_places_api_key") or os.environ.get("GOOGLE_PLACES_API_KEY", "")
        if not api_key:
            return False, "Google Places API key is not configured. Save an API key in API Configuration first."

        loc = next((l for l in PRAKASAM_LOCATIONS if l["town"].lower() == town.lower()), None)
        if not loc:
            loc = {"town": town or "Ongole", "mandal": town or "Ongole"}

        categories = BUSINESS_CATEGORIES[:10] if category == "all" else [category]
        self._stop_event.clear()
        run_id = create_collection_run("Google Places API", f"{loc['town']} ({category})")

        with self._lock:
            self.state.update(
                {
                    "status": "running",
                    "source": "Google Places API",
                    "scope": f"{loc['town']} ({category})",
                    "current_target": loc["town"],
                    "progress_pct": 0,
                    "fetched": 0,
                    "inserted": 0,
                    "updated": 0,
                    "duplicates": 0,
                    "logs": [],
                    "run_id": run_id,
                }
            )

        self._thread = threading.Thread(
            target=self._run_google_worker,
            args=(run_id, api_key, loc, categories),
            daemon=True,
        )
        self._thread.start()
        return True, "Started Google Places collection in background."

    def _run_google_worker(
        self, run_id: int, api_key: str, loc: Dict[str, Any], categories: List[str]
    ) -> None:
        fetched_total = 0
        inserted_total = 0
        updated_total = 0
        dup_total = 0
        total = max(1, len(categories))

        try:
            for idx, cat in enumerate(categories):
                if self._stop_event.is_set():
                    break
                query_text = f"{cat} in {loc['town']}, Prakasam District, Andhra Pradesh, India"
                with self._lock:
                    self.state["current_target"] = f"{cat} - {loc['town']}"
                    self.state["progress_pct"] = int((idx / total) * 100)
                self._log(f"Querying Google Places: {cat} in {loc['town']}...")

                try:
                    records = fetch_google_places_for_query(
                        api_key, query_text, loc["town"], loc["mandal"], cat
                    )
                    conn = get_connection()
                    try:
                        for rec in records:
                            res = upsert_business(rec, conn=conn)
                            if res == "inserted":
                                inserted_total += 1
                            elif res == "updated":
                                updated_total += 1
                            else:
                                dup_total += 1
                        conn.commit()
                    finally:
                        conn.close()
                    fetched_total += len(records)
                    self._log(f"Found {len(records)} places for {cat}.")
                except Exception as exc:
                    self._log(f"Google Places error for {cat}: {exc}")
                    if "403" in str(exc) or "401" in str(exc):
                        break

                with self._lock:
                    self.state["fetched"] = fetched_total
                    self.state["inserted"] = inserted_total
                    self.state["updated"] = updated_total
                    self.state["duplicates"] = dup_total
                    self.state["progress_pct"] = int(((idx + 1) / total) * 100)
                time.sleep(0.5)

            final_status = "stopped" if self._stop_event.is_set() else "completed"
            msg = f"Google Places {final_status}: {inserted_total} inserted, {updated_total} updated, {dup_total} duplicates."
            update_collection_run(
                run_id, final_status, fetched_total, inserted_total, updated_total, dup_total, msg
            )
            with self._lock:
                self.state["status"] = final_status
                self.state["current_target"] = "Done"
            self._log(msg)
        except Exception as exc:
            update_collection_run(
                run_id, "error", fetched_total, inserted_total, updated_total, dup_total, str(exc)
            )
            with self._lock:
                self.state["status"] = "error"
            self._log(f"Google Places collection failed: {exc}")


collector_manager = CollectorManager()


CSV_HEADER_ALIASES = {
    "business name": "business_name",
    "business_name": "business_name",
    "name": "business_name",
    "owner name": "owner_name",
    "owner_name": "owner_name",
    "owner": "owner_name",
    "category": "category",
    "business category": "category",
    "phone": "phone",
    "business phone": "phone",
    "business phone number": "phone",
    "phone number": "phone",
    "whatsapp": "whatsapp",
    "whatsapp number": "whatsapp",
    "whatsapp business number": "whatsapp",
    "email": "email",
    "business email": "email",
    "address": "address",
    "complete address": "address",
    "town": "town",
    "city": "town",
    "mandal": "mandal",
    "pin code": "pin_code",
    "pincode": "pin_code",
    "pin_code": "pin_code",
    "website": "website_url",
    "website url": "website_url",
    "website_url": "website_url",
    "google maps": "google_maps_link",
    "google maps link": "google_maps_link",
    "google_maps_link": "google_maps_link",
    "social media": "social_media_links",
    "social media links": "social_media_links",
    "social_media_links": "social_media_links",
    "rating": "rating",
    "business rating": "rating",
    "website available": "website_available",
    "website_available": "website_available",
    "data source": "data_source",
    "data_source": "data_source",
    "last verified date": "last_verified_date",
    "last_verified_date": "last_verified_date",
}


def import_csv_bytes(raw_bytes: bytes) -> Dict[str, Any]:
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV file is empty or missing a header row.")

    col_map: Dict[str, str] = {}
    for h in reader.fieldnames:
        norm = h.strip().lower()
        if norm in CSV_HEADER_ALIASES:
            col_map[h] = CSV_HEADER_ALIASES[norm]

    if "business_name" not in col_map.values():
        raise ValueError("CSV must contain a 'Business Name' (or 'name') column.")

    conn = get_connection()
    inserted = 0
    updated = 0
    duplicates = 0
    skipped = 0
    try:
        for row in reader:
            rec: Dict[str, Any] = {}
            for orig_col, target_col in col_map.items():
                rec[target_col] = row.get(orig_col)
            if clean_val(rec.get("business_name")) == NA:
                skipped += 1
                continue
            if clean_val(rec.get("data_source")) == NA:
                rec["data_source"] = "CSV Import"
            res = upsert_business(rec, conn=conn)
            if res == "inserted":
                inserted += 1
            elif res == "updated":
                updated += 1
            else:
                duplicates += 1
        conn.commit()
    finally:
        conn.close()

    return {
        "inserted": inserted,
        "updated": updated,
        "duplicates": duplicates,
        "skipped": skipped,
    }
