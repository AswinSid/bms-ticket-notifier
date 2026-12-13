"""Read-only viewer. Closing this window leaves Windows Task Scheduler running."""
import ctypes
from datetime import datetime
import os
from pathlib import Path
import time

log = Path(os.environ["LOCALAPPDATA"]) / "BMS-Salem-20261217" / "checks.log"
title = "BMS LIVE | Salem | Avengers: Doomsday"
ctypes.windll.kernel32.SetConsoleTitleW(title)
print("  AVENGERS: DOOMSDAY    |    SALEM    |    17 DEC 2026    |    ENGLISH")
print("  ROX + Infinity Vision at all Salem cinemas   /   Slack #ticket-alerts")
print("  One format per minute. Closing this viewer does not stop the checker.")
print("  Times in local laptop time (IST). Salem totals include other cinemas.\n")
offset = 0
stamp = ""
stale = False
while datetime.now() < datetime(2026, 12, 18):
    if not log.exists():
        time.sleep(1)
        continue
    with log.open(encoding="utf-8-sig", errors="replace") as stream:
        stream.seek(offset)
        lines = stream.readlines()
        if not offset:
            lines = lines[-18:]
        offset = stream.tell()
    for line in lines:
        line = line.strip()
        if len(line) > 19 and line[10] == "T":
            stamp, line = line[:19].replace("T", " "), line[20:]
        if not stamp or line.startswith("Starting check"):
            continue
        if line == "Exit 0":
            line = "OK"
        print(f"  {stamp}   |   {line}", flush=True)
    late = time.time() - log.stat().st_mtime > 150
    if late and not stale:
        print(f"  {datetime.now():%Y-%m-%d %H:%M:%S}   |   WARNING: No updates in 150 seconds", flush=True)
    stale = late
    time.sleep(1)
