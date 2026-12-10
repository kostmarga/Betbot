"""CLV ανά αγορά και ανά λίγκα (10/12/2026) — σε αντίγραφο της βάσης.
CLV έναντι κλεισίματος Stoiximan (ή της καλύτερης διαθέσιμης πηγής) και έναντι δίκαιης τιμής κλεισίματος Pinnacle.
Η ίδια επιλογή σε πολλά δελτία μετράει μία φορά. Χρήση:  python tools/clv_breakdown.py [data/betbot.sqlite]"""
import datetime as dt
import shutil
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from betbot import insights
from betbot.clv import parse_iso, pinnacle_close_fair
from betbot.db import DB

src = sys.argv[1] if len(sys.argv) > 1 else "data/betbot.sqlite"
tmp = Path(tempfile.mkdtemp()) / "copy.sqlite"
shutil.copy(src, tmp)
db = DB(str(tmp))
now = dt.datetime.now(dt.timezone.utc)
by_m, by_l = defaultdict(list), defaultdict(list)
seen, hc = set(), {}
for sl in db.slips():
    if str(sl.get("list_name") or "").startswith(("fair_", "shadow_")):
        continue
    for leg in sl["legs"]:
        m = db.get_match(leg["match_id"])
        if not m or not leg.get("odds"):
            continue
        key = (leg["match_id"], leg["market"], leg["selection"], leg.get("line"))
        ko = parse_iso(m["kickoff"])
        if key in seen or ko > now:
            continue
        h = hc.setdefault(leg["match_id"], db.odds_history_for(leg["match_id"]))
        last = {}
        for r in h:
            if (r["market"], r["selection"], r["line"]) == (leg["market"], leg["selection"], leg.get("line")) and parse_iso(r["fetched_at"]) <= ko:
                last[r["source"]] = r["price"]
        if not last:
            continue
        seen.add(key)
        close = last.get("stoiximan") or max(last.values())
        fp = pinnacle_close_fair(h, leg["market"], leg.get("line"), leg["selection"], ko)
        row = (leg["odds"] / close - 1, leg["odds"] * fp - 1 if fp else None)
        by_m[insights.grp(leg)].append(row)
        by_l[leg.get("league_name") or leg.get("league") or "?"].append(row)


def show(title, d, min_n):
    print(f"\n{title}  (n ≥ {min_n})   [CLV έναντι κλεισίματος | έναντι δίκαιης Pinnacle]")
    for k, rows in sorted(d.items(), key=lambda x: -len(x[1])):
        if len(rows) < min_n:
            continue
        a = sum(r[0] for r in rows) / len(rows)
        f = [r[1] for r in rows if r[1] is not None]
        fs = f"{sum(f) / len(f) * 100:+.1f}% (n={len(f)})" if f else "—"
        print(f"  {k:<28} n={len(rows):>4}  {a * 100:+.1f}%  |  {fs}")


show("Ανά αγορά", by_m, 10)
show("Ανά λίγκα", by_l, 20)
