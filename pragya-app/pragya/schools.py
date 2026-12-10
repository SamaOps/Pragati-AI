"""School directory (UDISE): Sama's school list for registering a laptop to a school.

Where the list comes from, best first:
  1. online   - https://sama-api.thesama.in/api/schools/udise-map (saved into pragya.db)
  2. cache    - the last list saved in pragya.db
  3. bundled  - ui/content/schools.json, shipped with the installer for laptops set up offline

Every row is cleaned the same way: UDISE codes must be 11 digits (a 10-digit code lost its
leading 0 and is repaired), test and demo schools are dropped, and state names are tidied.

Refresh the bundled list before a build:
    python -m pragya.schools --write ui/content/schools.json
"""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SCHOOLS_API_URL = "https://sama-api.thesama.in/api/schools/udise-map"

SCHOOL_TYPES = {
    1: "Government School",
    2: "Government Aided School",
    3: "Private School",
    4: "Central Government School (KV/JNV)",
    5: "EMRS / Tribal School",
    6: "KGBV",
    7: "Other",
}

FIELDS = ("udise", "school_id", "name", "school_type_id", "school_type", "city", "district",
          "district_code", "state", "zipcode", "country", "ngo_id", "partner_name",
          "distribution_host_id", "status", "udise_fixed")

_TEST_WORDS = re.compile(r"\b(test|demo|dummy|sample)\b|samatest", re.IGNORECASE)


def clean_udise(raw) -> tuple[str, bool] | None:
    """Return (11-digit UDISE, repaired?) or None. A 10-digit code lost its leading 0."""
    digits = re.sub(r"\D", "", str(raw or ""))
    if len(digits) == 11:
        return digits, False
    if len(digits) == 10:
        return "0" + digits, True
    return None


def _text(value, limit: int = 120) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _state(value) -> str:
    """Tidy ALL-CAPS or all-lowercase place names (CHHATTISGARH -> Chhattisgarh); leave mixed case alone."""
    s = _text(value, 80)
    return s.title() if s.isupper() or s.islower() else s


def _type_id(value) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return 1
    return n if n in SCHOOL_TYPES else 7


def normalize(raw) -> list[dict]:
    """Clean the API answer ({status, data: {udise: row}} or a plain list) into school rows."""
    data = raw.get("data") if isinstance(raw, dict) and "data" in raw else raw
    rows = list(data.values()) if isinstance(data, dict) else (data if isinstance(data, list) else [])
    out: dict[str, dict] = {}
    for r in rows:
        if not isinstance(r, dict):
            continue
        name = _text(r.get("name"), 160)
        code = clean_udise(r.get("udise"))
        if not name or not code:
            continue
        status = _text(r.get("status"), 20).upper() or "ACTIVE"
        if status != "ACTIVE":
            continue
        partner = _text(r.get("partner_name"))
        if _TEST_WORDS.search(name) or _TEST_WORDS.search(partner):
            continue
        tid = _type_id(r.get("school_type_id"))
        out[code[0]] = {
            "udise": code[0],
            "school_id": _text(r.get("school_id"), 40),
            "name": name,
            "school_type_id": tid,
            "school_type": SCHOOL_TYPES[tid],
            "city": _state(r.get("city")),
            "district": _state(r.get("district")),
            "district_code": _text(r.get("district_code"), 20),
            "state": _state(r.get("state")),
            "zipcode": z if re.fullmatch(r"\d{6}", z := _text(r.get("zipcode"), 10)) else "",
            "country": "IN",
            "ngo_id": _text(r.get("ngo_id"), 40),
            "partner_name": partner,
            "distribution_host_id": _text(r.get("distribution_host_id"), 80),
            "status": status,
            "udise_fixed": bool(code[1] or r.get("udise_fixed")),
        }
    return sorted(out.values(), key=lambda s: s["name"].lower())


def download(url: str = SCHOOLS_API_URL, timeout: float = 6.0) -> list[dict]:
    req = urllib.request.Request(url, headers={"User-Agent": "PragatiAI/1.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return normalize(json.loads(resp.read().decode("utf-8")))


def read_bundled(path: Path) -> list[dict]:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return normalize(raw.get("schools", []) if isinstance(raw, dict) else raw)


def load_directory(store, bundled_path: Path, online: bool = True, url: str = SCHOOLS_API_URL) -> dict:
    """The school list for the setup form: online, else the saved copy, else the bundled file."""
    if online:
        try:
            schools = download(url)
        except Exception as e:  # noqa: BLE001 - expected offline (URLError, timeout, bad JSON)
            schools, error = [], str(e)[:120]
        else:
            error = ""
        if schools:
            store.replace_schools(schools, "online")
            return {"ok": True, "source": "online", "fetched_at": store.get_setting("schools_fetched_at"),
                    "schools": store.schools()}
    else:
        error = "offline"
    cached = store.schools()
    if cached:
        return {"ok": True, "source": store.get_setting("schools_source") or "cache",
                "fetched_at": store.get_setting("schools_fetched_at"), "schools": cached, "error": error}
    bundled = read_bundled(bundled_path)
    if bundled:
        store.replace_schools(bundled, "bundled")
        return {"ok": True, "source": "bundled", "fetched_at": "", "schools": store.schools(), "error": error}
    return {"ok": False, "source": "none", "fetched_at": "", "schools": [], "error": error}


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] != "--write":
        print("usage: python -m pragya.schools --write ui/content/schools.json")
        return 2
    try:
        schools = download(timeout=20.0)
    except Exception as e:  # noqa: BLE001 - offline build machine
        print(f"could not download the school list ({e}); the bundled list was not changed")
        return 1
    if not schools:
        print("no schools downloaded; the bundled list was not changed")
        return 1
    out = {"_comment": "Snapshot of " + SCHOOLS_API_URL + " for laptops set up offline. "
                       "Refresh with: python -m pragya.schools --write ui/content/schools.json",
           "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "schools": schools}
    Path(argv[1]).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    fixed = sum(1 for s in schools if s["udise_fixed"])
    print(f"wrote {len(schools)} schools to {argv[1]} ({fixed} UDISE codes repaired)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
