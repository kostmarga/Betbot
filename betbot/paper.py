"""Paper trading: ταμείο 20€/εβδομάδα για ΚΑΘΕ κατηγορία × ΚΑΘΕ επίπεδο ρίσκου.

Σκοπός: να δούμε με στοιχεία ποιοι συνδυασμοί αξίζουν, πριν παιχτεί πραγματικό χρήμα. Τίποτα εδώ δεν είναι
πραγματικό στοίχημα. Υποθέτουμε ότι κάθε μέρα «παίχτηκε» το δελτίο κάθε ταμείου με σταθερό ποσό, μέχρι να
εξαντληθούν τα 20€ της εβδομάδας (Δευτέρα–Κυριακή, ώρα Ελλάδας).

Επίπεδα (config `tiers`): strong (ψηλότερη πιθανότητα ανά σκέλος, χαμηλότερη απόδοση), balanced (τα κανονικά
δελτία), bold (χαμηλότερη πιθανότητα, ψηλότερη απόδοση). Τα δελτία των strong/bold αποθηκεύονται με
κατάληξη ~s / ~b στο list_name.

Κρίση: ΜΟΝΟ όταν έχουν κριθεί `paper.min_settled` δελτία. Τότε, με bootstrap στο ROI:
  κάτω όριο > 0  -> «αξίζει» · άνω όριο < 0 -> «να αφαιρεθεί» · αλλιώς «αναποφάσιστο».
Οι κατηγορίες χωρίς απόδοση πρακτορείου (fair_*) ΔΕΝ μπαίνουν: η «απόδοσή» τους είναι υποθετική.
"""
from __future__ import annotations

import random
import re
from datetime import timedelta
from zoneinfo import ZoneInfo

from .util import parse_iso

TIERS = ("strong", "balanced", "bold")
SUFFIX = {"strong": "~s", "balanced": "", "bold": "~b"}
TIER_NAME = {"strong": "Υψηλή πιθανότητα", "balanced": "Μέση πιθανότητα", "bold": "Χαμηλή πιθανότητα"}   # ονόματα επιπέδων βάσει πιθανότητας σκέλους (16/11/2026· πριν: Δυνατό/Ισορροπημένο/Τολμηρό)
CATS = ("morning", "recommended", "top2", "best", "safe", "x10", "x30", "x100", "duo", "overs", "btts", "nba_pts", "corners", "cards",
        "fair_corners", "fair_cards", "fair_players")
CAT_NAME = {"morning": "☀️ Πρωινό", "recommended": "⭐ Προτεινόμενο", "top2": "🎯 Top2", "best": "💪 Τα πιο δυνατά", "safe": "Safe", "x10": "🎯 10+", "x30": "🔥 30+", "x100": "🎰 100+", "duo": "🎲 Δίδυμο 5–10",
            "overs": "Over", "btts": "BTTS", "nba_pts": "🏀 Πόντοι NBA", "combo": "🔀 Συνδυαστικό", "corners": "🚩 Κόρνερ", "cards": "🟨 Κάρτες",
            "fair_corners": "🚩 Κόρνερ (χωρίς απόδοση)", "fair_cards": "🟨 Κάρτες (χωρίς απόδοση)", "fair_players": "👤 Παίκτες (χωρίς απόδοση)"}
LOTTERY = ("x10", "x30", "x100", "duo", "best")      # 1€ ανά δελτίο (όπως στο πλάνο και στη σελίδα· πριν 16/11/2026 το 10+ μετριόταν με 2€)


def leg_sig(legs) -> tuple:
    """Ταυτότητα δελτίου: ποιες επιλογές περιέχει (ανεξάρτητα από σειρά)."""
    return tuple(sorted((str(l.get("match_id")), str(l.get("market")), str(l.get("selection")), str(l.get("line"))) for l in legs))


def split_list_name(ln):
    for t, suf in SUFFIX.items():
        if suf and ln.endswith(suf):
            return t, ln[:-len(suf)]
    return "balanced", ln


def drop_tier_dups(slips):
    """Αφαιρεί δελτία επιπέδου (Δυνατό/Τολμηρό) που είναι ΙΔΙΑ (ίδιες επιλογές, ίδια μέρα, ίδια κατηγορία) με δελτίο
    προηγούμενου επιπέδου (σειρά: Ισορροπημένο, Δυνατό, Τολμηρό). Έτσι ένα δελτίο δεν εμφανίζεται ούτε μετριέται δύο φορές."""
    order = {t: i for i, t in enumerate(("balanced", "strong", "bold"))}
    seen, drop = set(), set()
    for sl in sorted(slips, key=lambda x: (order[split_list_name(x.get("list_name") or "")[0]], x["created_at"])):
        tier, cat = split_list_name(sl.get("list_name") or "")
        k = (str(sl["slip_id"]).split("#")[0], cat, leg_sig(sl["legs"]))
        if k in seen and tier != "balanced":
            drop.add(id(sl))
        seen.add(k)
    return [sl for sl in slips if id(sl) not in drop]


def _stake(cat, pc, cfg) -> float:
    return float(cfg["bankroll"]["lottery_stake"]) if cat in LOTTERY else float(pc["unit"])


def _boot(profits, n=1500, seed=11):
    rng = random.Random(seed)
    m = len(profits)
    means = sorted(sum(profits[rng.randrange(m)] for _ in range(m)) / m for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n)]


def _verdict(settled, roi_ci, need):
    if settled < need:
        return "wait", f"⏳ {settled}/{need}"
    if roi_ci is None:
        return "wait", f"⏳ {settled}/{need}"
    lo, hi = roi_ci
    if lo > 0:
        return "good", "✅ αξίζει"
    if hi < 0:
        return "bad", "❌ να αφαιρεθεί"
    return "mid", "🟡 αναποφάσιστο"


def build(db, cfg, now) -> dict:
    pc = cfg.get("paper") or {}
    weekly, need = float(pc.get("weekly", 20)), int(pc.get("min_settled", 30))
    tz = ZoneInfo(cfg["timezone"])
    from .util import DAY_START_HOUR, slip_day
    loc = now.astimezone(tz) - timedelta(hours=DAY_START_HOUR)      # ημέρα στοιχημάτων
    monday = (loc - timedelta(days=loc.weekday())).date()
    by = {}
    for sl in drop_tier_dups([x for x in db.slips() if not re.search(r"-\d+$", str(x["slip_id"]))]):   # χωρίς δελτία παλιάς μορφής (-N)
        ln = sl.get("list_name") or ""
        tier, cat = "balanced", ln
        for t, suf in SUFFIX.items():
            if suf and ln.endswith(suf):
                tier, cat = t, ln[:-len(suf)]
        if cat in CATS:
            by.setdefault((cat, tier), []).append(sl)
    rows = []
    for cat in CATS:
        for tier in TIERS:
            slips = sorted(by.get((cat, tier), []), key=lambda s: s["created_at"])
            st = _stake(cat, pc, cfg)
            spent_w, week_spent = {}, {}
            bets = []
            for sl in slips:
                d = slip_day(sl, tz)
                wk = d - timedelta(days=d.weekday())
                if spent_w.get(wk, 0.0) + st > weekly + 1e-9:
                    continue                                   # το ταμείο της εβδομάδας εξαντλήθηκε
                spent_w[wk] = spent_w.get(wk, 0.0) + st
                if cat.startswith("fair_"):      # χωρίς απόδοση πρακτορείου: μετράμε μόνο επιτυχία (το «κέρδος» 0 είναι placeholder και δεν εμφανίζεται)
                    profit = 0.0 if sl["status"] in ("won", "lost", "void") else None
                else:
                    profit = (st * sl["total_odds"] - st) if sl["status"] == "won" else (-st if sl["status"] == "lost" else (0.0 if sl["status"] == "void" else None))
                bets.append({"day": d, "wk": wk, "stake": st, "profit": profit, "status": sl["status"], "odds": sl["total_odds"], "p": sl["model_prob"]})
            settled = [b for b in bets if b["profit"] is not None and b["status"] != "void"]
            won = sum(1 for b in settled if b["status"] == "won")
            staked = sum(b["stake"] for b in settled)
            profit = sum(b["profit"] for b in settled)
            roi = (profit / staked) if staked else None
            ci = _boot([b["profit"] / b["stake"] for b in settled]) if len(settled) >= need else None
            fair = cat.startswith("fair_")
            if fair:                                   # δεν υπάρχει απόδοση πρακτορείου: ούτε ROI ούτε κρίση κέρδους
                roi, ci = None, None
                vkey, vtxt = "wait", (f"⏳ {len(settled)}/{need}" if len(settled) < need else "μετράμε επιτυχία")
            else:
                vkey, vtxt = _verdict(len(settled), ci, need)
            wk_bets = [b for b in bets if b["wk"] == monday]
            wk_open = sum(b["stake"] for b in wk_bets if b["profit"] is None)
            wk_pl = sum(b["profit"] for b in wk_bets if b["profit"] is not None)
            day_pl = {}
            for b in settled:
                day_pl[b["day"]] = day_pl.get(b["day"], 0.0) + b["profit"]
            green_days = (sum(1 for v in day_pl.values() if v > 0) / len(day_pl)) if day_pl else None
            if fair:
                day_pl = {}
                green_days = None
            wk_pl_all = {}
            for b in settled:
                if b["wk"] < monday:
                    wk_pl_all[b["wk"]] = wk_pl_all.get(b["wk"], 0.0) + b["profit"]
            green_weeks = (sum(1 for v in wk_pl_all.values() if v > 0) / len(wk_pl_all)) if wk_pl_all else None
            if fair:
                green_weeks = None
            cum, series = 0.0, []
            for b in sorted((b for b in bets if b["profit"] is not None), key=lambda b: b["day"]):
                cum += b["profit"]
                if not cat.startswith("fair_"):
                    series.append([b["day"].isoformat(), round(cum, 2)])
            weeks = {}
            for b in bets:
                if b["profit"] is not None:
                    weeks[b["wk"]] = weeks.get(b["wk"], 0.0) + b["profit"]
            # Στόχος «5 στις 7»: σε πόσες μέρες της εβδομάδας πέρασε το δελτίο
            wk_pass = sum(1 for b in wk_bets if b["status"] == "won")
            wk_fail = sum(1 for b in wk_bets if b["status"] == "lost")
            done_weeks = {}
            for b in bets:
                if b["wk"] < monday and b["status"] in ("won", "lost"):
                    w = done_weeks.setdefault(b["wk"], [0, 0])
                    w[0] += b["status"] == "won"
                    w[1] += 1
            avg_days = (sum(w[0] / w[1] * 7 for w in done_weeks.values()) / len(done_weeks)) if done_weeks else None
            rows.append({"funded": 0.0 if cat.startswith("fair_") else len(spent_w) * weekly, "fair": cat.startswith("fair_"), "be_odds": (1 / (won / len(settled))) if (settled and won) else None, "cat": cat, "tier": tier, "n": len(bets), "settled": len(settled), "won": won,
                         "lost": len(settled) - won, "open": len(bets) - len([b for b in bets if b["profit"] is not None]),
                         "hit": (won / len(settled)) if settled else None, "staked": staked, "profit": profit, "roi": roi,
                         "ci": ci, "verdict": vkey, "verdict_text": vtxt, "avg_odds": (sum(b["odds"] for b in settled) / len(settled)) if settled else None,
                         "avg_p": (sum(b["p"] for b in settled) / len(settled)) if settled else None,
                         "wk_bets": len(wk_bets), "wk_spent": sum(b["stake"] for b in wk_bets), "wk_open": wk_open, "wk_pl": wk_pl,
                         "series": series, "green_days": green_days, "green_weeks": green_weeks, "wk_pass": wk_pass, "wk_fail": wk_fail, "avg_days": avg_days, "wk_left": max(0.0, weekly - sum(b["stake"] for b in wk_bets)), "weeks": dict(sorted(weeks.items())[-6:])})
    # Κύρια vs επιπλέον δελτία (Προτεινόμενο/Safe/Over, όλα τα επίπεδα)· χωρίς το εβδομαδιαίο όριο ταμείου, ώστε να φαίνονται όλα
    me = {k: {"n": 0, "won": 0, "exp": 0.0, "staked": 0.0, "profit": 0.0, "open": 0} for k in ("main", "extra")}
    for sl in drop_tier_dups([x for x in db.slips() if not re.search(r"-\d+$", str(x["slip_id"]))]):
        base = split_list_name(sl.get("list_name") or "")[1]
        if base not in ("recommended", "safe", "overs"):
            continue
        k = "extra" if "+" in str(sl["slip_id"]).split("#")[-1] else "main"
        if sl["status"] == "open":
            me[k]["open"] += 1
        elif sl["status"] in ("won", "lost"):
            stk = _stake(base, pc, cfg)
            me[k]["n"] += 1; me[k]["exp"] += sl["model_prob"] or 0.0; me[k]["staked"] += stk
            if sl["status"] == "won":
                me[k]["won"] += 1; me[k]["profit"] += stk * sl["total_odds"] - stk
            else:
                me[k]["profit"] -= stk
    return {"rows": rows, "weekly": weekly, "need": need, "monday": monday, "main_extra": me}
