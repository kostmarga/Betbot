"""Τεστ κόρνερ/καρτών με ΠΡΑΓΜΑΤΙΚΕΣ αποδόσεις Stoiximan (από το OddsPapi, αποθηκευμένες στη βάση από 16/11/2026).

Χρήση: python tools/stoiximan_counts_test.py <βάση.sqlite> > docs/stoiximan_counts_test.txt
        (η πραγματική βάση: git show origin/data:data/betbot.sqlite.gz | gunzip > βάση)
Για κάθε ολοκληρωμένο αγώνα με τιμές κόρνερ/καρτών: τιμή κλεισίματος = τελευταία τιμή πριν την έναρξη (odds_history)· πιθανότητα της αγοράς = χωρίς το
περιθώριο (Over/Under ίδιας γραμμής)· πιθανότητα μοντέλου = ΑΚΡΙΒΩΣ το betbot/models/counts.py εκπαιδευμένο ΜΟΝΟ με αγώνες πριν από την ημέρα του αγώνα.
Τρία ερωτήματα:
  1) Ποιος προβλέπει καλύτερα, το μοντέλο ή η αγορά (Brier / log-loss);
  2) Αν παίζαμε τις πλευρές που διαλέγει το bot (p ≥ όριο) στην τιμή του Stoiximan, ποιο το ROI;
  3) Αν παίζαμε μόνο όπου το μοντέλο διαφέρει από την αγορά (edge ≥ e), ποιο το ROI;
ΠΡΟΣΟΧΗ: μικρό δείγμα (αγώνες από 16/11), άρα τα ROI έχουν μεγάλο σφάλμα — δίνεται ± 1 τυπικό σφάλμα και ο αριθμός στοιχημάτων."""
from __future__ import annotations

import math
import os
import sys
from collections import defaultdict
from datetime import timedelta

import numpy as np
import yaml

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from betbot.db import DB  # noqa: E402
from betbot.models.counts import CountModel  # noqa: E402
from betbot.util import parse_iso, iso  # noqa: E402


def main(path):
    cfg = yaml.safe_load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config.yaml"), encoding="utf-8"))
    db = DB(path)
    hist_days = cfg["models"]["counts"]["history_days"]
    aliases = {k.lower(): v for k, v in (cfg.get("team_aliases") or {}).items()}
    ms = [m for m in db.matches(status="finished") if m["kickoff"] >= "2026-11-16"]
    allts = db.team_stats()
    rows = []          # (metric, line, side, p_model, q_market, odds, won)
    cache = {}
    n_match = 0
    for m in ms:
        ts = db.team_stats_for_match(m["match_id"])
        if len(ts) < 2 or any(r["corners"] is None or r["yellow"] is None for r in ts):
            continue
        actual = {"CORNERS": sum(r["corners"] for r in ts), "CARDS": sum(r["yellow"] + 2 * (r["red"] or 0) for r in ts)}
        day = m["kickoff"][:10]
        # τιμές κλεισίματος: τελευταία τιμή πριν την έναρξη
        last = {}
        for r in db.odds_history_for(m["match_id"]):
            if r["source"] == "stoiximan" and r["market"] in ("CORNERS", "CARDS") and r["fetched_at"] < m["kickoff"]:
                last[(r["market"], r["selection"], r["line"])] = r["price"]
        if not last:
            continue
        for metric, mk in (("corners", "CORNERS"), ("cards", "CARDS")):
            key = (metric, day)
            if key not in cache:
                start = iso(parse_iso(day + "T00:00:00Z") - timedelta(days=hist_days))
                train = [r for r in allts if start <= r["kickoff"] < day]
                cache[key] = CountModel(metric, cfg["models"]["counts"], aliases).fit(train, parse_iso(day + "T00:00:00Z"))
            cm = cache[key]
            if not (cm.known(m["home"], 5) and cm.known(m["away"], 5)):
                continue
            pr = cm.predict(m["home"], m["away"], m["league"], None)
            lines = {l for (k, s, l) in last if k == mk and l is not None}
            n_used = 0
            for L in lines:
                o, u = last.get((mk, "OVER", L)), last.get((mk, "UNDER", L))
                if not o or not u or L % 1 == 0:
                    continue
                # πιθανότητα μοντέλου για ΑΥΤΗ τη γραμμή (το predict δίνει μόνο ορισμένες γραμμές· ξαναϋπολογισμός από την κατανομή)
                eh, ea = cm._exp(m["home"], m["away"], m["league"], None)
                tot = np.convolve(cm._pmf(eh), cm._pmf(ea))
                cdf = np.cumsum(tot)
                over = float(1 - cdf[int(math.floor(L))]) if int(math.floor(L)) < len(cdf) else 0.0
                sh = (cfg["models"]["counts"].get("p_shrink") or {}).get(metric, 1.0)
                pm = 0.5 + (over - 0.5) * sh
                qo = (1 / o) / (1 / o + 1 / u)
                won_over = actual[mk] > L
                rows.append((mk, L, "OVER", pm, qo, o, won_over))
                rows.append((mk, L, "UNDER", 1 - pm, 1 - qo, u, not won_over))
                n_used += 1
            n_match += 1 if n_used else 0
    print(f"Αγώνες με τιμές Stoiximan + αποτέλεσμα: {n_match} · στοιχήματα-γραμμές: {len(rows)} (Over+Under)\n")
    if not rows:
        return

    def roi(sel):
        if not sel:
            return None
        pl = [(r[5] - 1) if r[6] else -1.0 for r in sel]
        return len(sel), float(np.mean(pl)), float(np.std(pl) / math.sqrt(len(pl))), float(np.mean([r[6] for r in sel])), float(np.mean([r[3] for r in sel])), float(np.mean([r[4] for r in sel])), float(np.mean([r[5] for r in sel]))

    print("== 1) Ποιος προβλέπει καλύτερα (μόνο πλευρά Over, ανά αγορά)")
    for mk in ("CORNERS", "CARDS"):
        ov = [r for r in rows if r[0] == mk and r[2] == "OVER"]
        if len(ov) < 20:
            continue
        y = np.array([r[6] for r in ov], float)
        pm = np.array([r[3] for r in ov]); pq = np.array([r[4] for r in ov])
        ll = lambda p: float(np.mean(-(y * np.log(np.clip(p, 1e-6, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-6, 1)))))
        print(f"  {mk}: n={len(ov)} Brier μοντέλο {np.mean((pm - y) ** 2):.4f} · αγορά {np.mean((pq - y) ** 2):.4f} | log-loss μοντέλο {ll(pm):.4f} · αγορά {ll(pq):.4f} | πραγματικό Over {y.mean():.1%} · μοντέλο {pm.mean():.1%} · αγορά {pq.mean():.1%}")

    print("\n== 2) Στοιχήματα που θα επέλεγε το bot (p μοντέλου ≥ όριο) στην τιμή Stoiximan")
    print("  αγορά   πλευρά  όριο   n   νίκες  p_μοντ  p_αγοράς  μέση_απόδ   ROI (±1σ)")
    for mk in ("CORNERS", "CARDS"):
        for side in ("OVER", "UNDER", "ΟΛΑ"):
            for t in (0.60, 0.70, 0.75):
                sel = [r for r in rows if r[0] == mk and (side == "ΟΛΑ" or r[2] == side) and r[3] >= t]
                x = roi(sel)
                if x and x[0] >= 15:
                    print(f"  {mk:7} {side:6} {t:.2f} {x[0]:4}  {x[3]:5.0%}  {x[4]:5.0%}   {x[5]:5.0%}     {x[6]:.2f}    {x[1]:+.1%} ± {x[2]:.1%}")

    print("\n== 3) Μόνο όπου το μοντέλο διαφέρει από την αγορά (edge = p_μοντέλου − p_αγοράς ≥ e) και p ≥ 0,60")
    for mk in ("CORNERS", "CARDS", "ΟΛΑ"):
        for e in (0.0, 0.03, 0.05, 0.08):
            sel = [r for r in rows if (mk == "ΟΛΑ" or r[0] == mk) and r[3] >= 0.60 and r[3] - r[4] >= e]
            x = roi(sel)
            if x and x[0] >= 15:
                print(f"  {mk:7} edge≥{e:.2f}: n={x[0]:4} νίκες {x[3]:4.0%} (μοντ. {x[4]:4.0%}, αγορά {x[5]:4.0%}) μέση απόδ. {x[6]:.2f} ROI {x[1]:+.1%} ± {x[2]:.1%}")


if __name__ == "__main__":
    main(sys.argv[1])
