"""Προσομοίωση «αν ανεβάσουμε το ελάχιστο όριο πιθανότητας ανά σκέλος»: ποσοστό νικών, μέση απόδοση, ROI ως μονό και πιθανότητα νίκης 2 σκελών.

Χρήση: python tools/threshold_sim.py <βάση.sqlite>     (η πραγματική βάση: git show origin/data:data/betbot.sqlite.gz | gunzip > βάση)
Μοναδικά κριθέντα σκέλη (και κρυφά ταμεία)· πιθανότητα = p_base (πριν τη διόρθωση μάθησης). Το ROI ως μονό υπολογίζεται μόνο όπου υπάρχει απόδοση.
ΠΡΟΣΟΧΗ: το σωστό κριτήριο δεν είναι το ποσοστό νικών ανά σκέλος αλλά το ποσοστό νικών δελτίου ΣΕ ΣΤΑΘΕΡΗ ΣΥΝΟΛΙΚΗ ΑΠΟΔΟΣΗ (βλ. τελευταίο μέρος): πιο ψηλό όριο = μικρότερες αποδόσεις = περισσότερα σκέλη για την ίδια απόδοση."""
from __future__ import annotations

import collections
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from betbot.db import DB  # noqa: E402


def grp(l):
    m = l["market"]
    if m in ("OU", "TOTAL"):
        return "Over/Under γκολ-πόντοι"
    if m in ("1X2", "ML", "DC", "SPREAD"):
        return "Αποτέλεσμα"
    return m


def main(path):
    db = DB(path)
    seen = {}
    for s in db.slips():
        if str(s["slip_id"]).startswith("legacy"):
            continue
        for l in s["legs"]:
            if l.get("result") in ("won", "lost"):
                seen.setdefault((l["match_id"], l["market"], l["selection"], l.get("line")), l)
    by = collections.defaultdict(list)
    for l in seen.values():
        p = l.get("p_base") or l.get("p")
        if p:
            by[grp(l)].append((p, l["result"] == "won", l.get("odds") or l.get("fair_odds") or 0))
    by["ΟΛΑ"] = [x for k, v in list(by.items()) for x in v]
    print(f"{'ομάδα':24}{'όριο':>6}{'n':>5}{'μένουν':>8}{'νίκες':>7}{'αναμ.':>7}{'μέση απόδ.':>11}{'ROI μονό':>9}")
    for g, v in sorted(by.items(), key=lambda kv: -len(kv[1])):
        if len(v) < 60 and g != "ΟΛΑ":
            continue
        for t in (.60, .65, .70, .75, .80):
            q = [x for x in v if x[0] >= t]
            if len(q) < 20:
                continue
            w = sum(x[1] for x in q) / len(q)
            e = sum(x[0] for x in q) / len(q)
            od = [x[2] for x in q if x[2]]
            mo = sum(od) / len(od) if od else 0
            roi = sum((x[2] - 1 if x[1] else -1) for x in q if x[2]) / max(1, len(od))
            print(f"{g:24}{t:6.2f}{len(q):5}{len(q) / len(v):8.0%}{w:7.0%}{e:7.0%}{mo:11.2f}{roi:9.0%}")
    print("\n== Δελτίο σε ΣΤΑΘΕΡΗ συνολική απόδοση ~1,85–2,15 (ανεξάρτητα σκέλη, μέση απόδοση/νίκες του ορίου)")
    v = by["ΟΛΑ"]
    for t in (.60, .65, .70, .75):
        q = [x for x in v if x[0] >= t and x[2]]
        if len(q) < 20:
            continue
        w = sum(x[1] for x in q) / len(q)
        o = sum(x[2] for x in q) / len(q)
        for n in (2, 3, 4):
            tot = o ** n
            if 1.8 <= tot <= 2.4:
                print(f"  όριο {t:.2f}: {n} σκέλη @ {tot:.2f} → νίκη δελτίου {w ** n:.0%} · αναμενόμενη απόδοση ανά 1€: {w ** n * tot:.2f}€")


if __name__ == "__main__":
    main(sys.argv[1])
