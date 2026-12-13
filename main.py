"""Check English Avengers: Doomsday listings in Salem once."""
import os
from datetime import datetime
import re
import sys
import time
import json
from pathlib import Path
from dataclasses import dataclass, field
import requests

# ──────────────────────────────────────────────────────────────────────
# CONFIGURATION — edit these or set via env vars
# ──────────────────────────────────────────────────────────────────────
ROX_NAMES = json.loads(Path(__file__).with_name("rox.json").read_text(encoding="utf8"))
ROX_ALIASES = {name.casefold(): key for key, name in ROX_NAMES.items()}
DATE = "20261217"
LATER = ("20261218", "20261219", "20261220")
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


STATE_FILE = _env("BMS_STATE_FILE", "bms_state.json")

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
    auditorium: str = ""


def auditorium(st):
    """Only trust explicit labels. Two ROX auditoriums share each sound system."""
    sources = (st.get("additionalData", {}), st)
    name = ""
    for source in sources:
        for field in ("screenNumber", "screenNo", "audiNumber", "audiNo",
                      "screenName", "audiName", "auditoriumName", "screenAttr", "attributes"):
            value = str(source.get(field) or "").strip()
            named = re.fullmatch(r"(?:screen\s*[-: ]*)?([a-z]+)(?:\s*[-|/]\s*.*)?", value, re.I)
            if named and named[1].casefold() in ROX_ALIASES:
                return ROX_ALIASES[named[1].casefold()]
            match = re.search(r"\b(?:screen|audi(?:torium)?|hall)\s*[-:#]?\s*0?([1-4])\b", value, re.I)
            if match:
                return "Screen " + match[1]
            if field not in ("screenAttr", "attributes") and re.fullmatch("0?[1-4]", value):
                return "Screen " + value[-1]
            if (field.endswith("Name") and value and not re.search(
                    r"dolby|atmos|7\.1|infinity|[24]k|^[23]d$", value, re.I)):
                name = value[:40]
    return name


def is_rox(show):
    return show.venue_code == "RDTS" or bool(re.search(r"\bROX\b", show.venue_name, re.I))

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


class AccessPaused(Exception):
    pass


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
                            params=params, timeout=15, allow_redirects=False)
        if resp.status_code == 200:
            return resp.json()
        print(f"  HTTP {resp.status_code}")
        if resp.status_code in (403, 429):
            delay = resp.headers.get("Retry-After", "")
            raise AccessPaused(max(1800, int(delay) if delay.isdigit() else 0))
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
                        auditorium=auditorium(st),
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
    with open(STATE_FILE + ".tmp", "w") as f:
        json.dump(state, f, indent=2)
    os.replace(STATE_FILE + ".tmp", STATE_FILE)


def is_open(show):
    available = {"1", "2", "3"}
    return (show.enabled and show.availability in available | {""}
            and any(cat.status in available for cat in show.categories))


def infinity(label):
    return bool(re.search(r"inf(?:inity|inite)?[\s-]*v(?:ision|sn)", str(label), re.I))


def next_scan(state, today):
    later = [day for day in LATER if day >= today]
    if not later:
        return None
    # Separate cursors prevent the four formats from locking to the same date.
    if today <= DATE and state.get("primary_runs", 0) < 4:
        state["primary_runs"] = state.get("primary_runs", 0) + 1
        return DATE, state.setdefault("rotation", {})
    state["primary_runs"] = 0
    day = min(later, key=lambda d: state.get("last_scan", {}).get(d, 0))
    state["scan_number"] = state.get("scan_number", 0) + 1
    state.setdefault("last_scan", {})[day] = state["scan_number"]
    return day, state.setdefault("later_rotations", {}).setdefault(day, {})


def collect(rotation=None, day=DATE):
    events = EVENTS.copy() if rotation is None else rotation
    if not events:
        events.update(EVENTS)
    groups = {}
    failed = False
    checked = set()
    while events and (rotation is None or not checked):
        code = next(iter(events))
        fmt = events.pop(code)
        checked.add(code)
        if rotation is not None:
            events[code] = fmt
        data = fetch_bms(code, day, *resolve_region("salem"))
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
        for show in filter_shows(shows, "", _env("BMS_TIME") if day == DATE else "", day):
            premium = infinity(fmt) or infinity(show.screen_attr) or infinity(info["language"])
            rox = is_rox(show)
            if not (premium or rox):
                continue
            if not re.fullmatch(r"(?:[01]?\d|2[0-3])[0-5]\d", show.time_code):
                print("Invalid show time", show.time)
                failed = True
                continue
            venue = show.venue_code or show.venue_name
            if day in LATER:
                session = show.session_id or f"{show.time_code}:{show.auditorium}"
                groups.setdefault(f"once:{day}:{venue}:{code}:{session}", []).append(
                    (show, code, fmt, premium))
                continue
            room = ":" + show.auditorium.casefold() if rox and show.auditorium else ""
            keys = ["rox" + room] if rox else []
            if premium:
                keys.append("iv:" + venue + room)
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
        once = show.date_code in LATER
        if once and old:
            continue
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
        ident = f"{code}:{show.venue_code or show.venue_name}:{show.auditorium}:{time}:{opened}"
        if once:
            ident = key
        status = "BOOKING OPEN" if opened else "SHOW LISTED - availability unconfirmed"
        label = f"Infinity Vision / {fmt}" if premium and not infinity(fmt) else fmt
        link = f"https://in.bookmyshow.com/movies/salem/avengers-doomsday/buytickets/{code}/{show.date_code}"
        room = (show.auditorium or "Screen not specified") if is_rox(show) else ""
        if room in ROX_NAMES:
            room += f" ({ROX_NAMES[room]}, reported)"
        if room and isinstance(show.screen_attr, str) and show.screen_attr and room != show.screen_attr:
            room += " / " + show.screen_attr
        venue = show.venue_name + (" | " + room if room else "")
        text = (f"{status} | {MOVIE}\n{venue} | English {label}\n"
                f"{show.date_code[-2:]} Dec 2026 | {show.time} IST\n{link}")
        item = pending.setdefault(ident, {"text": text, "keys": []})
        if once:
            item["copies"] = 1
        item["keys"].append(key)


def deliver(text):
    try:
        response = requests.post(_env("SLACK_WEBHOOK_URL"), json={"text": text},
                                 timeout=15, allow_redirects=False)
        ok = response.status_code == 200 and response.text.strip() == "ok"
        print("Slack", response.status_code, "accepted" if ok else "failed")
        return ok
    except requests.RequestException:
        print("Slack delivery failed")
        return False


def notify(item):
    if item.get("copies") == 1:
        return deliver(item["text"])
    start = item.get("sent", 0)
    for index in range(start, 3):
        if index > start:
            time.sleep(5)
        if not deliver(f"[{index + 1}/3] {item['text']}"):
            return False
        item["sent"] = index + 1
    return True


def flush(state):
    pending = state["pending"]
    singles = 0
    for ident, item in sorted(pending.items(), key=lambda pair: pair[1].get("copies") == 1):
        if item.get("copies") == 1:
            if singles:
                time.sleep(1)
            singles += 1
        if notify(item):
            del pending[ident]
    return bool(pending)


def main():
    if sys.argv[1:] not in ([], ["--test"], ["--dry-run"], ["--rotate"]):
        raise SystemExit("Usage: main.py [--test | --dry-run | --rotate]")
    if "--dry-run" in sys.argv:
        try:
            groups, failed = collect()
        except AccessPaused:
            return 1
        print("Matching watches:", list(groups))
        return int(failed)
    if not _env("SLACK_WEBHOOK_URL"):
        print("Missing SLACK_WEBHOOK_URL")
        return 1
    if "--test" in sys.argv:
        return int(not notify({"text": "TEST | Avengers: Doomsday - Salem notification test"}))
    state = load_state()
    if state.get("target") != DATE:
        state = {"target": DATE}
    groups, failed = {}, False
    if time.time() < state.get("pause_until", 0):
        print("BookMyShow cooldown in effect")
    else:
        try:
            scan = next_scan(state, datetime.now().strftime("%Y%m%d")) if "--rotate" in sys.argv else (DATE, None)
            if scan is None:
                return 0
            day, rotation = scan
            print("Scan date", day)
            groups, failed = collect(rotation, day)
            if not failed:
                # Log one record per screening, even when two watches match.
                matches = {}
                for entries in groups.values():
                    for show, code, fmt, premium in entries:
                        ident = (code, show.venue_name, show.auditorium, show.session_id, show.time_code)
                        matches[ident] = dict(venue=show.venue_name, time=show.time,
                                              rox=is_rox(show), screen=show.auditorium,
                                              hhmm=int(show.time_code), attr=show.screen_attr,
                                              iv=premium, bookable=is_open(show))
                print("Matches", json.dumps(list(matches.values())))
        except AccessPaused as exc:
            state["pause_until"] = time.time() + exc.args[0]
            print("BookMyShow paused for", exc.args[0], "seconds")
            failed = True
    update(state, groups)
    pending = flush(state)
    save_state(state)
    return int(failed or pending)


if __name__ == "__main__":
    sys.exit(main())
