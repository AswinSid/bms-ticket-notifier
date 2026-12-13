"""Read-only, single-screen monitor for the Salem checker."""
import ctypes
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time

LOG = Path(os.environ["LOCALAPPDATA"]) / "BMS-Salem-20261217" / "checks.log"
ESC = "\033["
CYAN, GOLD, GREEN, RED, WHITE, MUTED = 81, 221, 84, 210, 255, 246


def parse(lines):
    rows = []
    for line in lines:
        if len(line) < 20 or line[10] != "T":
            continue
        stamp, msg = line[:19], line[20:].strip()
        if msg.startswith("Starting check"):
            row = dict(stamp=stamp, fmt="Test" if "True" in msg else "-",
                       count="-", hits=None, status="Checking", slack=0)
            rows.append(row)
        if not rows:
            continue
        row = rows[-1]
        row["stamp"] = stamp
        fmt = re.fullmatch(r"ET\d+ (.+) (\d+) Salem shows", msg)
        if fmt:
            row["fmt"], row["count"] = fmt.groups()
        elif msg.startswith("Matches "):
            try:
                row["hits"] = json.loads(msg[8:])
            except ValueError:
                pass
        elif msg.startswith("Matching watches: none"):
            row["hits"] = []
        elif msg.startswith("Slack 200 accepted"):
            row["slack"] += 1
        elif "cooldown" in msg or "paused for" in msg:
            row["status"] = "Paused"
        elif msg.startswith("HTTP "):
            row["status"] = msg
        elif msg.startswith("Check failed"):
            row["status"] = "Failed"
        elif msg.startswith("Exit ") and row["status"] == "Checking":
            row["status"] = "OK" if msg == "Exit 0" else "Failed"
    return rows


def detail(hits):
    if not hits:
        return "No match" if hits == [] else "-"
    first = min(hits, key=lambda h: (not h["bookable"], not h["rox"], not h["iv"]))
    name = "ROX" if first["rox"] else first["venue"].split(":")[0][:14]
    extra = f" +{len(hits)-1}" if len(hits) > 1 else ""
    return f"{name} {first['time']}{extra}"


def render(rows, now, width, height):
    width = max(30, min(width - 2, 112))
    out = []

    def line(text="", color=WHITE, bold=False):
        text = "".join(c for c in text if c.isprintable())[:width]
        out.append(f"{ESC}{'1;' if bold else ''}38;5;{color}m {text}{ESC}0m")

    last = rows[-1] if rows else None
    age = max(0, int((now-datetime.fromisoformat(last["stamp"])).total_seconds())) if last else 999
    status = "STALE" if age > 150 else last["status"]
    color = {"OK": GREEN, "Checking": CYAN, "Paused": GOLD}.get(status, RED)
    line(f"AVENGERS: DOOMSDAY   /   SALEM    17 DEC 2026   ENGLISH", CYAN, True)
    line(f"{status.upper():<10} {now:%d %b  %H:%M:%S} IST    Last update {age}s ago" if last else "Waiting for first check", color, True)
    line("=" * width, CYAN)
    latest = {}
    for r in rows:
        if r["fmt"] not in ("-", "Test"):
            latest[r["fmt"]] = r
    for fmt in ("Infinity Vision 3D", "Infinity Vision 2D", "3D", "2D"):
        r = latest.get(fmt)
        iv = fmt.startswith("Infinity")
        label = "ROX  /  " + fmt
        result, shade, checked = "Awaiting check", MUTED, "--:--:--"
        if r:
            checked = r["stamp"][11:]
            if (now - datetime.fromisoformat(r["stamp"])).total_seconds() > 600:
                result, shade = "Out of date", RED
            elif r["hits"] is not None:
                hits = [h for h in r["hits"] if h["rox"]]
                if hits:
                    h = next((h for h in hits if h["bookable"]), hits[0])
                    result = ("BOOK NOW  " if h["bookable"] else "LISTED  ") + h["time"]
                    shade = GREEN if h["bookable"] else GOLD
                else:
                    result, shade = "No listing", WHITE
            else:
                result = r["status"] if r["status"] != "OK" else "No details"
        if iv and shade == WHITE:
            shade = CYAN
        line(f"{label:<29}{result:<24} {checked}", shade, iv)
    line("-" * width, MUTED)
    line("RECENT CHECKS    /    Newest first    /    Salem totals include all venues", CYAN, True)
    line("TIME       ENGLISH FORMAT       SALEM   RESULT      MATCH / SLACK", WHITE, True)
    for r in reversed(rows[-max(1, height-13):]):
        hits = r["hits"]
        result = r["status"]
        if result == "OK" and hits:
            result = "BOOK NOW" if any(h["bookable"] for h in hits) else "LISTED"
        shade = {"OK": WHITE, "Checking": CYAN, "BOOK NOW": GREEN,
                 "LISTED": GOLD, "Paused": GOLD}.get(result, RED)
        if r is last and result == "OK":
            shade = CYAN
        extra = f"  Slack x{r['slack']}" if r["slack"] else ""
        line(f"{r['stamp'][11:]}   {r['fmt'][:20]:<20} {r['count']:>4}    {result:<12}{detail(hits)}{extra}", shade, bool(hits))
    line("-" * width, MUTED)
    line("1 format/min   |   All Salem Infinity Vision   |   Ctrl+C closes viewer only", CYAN)
    return ESC+"H"+(ESC+"K\n").join(out[:height-1])+ESC+"K"+ESC+"J"


def main():
    kernel = ctypes.windll.kernel32
    kernel.SetConsoleTitleW("BMS LIVE | Salem | Avengers: Doomsday")
    handle = kernel.GetStdHandle(-11)
    mode = ctypes.c_ulong()
    kernel.GetConsoleMode(handle, ctypes.byref(mode))
    kernel.SetConsoleMode(handle, mode.value | 4)
    sys.stdout.write(ESC+"?25l"+ESC+"2J")
    version, rows = None, []
    try:
        while datetime.now() < datetime(2026, 12, 18):
            try:
                changed = LOG.stat().st_mtime_ns
                if version != changed:
                    rows = parse(LOG.read_text(encoding="utf-8-sig", errors="replace").splitlines()[-500:])
                    version = changed
            except OSError:
                pass
            sys.stdout.write(render(rows, datetime.now(), *shutil.get_terminal_size()))
            sys.stdout.flush()
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write(ESC+"?25h"+ESC+"0m\n")


if __name__ == "__main__":
    main()
