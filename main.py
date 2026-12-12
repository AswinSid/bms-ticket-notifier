"""Check English Avengers: Doomsday listings in Salem once."""
import os
import re
import sys
import json
from dataclasses import dataclass, field
import requests

# ──────────────────────────────────────────────────────────────────────
# CONFIGURATION — edit these or set via env vars
# ──────────────────────────────────────────────────────────────────────
DATE = "20261217"
MOVIE = "Avengers: Doomsday"
EVENTS = {
    "ET00526289": "3D",
    "ET00439706": "2D",
    "ET00526287": "Infinity Vision 2D",
    "ET00526306": "Infinity Vision 3D",
}


def _env(name, default=""):
    """Return a stripped env value, or default when the variable is missing or blank."""
    value = (os.getenv(name) or "").strip()
    return value or default


# Full Slack incoming-webhook URL, including the secret path.
# Stored as a GitHub secret. Never commit it.
CHANNEL_SECRETS = {
    "Slack": ("SLACK_WEBHOOK_URL",),
    "Resend": ("RESEND_API_KEY", "RESEND_FROM_EMAIL", "RESEND_TO_EMAIL"),
}

STATE_FILE = "bms_state.json"

# ──────────────────────────────────────────────────────────────────────
# CONSTANTS
# ──────────────────────────────────────────────────────────────────────
TIME_PERIODS = {
    "morning":   (0, 1200),
    "afternoon": (1200, 1600),
    "evening":   (1600, 1900),
    "night":     (1900, 2400),
}

REGION_MAP = {
    "chennai":    ("CHEN",   "chennai",    "13.056", "80.206", "tf3"),
    "mumbai":     ("MUMBAI", "mumbai",     "19.076", "72.878", "te7"),
    "delhi-ncr":  ("NCR",    "delhi-ncr",  "28.613", "77.209", "ttn"),
    "delhi":      ("NCR",    "delhi-ncr",  "28.613", "77.209", "ttn"),
    "bengaluru":  ("BANG",   "bengaluru",  "12.972", "77.594", "tdr"),
    "bangalore":  ("BANG",   "bengaluru",  "12.972", "77.594", "tdr"),
    "hyderabad":  ("HYD",    "hyderabad",  "17.385", "78.487", "tep"),
    "kolkata":    ("KOLK",   "kolkata",    "22.573", "88.364", "tun"),
    "pune":       ("PUNE",   "pune",       "18.520", "73.856", "te2"),
    "kochi":      ("KOCH",   "kochi",      "9.932",  "76.267", "t9z"),
    # Salem, Tamil Nadu. BookMyShow's code is SALM; "SALEM" returns no theatres.
    "salem":      ("SALM",   "salem",      "11.677", "78.142", "tdp"),
}


# ─────────────────────────────────────���────────────────────────────────
# DATA
# ──────────────────────────────────────────────────────────────────────
@dataclass
class CatInfo:
    name: str
    price: str
    status: str

@dataclass
class ShowInfo:
    venue_code: str
    venue_name: str
    session_id: str
    date_code: str
    time: str
    time_code: str
    screen_attr: str
    availability: str = ""
    enabled: bool = True
    categories: list[CatInfo] = field(default_factory=list)

def resolve_region(slug):
    key = (slug or "").lower().strip()
    if key in REGION_MAP:
        return REGION_MAP[key]
    return (key.upper()[:6], key, "0", "0", "")


# ──────────────────────────────────────────────────────────────────────
# BMS API
# ──────────────────────────────────────────────────────────────────────
API_URL = (
    "https://in.bookmyshow.com/api/movies-data/v4/"
    "showtimes-by-event/primary-dynamic"
)


def fetch_bms(event_code, date_code, region_code, region_slug,
              lat, lon, geohash):
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/145.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": (
            f"https://in.bookmyshow.com/movies/"
            f"{region_slug}/buytickets/{event_code}/"
        ),
        "sec-ch-ua": '"Chromium";v="145", "Not:A-Brand";v="99"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"macOS"',
        "x-app-code": "WEB",
        "x-region-code": region_code,
        "x-region-slug": region_slug,
        "x-geohash": geohash,
        "x-latitude": lat,
        "x-longitude": lon,
        "x-location-selection": "manual",
        "x-lsid": "",
    }
    params = {
        "eventCode": event_code,
        "dateCode": date_code or "",
        "isDesktop": "true",
        "regionCode": region_code,
        "xLocationShared": "false",
        "memberId": "", "lsId": "", "subCode": "",
        "lat": lat, "lon": lon,
    }
    try:
        resp = requests.get(API_URL, headers=headers,
                            params=params, timeout=15)
        if resp.status_code == 200:
            return resp.json()
        print(f"  HTTP {resp.status_code}")
    except requests.RequestException as e:
        print(f"  Request failed: {e}")
    return None


# ──────────────────────────────────────────────────────────────────────
# PARSERS
# ──────────────────────────────────────────────────────────────────────
def parse_movie_info(data):
    info = {"name": "Unknown Movie", "language": ""}
    for w in data.get("data", {}).get("topStickyWidgets", []):
        if w.get("type") == "horizontal-text-list":
            for item in w.get("data", []):
                for row in item.get("leftText", {}).get("data", []):
                    for c in row.get("components", []):
                        if "•" in c.get("text", ""):
                            info["language"] = c["text"].strip()
    bs = data.get("data", {}).get("bottomSheetData", {})
    for w in bs.get("format-selector", {}).get("widgets", []):
        if w.get("type") == "vertical-text-list":
            for d in w.get("data", []):
                if d.get("styleId") == "bottomsheet-subtitle":
                    info["name"] = d.get("text", info["name"])
    return info


def parse_shows(data):
    shows = []
    for w in data.get("data", {}).get("showtimeWidgets", []):
        if w.get("type") != "groupList":
            continue
        for g in w.get("data", []):
            if g.get("type") != "venueGroup":
                continue
            for card in g.get("data", []):
                if card.get("type") != "venue-card":
                    continue
                addl = card.get("additionalData", {})
                vname = addl.get("venueName", "Unknown")
                vcode = addl.get("venueCode", "")

                for st in card.get("showtimes", []):
                    sa = st.get("additionalData", {})
                    date_code = str(
                        sa.get("showDateCode", "")
                        or sa.get("dateCode", "")
                    ).strip()
                    if not date_code and re.match(
                            r"^\d{8}", str(sa.get("showDateTime") or "")):
                        date_code = str(sa["showDateTime"])[:8]

                    show = ShowInfo(
                        venue_code=vcode,
                        venue_name=vname,
                        session_id=sa.get("sessionId", ""),
                        date_code=date_code,
                        time=st.get("title", ""),
                        time_code=str(sa.get("showTimeCode") or str(sa.get("showDateTime") or "")[8:]),
                        availability=str(sa.get("availStatus", "")),
                        enabled=not (st.get("isDisabled") or sa.get("isDisabled")
                                     or "disabled" in st.get("styleId", "").lower()),
                        screen_attr=(st.get("screenAttr", "")
                                     or sa.get("attributes", "")),
                    )
                    for cat in sa.get("categories", []):
                        ca = str(cat.get("availStatus", ""))
                        show.categories.append(CatInfo(
                            name=cat.get("priceDesc", ""),
                            price=cat.get("curPrice", "0"),
                            status=ca,
                        ))
                    shows.append(show)
    return shows


# ──────────────────────────────────────────────────────────────────────
# FILTERING
# ──────────────────────────────────────────────────────────────────────
def filter_shows(shows, theatre_filter, time_periods, date_codes):
    result = []
    kws = [k.strip().lower() for k in theatre_filter.split(",")
           if k.strip()] if theatre_filter else []
    periods = [p.strip().lower() for p in time_periods.split(",")
               if p.strip()] if time_periods else []
    dates_set = set(d.strip() for d in date_codes.split(",")
                    if d.strip()) if date_codes else set()

    for s in shows:
        # Theatre filter
        if kws:
            name_lower = s.venue_name.lower()
            if not any(k in name_lower for k in kws):
                continue

        # Date filter
        if dates_set and s.date_code not in dates_set:
            continue

        # Time period filter
        if periods:
            try:
                tc = int(s.time_code)
            except ValueError:
                tc = 0
            matched = False
            for p in periods:
                if p in TIME_PERIODS:
                    lo, hi = TIME_PERIODS[p]
                    if lo <= tc < hi:
                        matched = True
                        break
            if not matched:
                continue

        result.append(s)
    return result


# ──────────────────────────────────────────────────────────────────────
# STATE (for change detection between runs)
# ──────────────────────────────────────────────────────────────────────
def load_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


def is_open(show):
    available = {"1", "2", "3"}
    return (show.enabled and show.availability in available | {""}
            and any(cat.status in available for cat in show.categories))


def infinity(label):
    return bool(re.search(r"inf(?:inity|inite)?[\s-]*v(?:ision|sn)", str(label), re.I))


def collect():
    events = EVENTS.copy()
    groups = {}
    failed = False
    checked = set()
    while events:
        code = next(iter(events))
        fmt = events.pop(code)
        checked.add(code)
        data = fetch_bms(code, DATE, *resolve_region("salem"))
        if not data:
            failed = True
            continue
        info = parse_movie_info(data)
        body = data.get("data", {})
        if (info["name"] != MOVIE or not info["language"].startswith("English")
                or "showtimeWidgets" not in body):
            print(code, "Unexpected movie, language or response")
            failed = True
            continue
        selector = body.get("bottomSheetData", {}).get("format-selector", {})
        for widget in selector.get("widgets", []):
            if widget.get("text") != "English":
                continue
            for chip in widget.get("data", []):
                meta = chip.get("cta", {}).get("additionalData", {})
                other = meta.get("eventCode", "")
                if (meta.get("language") == "English" and re.fullmatch(r"ET\d+", other)
                        and other not in checked and other not in events):
                    events[other] = chip.get("title", "English")

        shows = parse_shows(data)
        print(code, fmt, len(shows), "Salem shows")
        if not shows and body.get("errors", {}).get("search", {}).get("errorCode") != "1a.6b.1103":
            print("Unrecognized empty response")
            failed = True
        for show in filter_shows(shows, "", _env("BMS_TIME"), DATE):
            premium = infinity(fmt) or infinity(show.screen_attr) or infinity(info["language"])
            rox = re.search(r"\bROX\b", show.venue_name, re.I)
            if not (premium or rox):
                continue
            if not re.fullmatch(r"(?:[01]?\d|2[0-3])[0-5]\d", show.time_code):
                print("Invalid show time", show.time)
                failed = True
                continue
            venue = show.venue_code or show.venue_name
            keys = ["rox"] if rox else []
            if premium:
                keys.append("iv:" + venue)
            for key in keys:
                groups.setdefault(key, []).append((show, code, fmt, premium))
    return groups, failed


def update(state, groups):
    """Keep independent earliest times, merging simultaneous ROX/IV alerts."""
    watches = state.setdefault("watches", {})
    pending = state.setdefault("pending", {})
    for key, entries in groups.items():
        show, code, fmt, premium = min(
            entries, key=lambda e: (int(e[0].time_code), not is_open(e[0]), not e[3]))
        time = int(show.time_code)
        old = watches.get(key, {})
        opened = is_open(show)
        if time > old.get("time", 2400):
            continue
        if time == old.get("time") and (old["open"] or not opened):
            continue
        watches[key] = {"time": time, "open": opened}
        # A newer alert supersedes any undelivered alert for this watch.
        for ident, item in list(pending.items()):
            if key in item["keys"]:
                item["keys"].remove(key)
                if not item["keys"]:
                    del pending[ident]
        ident = f"{code}:{show.venue_code or show.venue_name}:{time}:{opened}"
        status = "BOOKING OPEN" if opened else "SHOW LISTED - availability unconfirmed"
        label = f"Infinity Vision / {fmt}" if premium and not infinity(fmt) else fmt
        link = f"https://in.bookmyshow.com/movies/salem/avengers-doomsday/buytickets/{code}/{DATE}"
        text = (f"{status} | {MOVIE}\n{show.venue_name} | English {label}\n"
                f"17 Dec 2026 | {show.time} IST\n{link}")
        item = pending.setdefault(ident, {"text": text, "keys": [], "send": ["Slack", "Resend"]})
        item["keys"].append(key)


def deliver(channel, text):
    if any(not _env(name) for name in CHANNEL_SECRETS[channel]):
        print(channel, "delivery skipped due to missing configuration")
        return False
    try:
        if channel == "Slack":
            response = requests.post(_env("SLACK_WEBHOOK_URL"), json={"text": text}, timeout=15)
            ok = response.status_code == 200 and response.text.strip() == "ok"
        else:
            response = requests.post(
                "https://api.resend.com/emails",
                headers={"Authorization": "Bearer " + _env("RESEND_API_KEY")},
                json={"from": _env("RESEND_FROM_EMAIL"), "to": [_env("RESEND_TO_EMAIL")],
                      "subject": text.splitlines()[0], "text": text}, timeout=15)
            payload = response.json() if response.status_code == 200 else None
            ok = isinstance(payload, dict) and bool(payload.get("id"))
        print(channel, response.status_code, "accepted" if ok else "failed")
        return ok
    except (requests.RequestException, ValueError):
        print(channel, "delivery failed")
        return False


def flush(state, disabled=()):
    pending = state["pending"]
    for ident, item in list(pending.items()):
        for channel in item["send"].copy():
            if channel not in disabled and deliver(channel, item["text"]):
                item["send"].remove(channel)
        if not item["send"]:
            del pending[ident]
    return any(c not in disabled for item in pending.values() for c in item["send"])


def main():
    if sys.argv[1:] not in ([], ["--test"], ["--dry-run"]):
        raise SystemExit("Usage: main.py [--test | --dry-run]")
    if "--dry-run" in sys.argv:
        groups, failed = collect()
        print("Matching watches:", list(groups))
        return int(failed)
    channels = list(CHANNEL_SECRETS)
    if not any(_env(name) for name in CHANNEL_SECRETS["Resend"]):
        print("::warning::Resend is unconfigured. Only Slack alerts are active.")
        channels.remove("Resend")
    missing = [name for c in channels for name in CHANNEL_SECRETS[c] if not _env(name)]
    if missing:
        print("Missing:", ", ".join(missing))
        if all(any(name in missing for name in names) for names in CHANNEL_SECRETS.values()):
            return 1
    if "--test" in sys.argv:
        return int(not all([deliver(c, "TEST | Avengers: Doomsday - Salem notification test")
                            for c in channels]))
    groups, failed = collect()
    state = load_state()
    if state.get("target") != DATE:
        state = {"target": DATE}
    update(state, groups)
    pending = flush(state, CHANNEL_SECRETS.keys() - set(channels))
    save_state(state)
    return int(failed or pending or bool(missing))


if __name__ == "__main__":
    sys.exit(main())
