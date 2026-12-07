"""Πυλωρός του live workflow: παίζει (ή ξεκινά σε λίγο) κάποιος αγώνας δελτίου; Αν όχι, το live τρέξιμο τελειώνει αμέσως.

Διαβάζει `live_windows` από docs/last_run.json (το γράφει το «BetBot daily»). Exit 0 = τρέξε live, exit 1 = παράλειψε.
Αν λείπει το αρχείο ή το πεδίο (παλιά έκδοση) -> τρέχει (ασφαλής προεπιλογή). Χρήση: python -m betbot.livegate [last_run.json]
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone


def _t(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def should_run(windows, now: datetime) -> tuple[bool, str]:
    if windows is None:
        return True, "δεν υπάρχουν παράθυρα αγώνων (παλιά καταγραφή): τρέχει"
    for a, b in windows:
        if _t(a) <= now <= _t(b):
            return True, f"παίζει αγώνας δελτίου ({_t(a):%H:%M}–{_t(b):%H:%M} UTC)"
    return False, "κανένας αγώνας δελτίου δεν παίζει τώρα: παράλειψη"


def main(argv=None) -> int:
    path = (argv or sys.argv[1:] or ["docs/last_run.json"])[0]
    try:
        with open(path, encoding="utf-8") as f:
            windows = json.load(f).get("live_windows")
    except (OSError, ValueError):
        windows = None
    go, why = should_run(windows, datetime.now(timezone.utc))
    print(("ΤΡΕΧΕΙ: " if go else "ΠΑΡΑΛΕΙΨΗ: ") + why)
    return 0 if go else 1


if __name__ == "__main__":
    sys.exit(main())
