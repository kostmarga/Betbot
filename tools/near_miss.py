"""Έλεγχος «στο τσακ»: πόσο κοντά στη γραμμή έπεσαν τα σκέλη (κόρνερ/κάρτες/γκολ/πόντοι/παίκτες) και αν οι πιθανότητες βγαίνουν σωστές.

Χρήση: python tools/near_miss.py <βάση.sqlite> [--days N]     (η πραγματική βάση: git show origin/data:data/betbot.sqlite.gz | gunzip > βάση)
Τυπώνει:
  1) ανά αγορά: νίκες vs πιθανότητα που έδωσε το bot, και πόσα χαμένα/κερδισμένα σκέλη ήταν «στο τσακ» (απόσταση από τη γραμμή ≤ 1 μονάδα)
  2) βαθμονόμηση ανά αγορά × ζώνη πιθανότητας με z = (νίκες − αναμενόμενες)/√Σp(1−p)
  3) τα χαμένα σκέλη των τελευταίων N ημερών με πραγματική τιμή vs γραμμή, ώστε να φαίνεται αν ήταν «στο τσακ» ή μακριά
Μετράει μοναδικά κριθέντα σκέλη (ίδιο σκέλος σε πολλά δελτία = ένα)· περιλαμβάνει και τα κρυφά (shadow) ταμεία.
Σημείωση: σε ακέραιες γραμμές (γκολ, κάρτες) ένα χαμένο «με 1 διαφορά» είναι φυσιολογικό· το ζητούμενο είναι η σύγκριση με την πιθανότητα."""
from __future__ import annotations

import collections
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from betbot.db import DB  # noqa: E402

COUNT = ("OU", "TOTAL", "CORNERS", "CARDS", "THROWINS", "PLAYER")


def unique_legs(db):
    seen = {}
    for s in db.slips():
        for l in s["legs"]:
            if l.get("result") in ("won", "lost"):
                seen.setdefault((l["match_id"], l["market"], l["selection"], l.get("line")), l)
    return list(seen.values())


def actual(db, l):
    m = db.get_match(l["match_id"])
    if not m:
        return None
    M = l["market"]
    if M in ("OU", "TOTAL"):
        if m["home_score"] is None or m["away_score"] is None:      # ο αγώνας δεν έχει τελειώσει (ή ακυρώθηκε)
            return None
        return m["home_score"] + m["away_score"]
    if M in ("CORNERS", "CARDS", "THROWINS"):
        col = {"CORNERS": "corners", "CARDS": "yellow", "THROWINS": "throw_ins"}[M]
        ts = db.team_stats_for_match(l["match_id"])
        if not ts or any(r[col] is None for r in ts):
            return None
        v = sum(r[col] for r in ts)
        return v + 2 * sum((r["red"] or 0) for r in ts) if M == "CARDS" else v
    if M == "PLAYER":
        p, pr = l["selection"].split("|")
        col = {"SOT": "sot", "SHOTS": "shots", "FOULS": "fouls", "CARD": "yellow", "GOAL": "goals"}[pr]
        r = [x for x in db.player_stats_for_event(l["match_id"]) if x["player"] == p]
        return r[0][col] if r else None
    return None


def margin(l, v):
    """θετικό = κέρδισε με τόση διαφορά, αρνητικό = έχασε με τόση."""
    over = True if l["market"] == "PLAYER" else l["selection"] == "OVER"
    return (v - l["line"]) if over else (l["line"] - v)


def band(p):
    return "<60" if p < .6 else "60-70" if p < .7 else "70-80" if p < .8 else "80+"


def main(argv):
    path = argv[1]
    days = int(argv[argv.index("--days") + 1]) if "--days" in argv else 8
    db = DB(path)
    legs = unique_legs(db)
    rows = []
    for l in legs:
        if l["market"] in COUNT and l.get("line") is not None:
            v = actual(db, l)
            if v is not None:
                rows.append((l, v, margin(l, v)))
    print(f"Μοναδικά κριθέντα σκέλη: {len(legs)} · με πραγματική τιμή: {len(rows)}\n")
    print("== 1) «στο τσακ» ανά αγορά (L = χαμένα, W = κερδισμένα· ποσοστό με απόσταση ≤1 από τη γραμμή)")
    by = collections.defaultdict(list)
    for l, v, mg in rows:
        by[(l["market"], l["selection"] if l["market"] != "PLAYER" else "OVER")].append((l, mg))
    for k, v in sorted(by.items()):
        w = [x for x in v if x[0]["result"] == "won"]
        lo = [x for x in v if x[0]["result"] == "lost"]
        ap = sum((x[0].get("p_base") or x[0].get("p") or 0) for x in v) / len(v)
        near = lambda S: f"{sum(1 for x in S if abs(x[1]) <= 1) / len(S):.0%}" if S else "–"
        print(f"{k[0]:9}{k[1]:6} n={len(v):3} νίκες={len(w) / len(v):4.0%} πιθ.={ap:4.0%} | L={len(lo):3} στο τσακ={near(lo):>4} | W={len(w):3} στο τσακ={near(w):>4}")
    print("\n== 2) βαθμονόμηση (μόνο ομάδες n≥15· |z|≥1.5 = ύποπτο, δεν αρκεί από μόνο του)")
    agg = collections.defaultdict(lambda: [0, 0, 0.0, 0.0])
    for l in legs:
        p = l.get("p_base") or l.get("p")
        if not p:
            continue
        g = l["market"] + ("-" + l["selection"] if l["market"] in ("OU", "TOTAL", "CORNERS", "CARDS") else "")
        for key in ((g, band(p)), (g, "όλα"), ("ΟΛΑ", band(p))):
            a = agg[key]
            a[0] += 1; a[1] += l["result"] == "won"; a[2] += p; a[3] += p * (1 - p)
    for key, (n, w, e, v) in sorted(agg.items()):
        if n >= 15:
            z = (w - e) / math.sqrt(v) if v else 0
            flag = "  <<<" if abs(z) >= 1.5 else ""
            print(f"{key[0]:15}{key[1]:6} n={n:4} νίκες={w / n:5.1%} αναμ.={e / n:5.1%} z={z:+.1f}{flag}")
    print(f"\n== 3) χαμένα σκέλη τελευταίων {days} ημερών (πραγματικό vs γραμμή)")
    import datetime
    cut = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)).strftime("%Y-%m-%d")
    for l, v, mg in sorted(rows, key=lambda r: (db.get_match(r[0]["match_id"]) or {"kickoff": ""})["kickoff"]):
        m = db.get_match(l["match_id"])
        if m["kickoff"] >= cut and l["result"] == "lost":
            tag = "ΣΤΟ ΤΣΑΚ" if abs(mg) <= 1 else "μακριά"
            print(f"{m['kickoff'][:10]} {l['label'][:36]:36} p={(l.get('p_base') or l.get('p') or 0):.0%} πραγματικό={v} γραμμή={l['line']} {l['selection'] if l['market'] != 'PLAYER' else ''} απόσταση={mg:+.1f} {tag}")


if __name__ == "__main__":
    main(sys.argv)
