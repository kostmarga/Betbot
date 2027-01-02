"""Στατιστικά ιστορικού: ποια δελτία πέρασαν, ποια όχι, και γιατί (για να εξελίσσουμε το bot).

Βασίζεται στα δελτία που αποθηκεύει το bot κάθε μέρα (ΕΝΑ δελτίο ανά κατηγορία) και στα αποτελέσματα που
εκκαθαρίζονται από την επόμενη εκτέλεση (`selector.settle_slips`). Παλιά «μονά» (single, safe1, fair_*-N)
αγνοούνται: ο χρήστης παίζει μόνο δελτία.
"""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import timedelta
from zoneinfo import ZoneInfo

from .util import parse_iso, slip_day, sport_day

LISTS = ["morning", "recommended", "top2", "best", "safe", "x10", "x30", "x100", "duo", "overs", "btts", "nba_pts", "corners", "cards",
         "fair_corners", "fair_cards", "fair_throw_ins", "fair_players"]
NAMES = {"morning": "☀️ Πρωινό", "recommended": "⭐ Προτεινόμενο", "top2": "🎯 Top2", "best": "💪 Τα πιο δυνατά", "safe": "Safe", "x10": "🎯 10+", "x30": "🔥 30+", "x100": "🎰 100+", "duo": "🎲 Δίδυμο 5–10",
         "overs": "Over", "btts": "BTTS", "nba_pts": "🏀 Πόντοι NBA", "corners": "🚩 Κόρνερ", "cards": "🟨 Κάρτες", "combo": "🔀 Συνδυαστικό", "fair_corners": "🚩 Κόρνερ", "fair_cards": "🟨 Κάρτες",
         "fair_throw_ins": "↔️ Πλάγια", "fair_players": "👤 Παίκτες"}
TAB_LIST = {"morning": "morning", "recommended": "recommended", "top2": "top2", "best": "best", "safe": "safe", "x10": "x10", "x30": "x30", "x100": "x100", "duo": "duo", "overs": "overs", "btts": "btts", "nba_pts": "nba_pts",
            "corners": "fair_corners", "cards": "fair_cards", "throw_ins": "fair_throw_ins",
            "players": "fair_players"}
_LEGACY = re.compile(r"-\d+$")


def real_slips(slips):
    """Μόνο δελτία της νέας μορφής (ένα ανά κατηγορία ανά μέρα)."""
    from .paper import drop_tier_dups
    return drop_tier_dups([s for s in slips if s.get("list_name") in LISTS and not _LEGACY.search(s["slip_id"])])


def _day(sl, tz):
    return slip_day(sl, tz)      # ημέρα του πρώτου αγώνα (ημέρα στοιχημάτων, ώρα Ελλάδας)


def _fair(lid):
    return lid.startswith("fair_")


def summary_by_list(slips):
    """Ανά κατηγορία: δελτία, πέρασαν, δεν πέρασαν, ανοιχτά, ποσοστό, επιτυχία επιλογών, μέση απόδοση/πιθανότητα, Κ/Ζ."""
    out = {}
    for lid in LISTS:
        ss = [s for s in slips if s["list_name"] == lid]
        won = [s for s in ss if s["status"] == "won"]
        lost = [s for s in ss if s["status"] == "lost"]
        void = [s for s in ss if s["status"] == "void"]
        opn = [s for s in ss if s["status"] == "open"]
        settled = won + lost
        legs = [l for s in ss for l in s["legs"] if l.get("result") in ("won", "lost")]
        pl = None if _fair(lid) else sum(s["payout"] - s["stake"] for s in settled)
        out[lid] = {"n": len(ss), "won": len(won), "lost": len(lost), "void": len(void), "open": len(opn),
                    "pass": (len(won) / len(settled)) if settled else None,
                    "leg_hit": (sum(1 for l in legs if l["result"] == "won") / len(legs)) if legs else None,
                    "legs": len(legs),
                    "avg_odds": (sum(s["total_odds"] for s in ss) / len(ss)) if ss else None,
                    "avg_p": (sum(s["model_prob"] for s in settled) / len(settled)) if settled else None,
                    "pl": pl}
    return out


_PSTAT = {"SOT": ("sot", "τελικές στο εστιασμένο"), "SHOTS": ("shots", "τελικές"), "FOULS": ("fouls", "φάουλ"),
          "CARD": ("yellow", "κίτρινες"), "GOAL": ("goals", "γκολ")}


def fair_estimate(slips, tz, today, unit, days=30):
    """Εκτίμηση Κ/Ζ για τα δελτία ΧΩΡΙΣ τιμή πρακτορείου (κόρνερ, κάρτες, παίκτες): υποθέτει ότι βρίσκεις ΑΚΡΙΒΩΣ την ελάχιστη
    απόδοση που προτείνει το bot («παίξ' το ≥ Χ»), με ποντάρισμα `unit`. Είναι εκτίμηση, όχι πραγματικό κέρδος (δεν μπαίνει στο ROI)."""
    cut = today - timedelta(days=days)
    rows, tot = [], {}
    for s in slips:
        ln = s.get("list_name") or ""
        if not ln.startswith("fair_") or ln not in NAMES:
            continue
        d = _day(s, tz)
        if d < cut:
            continue
        st = s["status"]
        o = float(s["total_odds"] or 0)
        pl = None if st not in ("won", "lost") else (unit * o - unit if st == "won" else -unit)
        rows.append({"d": d.isoformat(), "cat": NAMES[ln], "k": ln, "s": st, "o": round(o, 2), "pl": None if pl is None else round(pl, 2),
                     "L": [{"m": f"{l.get('home')} – {l.get('away')}", "lb": str(l.get("label") or ""), "min": l.get("play_if") or l.get("odds"),
                            "r": l.get("result") or "open"} for l in s["legs"]]})
        t = tot.setdefault(ln, {"cat": NAMES[ln], "n": 0, "w": 0, "l": 0, "pl": 0.0})
        if pl is not None:
            t["n"] += 1
            t["w"] += st == "won"
            t["l"] += st == "lost"
            t["pl"] += pl
    rows.sort(key=lambda r: r["d"], reverse=True)
    return {"rows": rows, "tot": list(tot.values()), "unit": unit, "days": days}


def leg_actual(db, l, m) -> str:
    """Τι έγινε ΠΡΑΓΜΑΤΙΚΑ σε μια επιλογή (κόρνερ, κάρτες, παίκτης…), ώστε να μη χρειάζεται τρίτη εφαρμογή. '' αν δεν έχουμε στοιχεία."""
    try:
        if not m or m["home_score"] is None:
            return ""
        mk, sel, L, mid = l.get("market"), str(l.get("selection") or ""), l.get("line"), l["match_id"]
        want = lambda s: f"{'Over' if s == 'OVER' else 'Under'} {L:g}"
        if mk in ("OU", "TOTAL"):
            return f"{'Γκολ' if mk == 'OU' else 'Πόντοι'}: {m['home_score'] + m['away_score']} · ήθελε {want(sel)}"
        if mk in ("CORNERS", "CARDS", "THROWINS", "CORNERS_MORE"):
            ts = db.team_stats_for_match(mid)
            col = {"CORNERS": "corners", "CORNERS_MORE": "corners", "CARDS": "yellow", "THROWINS": "throw_ins"}[mk]
            hv = next((r[col] for r in ts if r["is_home"] == 1), None)
            av = next((r[col] for r in ts if r["is_home"] == 0), None)
            if hv is None or av is None:
                return ""
            if mk == "CORNERS_MORE":
                return f"Κόρνερ: {l.get('home')} {hv} – {av} {l.get('away')}"
            if mk == "CORNERS":
                return f"Έγιναν {hv + av} κόρνερ ({hv}+{av}) · ήθελε {want(sel)}"
            if mk == "THROWINS":
                return f"Έγιναν {hv + av} πλάγια ({hv}+{av}) · ήθελε {want(sel)}"
            hr = next((r["red"] or 0 for r in ts if r["is_home"] == 1), 0)
            ar = next((r["red"] or 0 for r in ts if r["is_home"] == 0), 0)
            pts = hv + av + 2 * (hr + ar)
            return f"Πόντοι καρτών: {pts} ({hv + av} κίτρινες + {hr + ar} κόκκινες × 2) · ήθελε {want(sel)}"
        if mk == "PLAYER":
            player, prop = sel.split("|")
            col, nm = _PSTAT[prop]
            rows = [r for r in db.player_stats_for_event(mid) if r["player"] == player]
            if not rows or rows[0][col] is None:
                return f"{player}: δεν βρέθηκε στα στατιστικά του αγώνα (συνήθως δεν έπαιξε)"
            return f"{player}: {rows[0][col]:g} {nm} · ήθελε {L:g}+"
        if mk == "PTS":
            side, player = sel.split("|", 1)
            r = db.conn.execute("SELECT points FROM nba_box WHERE match_id=? AND player=?", (mid, player)).fetchone()
            if not r or r[0] is None:
                return ""
            return f"{player}: {r[0]:g} πόντοι · ήθελε {want(side)}"
    except Exception:
        return ""
    return ""


def calendar_data(db, slips, tz, names, today, days=150):
    """Όλα τα δελτία (και των επιπέδων ρίσκου) ανά ημέρα για το ημερολόγιο της σελίδας: {YYYY-MM-DD: [δελτίο]}."""
    from .paper import SUFFIX, TIER_NAME
    cut = today - timedelta(days=days)
    out, ms = defaultdict(list), {}
    from .paper import drop_tier_dups
    for s in sorted(drop_tier_dups(slips), key=lambda x: x["created_at"]):
        ln = s.get("list_name") or ""
        tier, base = "balanced", ln
        for t, suf in SUFFIX.items():
            if suf and ln.endswith(suf):
                tier, base = t, ln[:-len(suf)]
        if base not in names or _LEGACY.search(s["slip_id"]):
            continue
        d = _day(s, tz)
        if d < cut:
            continue
        legs = []
        for l in s["legs"]:
            mid = l["match_id"]
            if mid not in ms:
                m = db.get_match(mid)
                ms[mid] = (m["home_score"], m["away_score"]) if m and m["home_score"] is not None else None
            sc = ms[mid]
            legs.append({"h": l["home"], "a": l["away"], "lb": str(l.get("label") or ""), "o": l.get("odds"),
                         "r": l.get("result") or "open", "sc": f"{sc[0]}-{sc[1]}" if sc else "",
                         "act": leg_actual(db, l, db.get_match(mid)) if sc else "",
                         # για ώρα έναρξης και live σκορ στο ημερολόγιο (ίδια πεδία με τα σκέλη της κύριας σελίδας)
                         "ko": l.get("kickoff"), "mid": mid, "sp": l.get("sport"), "lgid": l.get("league"),
                         "mk": l.get("market"), "sel": l.get("selection"), "ln": l.get("line")})
        name = names[base] + ("" if tier == "balanced" else " · " + TIER_NAME[tier])
        sid = str(s["slip_id"])
        if "+" in sid.split("#")[-1]:
            name += " · επιπλέον"
        elif sid.split("#")[0] != d.isoformat():
            name += f" · εκδόθηκε {sid.split('#')[0][8:10]}/{sid.split('#')[0][5:7]}"      # δελτίο που εκδόθηκε άλλη μέρα από αυτή που παίζεται
        out[d.isoformat()].append({"n": name, "o": round(s["total_odds"], 2), "p": round(s["model_prob"] or 0, 3),
                                   "s": s["status"], "f": base.startswith("fair_"), "k": f"{base}|{tier}", "id": s["slip_id"], "L": legs})
    return dict(out)


def day_grid(slips, tz, today, days=14):
    """{ημέρα: {κατηγορία: won|lost|void|open}} για τις τελευταίες `days` μέρες (χωρίς σήμερα)."""
    grid = defaultdict(dict)
    for s in slips:
        d = _day(s, tz)
        if today - timedelta(days=days) <= d < today:
            grid[d][s["list_name"]] = s["status"]
    return dict(sorted(grid.items(), reverse=True))


def leg_stats(slips):
    """Επιτυχία ΔΙΑΚΡΙΤΩΝ επιλογών (η ίδια επιλογή σε πολλά δελτία μετράει μία φορά) ανά αγορά, λίγκα, πιθανότητα."""
    seen, legs = set(), []
    for s in slips:
        for l in s["legs"]:
            if l.get("result") not in ("won", "lost"):
                continue
            k = (l["match_id"], l["market"], l["selection"], l.get("line"))
            if k in seen:
                continue
            seen.add(k)
            legs.append(l)

    def agg(keyf, minn=3):
        g = defaultdict(list)
        for l in legs:
            g[keyf(l)].append(l)
        rows = []
        for k, v in g.items():
            if len(v) >= minn:
                rows.append({"key": k, "n": len(v), "won": sum(1 for l in v if l["result"] == "won"),
                             "hit": sum(1 for l in v if l["result"] == "won") / len(v),
                             "p": (sum(l.get("p") or 0 for l in v) / len(v)) if any(l.get("p") for l in v) else None})
        return sorted(rows, key=lambda r: -r["n"])

    def mk(l):
        ln = f" {l['line']:g}" if l.get("line") is not None else ""
        return f"{l['market']} · {l['selection']}{ln}"

    def bucket(l):
        p = l.get("p")
        if p is None:
            return "—"
        for lo, hi in ((0, .5), (.5, .6), (.6, .7), (.7, .8), (.8, 1.01)):
            if lo <= p < hi:
                return f"{lo:.0%}–{min(hi, 1):.0%}"
        return "—"

    return {"n": len(legs), "by_market": agg(mk), "by_league": agg(lambda l: l.get("league_name") or l.get("league"), 5),
            "by_sport": agg(lambda l: {"football": "Ποδόσφαιρο", "basketball": "Μπάσκετ", "nfl": "NFL"}.get(l.get("sport"), l.get("sport") or "—"), 1), "by_p": sorted(agg(bucket, 5), key=lambda r: r["key"])}


def build(db, cfg, now):
    """Όλα τα στατιστικά + «χθες» ανά κατηγορία + σκορ αγώνων, έτοιμα για την αναφορά."""
    tz = ZoneInfo(cfg["timezone"])
    today = sport_day(now, tz)
    slips = real_slips(db.slips())
    from .paper import SUFFIX
    tier_slips = [s for s in db.slips() if not _LEGACY.search(s["slip_id"]) and any(
        suf and (s.get("list_name") or "").endswith(suf) and (s["list_name"][:-len(suf)] in LISTS or s["list_name"][:-len(suf)] in ("corners", "cards", "throw_ins", "players"))
        for suf in SUFFIX.values())]
    scores = {}
    for s in slips + tier_slips:
        for l in s["legs"]:
            if l["match_id"] not in scores:
                m = db.get_match(l["match_id"])
                scores[l["match_id"]] = ((m["home_score"], m["away_score"], m["status"]) if m else None)
    yesterday = {}
    for lid in LISTS:
        prev = [s for s in slips if s["list_name"] == lid and _day(s, tz) < today]
        if prev:
            last_day = max(_day(s, tz) for s in prev)
            cand = [s for s in prev if _day(s, tz) == last_day]
            yesterday[lid] = dict(max(cand, key=lambda s: s["created_at"]), day=last_day)
    todays, today_extra = {}, {}
    # Δελτία της σημερινής ημέρας στοιχημάτων. Κύριο = αυτό που εκδόθηκε ΣΗΜΕΡΑ (id σημερινής ημέρας)· ό,τι εκδόθηκε χθες αλλά παίζεται σήμερα (παλιός ορίζοντας 30 ωρών)
    # και τα «επιπλέον» (+N) εμφανίζονται ξεχωριστά — ΠΟΤΕ δεν χάνεται δελτίο από τη σελίδα (17/11/2026: το χθεσινό Προτεινόμενο δεν φαινόταν)
    carried = {}
    for s in sorted(slips + tier_slips, key=lambda x: x["created_at"]):
        if _day(s, tz) != today:
            continue
        sid = str(s["slip_id"])
        idday, suf = sid.split("#")[0], sid.split("#")[-1]
        if "+" in suf:
            today_extra.setdefault(s["list_name"], []).append(s)
        elif idday == today.isoformat():
            todays[s["list_name"]] = s
        else:
            carried.setdefault(s["list_name"], []).append(s)
    for ln, lst in carried.items():
        if ln not in todays:
            todays[ln] = lst.pop()           # δεν εκδόθηκε σημερινό: το χθεσινό που παίζεται σήμερα γίνεται το κύριο
        if lst:
            today_extra.setdefault(ln, [])[0:0] = lst
    try:
        from . import insights
        ins = insights.build(db, cfg, now)
    except Exception as e:           # η ανάλυση δεν πρέπει να ρίχνει τη σελίδα
        import logging
        logging.getLogger("betbot").warning("Insights: %s", e)
        ins = None
    try:
        from . import learn
        lrn = learn.report_rows(learn.build_table(db, cfg), cfg) if (cfg.get("learn") or {}).get("enabled") else None
    except Exception as e:
        import logging
        logging.getLogger("betbot").warning("Learn: %s", e)
        lrn = None
    try:
        from . import clv as clv_mod
        val = clv_mod.value_summary(db, now)
    except Exception as e:
        import logging
        logging.getLogger("betbot").warning("Value: %s", e)
        val = None
    try:                                  # συνολική εικόνα (Ανάλυση → Σύνολο): μοναδικά ματς/σκέλη που κρίθηκαν + κρυφά (πειραματικά) δελτία
        lu = {}
        for sl in slips:
            for l in sl["legs"]:
                lu[(l["match_id"], l["market"], l["selection"], l.get("line"))] = l
        done = [l for l in lu.values() if l.get("result") in ("won", "lost")]
        sh = [x for x in db.slips() if str(x.get("list_name") or "").startswith("shadow_")]
        overall = {"matches": len({l["match_id"] for l in done}), "legs": len(done), "lw": sum(1 for l in done if l["result"] == "won"),
                   "ll": sum(1 for l in done if l["result"] == "lost"), "lo": sum(1 for l in lu.values() if l.get("result") in (None, "open")),
                   "exp": sum((l.get("p") or 0) for l in done), "slips": len(slips),
                   "shadow_n": len(sh), "shadow_done": sum(1 for x in sh if x["status"] in ("won", "lost")), "shadow_won": sum(1 for x in sh if x["status"] == "won")}
    except Exception as e:
        import logging
        logging.getLogger("betbot").warning("Overall: %s", e)
        overall = None
    try:
        from . import weekly as weekly_mod
        wk = weekly_mod.build(db, cfg, now)
    except Exception as e:
        import logging
        logging.getLogger("betbot").warning("Weekly: %s", e)
        wk = None
    cal = calendar_data(db, db.slips(), tz, {**NAMES, "corners": "🚩 Κόρνερ", "cards": "🟨 Κάρτες", "throw_ins": "↔️ Πλάγια", "players": "👤 Παίκτες"}, today)
    acts = {f"{l['mid']}|{l['mk']}|{l['sel']}|{l['ln']}": l["act"] for day in cal.values() for sl in day for l in sl["L"] if l.get("act")}
    try:
        fair_est = fair_estimate(slips, tz, today, float((cfg.get("paper") or {}).get("unit", 2)))
    except Exception:
        fair_est = None
    return {"weekly": wk, "overall": overall, "acts": acts, "fair_est": fair_est, "value": val, "learn": lrn, "insights": ins, "yesterday": yesterday, "scores": scores, "summary": summary_by_list(slips),
            "grid": day_grid(slips, tz, today), "legs": leg_stats(slips), "today": today, "n_slips": len(slips), "today_slips": todays, "today_extra": today_extra,
            "calendar": cal,
            "recent": [s for s in sorted(slips, key=lambda s: s["created_at"], reverse=True) if _day(s, tz) < today][:60]}
