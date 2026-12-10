"""Τρέχει τους ελέγχους ποιότητας και γράφει μία σύνοψη (10/12/2026): walk-forward μάθησης + CLV ανά αγορά/λίγκα.
Χρήση:  python tools/daily_metrics.py [data/betbot.sqlite] [docs/metrics.txt]
Δουλεύει σε αντίγραφο της βάσης· αν ένας έλεγχος αποτύχει, γράφει το λόγο και συνεχίζει (δεν σπάει ποτέ)."""
import datetime as dt
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
db = sys.argv[1] if len(sys.argv) > 1 else "data/betbot.sqlite"
out = Path(sys.argv[2] if len(sys.argv) > 2 else "docs/metrics.txt")
parts = [f"BetBot μετρικές — {dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M} UTC\n"]
for title, script, extra in (("Μάθηση: walk-forward", "walk_forward.py", ["0.5", "0.7"]), ("CLV ανά αγορά/λίγκα", "clv_breakdown.py", [])):
    parts.append(f"== {title} ==")
    try:
        r = subprocess.run([sys.executable, "-I", str(root / script), db, *extra], capture_output=True, text=True, timeout=600)
        parts.append((r.stdout or "").strip() or f"(χωρίς έξοδο, κωδικός {r.returncode}: {(r.stderr or '').strip()[-300:]})")
    except Exception as e:                                     # ποτέ δεν σπάει το ημερήσιο
        parts.append(f"(απέτυχε: {e})")
    parts.append("")
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text("\n".join(parts), encoding="utf-8")
print(f"Γράφτηκε {out}")
