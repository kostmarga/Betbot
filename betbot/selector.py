"""Από πιθανότητες μοντέλων + αποδόσεις → υποψήφιες επιλογές → λίστες / δελτία.

Ροή:
 1. Για κάθε αγώνα των επόμενων ωρών: πιθανότητες από όλα τα μοντέλα
    (γκολ, 1Χ2, κόρνερ, κάρτες, πλάγια, παίκτες, μπάσκετ).
 2. «Καθαρή» πιθανότητα αγοράς (χωρίς γκανιότα) όπου υπάρχουν αποδόσεις.
 3. Blend: p = b·μοντέλο + (1−b)·αγορά (οι αγορές είναι ακριβείς· το blend μάς προστατεύει).
 4. Κανόνες (rules.py): μπλοκάρουν επιλογές με γνωστά «λάθη» (κακή φόρμα, απουσίες, κινήσεις κόντρα).
 5. Επιλογές ΧΩΡΙΣ απόδοση (κόρνερ/κάρτες/πλάγια/παίκτες σε πολλά ματς) → «δίκαιη απόδοση»
    και «παίξ' το αν ≥ Χ». Δεν μπαίνουν σε δελτία, γιατί δεν ξέρουμε την πραγματική απόδοση.
 6. Δελτία: group-knapsack DP – μέγιστη πιθανότητα επιτυχίας για συνολική απόδοση σε εύρος.
"""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import timedelta

import numpy as np

from . import movement, rules
from .models import COUNT_LABEL, PROP_LABEL
from .util import iso, log, norm_team, parse_iso

GROUPS = {"1X2": ["1", "X", "2"], "OU": ["OVER", "UNDER"], "BTTS": ["YES", "NO"],
          "ML": ["HOME", "AWAY"], "TOTAL": ["OVER", "UNDER"], "SPREAD": ["HOME", "AWAY"],
          "CORNERS": ["OVER", "UNDER"], "CARDS": ["OVER", "UNDER"], "THROWINS": ["OVER", "UNDER"]}
COUNT_MARKET = {"corners": "CORNERS", "cards": "CARDS", "throw_ins": "THROWINS"}
MARKET_FAMILY = {"1X2": "result", "DC": "result", "ML": "result", "SPREAD": "result",
                 "OU": "goals", "BTTS": "goals", "TOTAL": "points",
                 "CORNERS": "corners", "CORNERS_MORE": "corners", "CARDS": "cards", "THROWINS": "throw_ins",
                 "PLAYER": "players", "PTS": "nba_pts"}


def label(market, sel, line, home, away, extra=None):
    if market == "1X2":
        return {"1": f"1 · Νίκη {home}", "X": "Χ · Ισοπαλία", "2": f"2 · Νίκη {away}"}[sel]
    if market == "DC":
        return {"1X": "1Χ (διπλή ευκαιρία)", "X2": "Χ2 (διπλή ευκαιρία)", "12": "12 (διπλή ευκαιρία)"}[sel]
    if market == "OU":
        return f"{'Over' if sel == 'OVER' else 'Under'} {line:g} γκολ"
    if market == "BTTS":
        return "Goal-Goal" if sel == "YES" else "No Goal"
    if market == "ML":
        return f"Νίκη {home if sel == 'HOME' else away}"
    if market == "TOTAL":
        return f"{'Over' if sel == 'OVER' else 'Under'} {line:g} πόντοι"
    if market == "SPREAD":
        hl = line if sel == "HOME" else -line
        return f"{home if sel == 'HOME' else away} {hl:+g} χάντικαπ"
    if market == "CORNERS":
        return f"{'Over' if sel == 'OVER' else 'Under'} {line:g} κόρνερ"
    if market == "CORNERS_MORE":
        return f"Περισσότερα κόρνερ: {home if sel == 'HOME' else away}"
    if market == "CARDS":
        return f"{'Over' if sel == 'OVER' else 'Under'} {line:g} κάρτες"
    if market == "THROWINS":
        return f"{'Over' if sel == 'OVER' else 'Under'} {line:g} πλάγια"
    if market == "PLAYER" and extra:
        prop, k = extra["prop"], extra["k"]
        if prop == "GOAL":
            return f"{extra['player']} σκόρερ"
        if prop == "CARD":
            return f"{extra['player']} κάρτα"
        return f"{extra['player']} {k}+ {PROP_LABEL[prop]}"
    return f"{market} {sel} {line or ''}"


def _best_odds(rows):
    """Μία γραμμή ανά (αγορά, επιλογή, γραμμή): η πηγή με τα περισσότερα βιβλία (ισοπαλία -> η μεγαλύτερη απόδοση).
    Η τιμή της χρησιμεύει ως «συναίνεση της αγοράς» για τις πιθανότητες. Επιπλέον κάθε γραμμή παίρνει
    `best_price`/`best_source`: η ΥΨΗΛΟΤΕΡΗ τιμή που βρέθηκε σε οποιαδήποτε πηγή (εκεί ψάχνεις να παίξεις).
    Οι πηγές που τελειώνουν σε `_max` (π.χ. fdco_max) δίνουν μόνο καλύτερη τιμή, όχι συναίνεση.
    Backtest 06/11/2026: η καλύτερη τιμή αντί του μέσου όρου βελτιώνει το ROI κατά ~3 μονάδες."""
    best, top, stx = {}, {}, {}
    for r in rows:
        k = (r["market"], r["selection"], r["line"])
        if r["source"] == "stoiximan":
            stx[k] = r["price"]
        if r["price"] > top.get(k, (0, ""))[0]:
            top[k] = (r["price"], r["source"])
        if r["source"].endswith("_max"):
            continue
        if k not in best or (r["n_books"], r["price"]) > (best[k]["n_books"], best[k]["price"]):
            best[k] = r
    out = {}
    for k, r in best.items():
        r = dict(r)
        r["best_price"], r["best_source"] = top[k]
        r["stx_price"] = stx.get(k)         # τιμή Stoiximan (εκεί παίζει ο χρήστης) όπου υπάρχει
        out[k] = r
    return out


def _devig(odds: dict) -> dict:
    q, groups = {}, defaultdict(dict)
    for (m, s, l), r in odds.items():
        groups[(m, l)][s] = r["price"]
    for (m, l), sels in groups.items():
        need = GROUPS.get(m, [])
        if need and all(s in sels for s in need):
            inv = {s: 1 / sels[s] for s in need}
            tot = sum(inv.values())
            for s in need:
                q[(m, s, l)] = inv[s] / tot
        else:
            for s, p in sels.items():
                q[(m, s, l)] = 0.94 / p      # χωρίς πλήρες βιβλίο: υποθέτουμε ~6% margin
    return q


def _devig_full(odds: dict) -> dict:
    """Όπως η _devig, αλλά ΜΟΝΟ για πλήρεις αγορές (όλες οι επιλογές παρούσες) — χωρίς την υπόθεση «~6% margin» για ελλιπείς."""
    q, groups = {}, defaultdict(dict)
    for (m, s, l), r in odds.items():
        groups[(m, l)][s] = r["price"]
    for (m, l), sels in groups.items():
        need = GROUPS.get(m, [])
        if need and all(s in sels for s in need):
            inv = {s: 1 / sels[s] for s in need}
            tot = sum(inv.values())
            for s in need:
                q[(m, s, l)] = inv[s] / tot
    return q


# =====================================================================
def norm_text(text: str) -> str:
    """Πεζά, χωρίς τόνους (για αναζήτηση ονόματος ομάδας μέσα σε κείμενο)."""
    import unicodedata
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


class MatchContext:
    """Όλα όσα ξέρουμε για έναν επερχόμενο αγώνα (για πιθανότητες + «γιατί»)."""

    def __init__(self, m, lg, models, db, cfg):
        self.m, self.lg, self.db, self.cfg = m, lg, db, cfg
        self.home, self.away = m["home"], m["away"]
        self.sport = lg["sport"]
        self.referee = db.referee_for(m["match_id"])
        self.lineups = db.lineups_for(m["match_id"])
        self.moves = movement.moves_for_match(db, m["match_id"])
        self.model = None
        self.rotation = {}
        self.form_home = self.form_away = []
        self.h2h = []
        self.form_home_v = self.form_away_v = []      # τελευταίοι 10 ΕΝΤΟΣ για τον γηπεδούχο / ΕΚΤΟΣ για τον φιλοξενούμενο
        self.exp = ""
        self.counts = {}
        self.absent = {self.home: [], self.away: []}
        for r in self.lineups:
            if r["status"] in ("missing", "doubtful"):
                self.absent.setdefault(r["team"], []).append(r)

    def lineup_note(self):
        """(κείμενο, προειδοποίηση|None): αν η ενδεκάδα ανακοινώθηκε και πόσες αλλαγές έκανε κάθε ομάδα από το προηγούμενο ματς (rotation)."""
        starters = {t: {r["player"] for r in self.lineups if r["team"] == t and r["status"] == "starter" and r["source"] == "espn"}
                    for t in (self.home, self.away)}
        need = 5 if self.sport == "basketball" else 9
        who = "πεντάδα" if self.sport == "basketball" else "ενδεκάδα"
        if not any(len(v) >= need for v in starters.values()):
            return None, None
        parts, warn = [], None
        self.rotation = {}
        for t, cur in starters.items():
            if len(cur) < need:
                continue
            rows = self.db.conn.execute(
                "SELECT l.match_id, l.player FROM lineups l JOIN matches mm ON mm.match_id=l.match_id "
                "WHERE l.team=? AND l.status='starter' AND l.source='espn' AND l.match_id<>? AND mm.kickoff<? ORDER BY mm.kickoff DESC",
                (t, self.m["match_id"], self.m["kickoff"])).fetchall()
            prev = {}
            for r in rows:
                prev.setdefault(r["match_id"], set()).add(r["player"])
                if len(prev) > 1:
                    break
            last = next(iter(prev.values()), None)
            if last and len(last) >= need:
                ch = len(cur - last)
                self.rotation[t] = ch
                parts.append(f"{t}: {ch} αλλαγές στην {who}")
                if ch >= (3 if self.sport == "basketball" else 6):
                    warn = f"Μεγάλη ανανέωση ({who}, {t}: {ch} αλλαγές) — πιθανή rotation"
            else:
                parts.append(f"{t}: {who} ανακοινώθηκε")
        return (f"{who.capitalize()} ανακοινώθηκε · " + " · ".join(parts)) if parts else None, warn

    def injury_note(self):
        """«Τραυματισμοί · Α: Χ (εκτός · βασικός · 5 γκολ 3 ασίστ), Υ (αμφίβολος) · Β: …» (NBA από ESPN, Premier League από το FPL)."""
        parts, any_ = [], False
        for t in (self.home, self.away):
            def tag(r):
                rs = r.get("reason") or ""
                return (" · " + rs.split("|", 1)[0]) if "|" in rs else ""
            mis = [f"{r['player']} (εκτός{tag(r)})" for r in self.lineups if r["team"] == t and r["status"] == "missing" and r["source"] in ("espn", "fpl")]
            dbt = [f"{r['player']} (αμφίβολος{tag(r)})" for r in self.lineups if r["team"] == t and r["status"] == "doubtful" and r["source"] in ("espn", "fpl")]
            # πρώτα οι «κορυφαίοι» παίκτες
            mis.sort(key=lambda x: not ("κορυφαίος" in x or "βασικός" in x)); dbt.sort(key=lambda x: not ("κορυφαίος" in x or "βασικός" in x))
            if mis or dbt:
                any_ = True
            parts.append(f"{t}: " + (", ".join(mis[:5] + dbt[:3]) or "κανένας δηλωμένος"))
        return ("Τραυματισμοί · " + " · ".join(parts)) if any_ else None

    def news_note(self):
        """«Νέα: Titel (ηη/μμ)» από ειδήσεις ESPN των τελευταίων 14 ημερών που αναφέρουν μία από τις δύο ομάδες."""
        from datetime import datetime, timedelta, timezone
        since = (datetime.now(timezone.utc) - timedelta(days=14)).strftime("%Y-%m-%dT%H:%M:%SZ")
        arts = self.db.news_since(self.m["league"], since)
        if not arts:
            return None
        import re as _re
        def has(team, text):
            n = norm_team(team)
            hay = _re.sub(r"[^a-z0-9' ]", " ", norm_text(text))
            return bool(n) and _re.search(r"\b" + _re.escape(n) + r"\b", hay) is not None
        out = []
        for a in arts:
            text = (a["headline"] or "") + " " + (a["summary"] or "")
            if has(self.home, text) or has(self.away, text):
                d = (a["published"] or "")[:10]
                out.append(f"{a['headline']} ({d[8:10]}/{d[5:7]})")
            if len(out) == 2:
                break
        return ("Νέα (ESPN): " + " · ".join(out)) if out else None

    def standing_note(self):
        """«Βαθμολογία: Α 3ος (...) · Β 12ος (...)» από τον πίνακα standings (ESPN): ποδόσφαιρο και NBA."""
        out = []
        for t in (self.home, self.away):
            r = self.db.standing_for(self.m["league"], t)
            if not (r and r.get("rank")):
                continue
            if r.get("extra"):
                out.append(f"{t} {r['rank']}ος ({r['extra']})")
            else:
                gd = (r["gf"] - r["ga"]) if (r.get("gf") is not None and r.get("ga") is not None) else None
                out.append(f"{t} {r['rank']}ος ({r['points']:.0f}β σε {r['played']}αγ" + (f", {gd:+d} τέρματα" if gd is not None else "") + ")")
        return ("Βαθμολογία: " + " · ".join(out)) if len(out) == 2 else None

    def absences(self, team):
        return self.absent.get(team, [])

    def key_absences(self, team):
        """Βασικοί/κορυφαίοι παίκτες της ομάδας που λείπουν ή είναι αμφίβολοι (πηγές: ESPN για NBA, FPL για Premier League)."""
        out = []
        for r in self.absent.get(team, []):
            if r.get("source") in ("espn", "fpl") and ("κορυφαίος" in (r.get("reason") or "") or "βασικός" in (r.get("reason") or "")):
                out.append((r["player"], r["status"]))
        return out

    def lineup_status(self, team, player):
        for r in self.lineups:
            if r["team"] == team and r["player"] == player:
                return r["status"], bool(r["confirmed"])
        return None, False

    def ppg(self, team, n=5):
        form = self.form_home if team == self.home else self.form_away
        form = form[:n]
        if not form:
            return None
        pts = {"Ν": 3, "Ι": 1, "Η": 0}
        return sum(pts[f["r"]] for f in form) / len(form)


def calibrate_football(p, cfg):
    """Διόρθωση «φαβορί–αουτσάιντερ»: στο backtest 3 σεζόν (15.910 αγώνες, κλείσιμο Pinnacle) τα φαβορί (≥50%) βγαίνουν
    ΣΥΧΝΟΤΕΡΑ από όσο λέει η αγορά και τα αουτσάιντερ (<30%) λιγότερο. Εφαρμόζεται το `shrink` (π.χ. 50%) της μέτρησης, γιατί είναι θορυβώδης.
    Επιστρέφει (p_διορθωμένη, μονάδες διόρθωσης)."""
    c = (cfg or {}).get("calibration") or {}
    if not c.get("enabled", False):
        return p, 0.0
    sh = float(c.get("shrink", 0.5))
    for lo, hi, d in c.get("football_1x2", []):
        if lo <= p < hi:
            return min(0.97, max(0.01, p + sh * d)), sh * d
    return p, 0.0


def _cand(ctx, key, p_model, odds_row=None, q=None, extra=None, blend=0.5):
    m = ctx.m
    market, sel, line = key
    # ΤΙΜΗ ΔΕΛΤΙΟΥ = η τιμή του Stoiximan όπου υπάρχει (αυτή που παίζει ο χρήστης)· αλλιώς η καλύτερη που βρήκαμε. Η καλύτερη τιμή ΑΛΛΟΥ (π.χ. ψηλότερη σε πρακτορείο που
    # ο χρήστης δεν έχει) είναι ~5% πάνω από του Stoiximan και φούσκωνε τις αποδόσεις και το ROI (βρέθηκε 19/11/2026 με το δελτίο 12 σκελών)
    price = ((odds_row.get("stx_price") or odds_row.get("best_price") or odds_row["price"])) if odds_row else None
    # Χωρίς τιμή Stoiximan η «καλύτερη τιμή» είναι από άλλο πρακτορείο: την κατεβάζουμε στο επίπεδο που δίνει συνήθως το Stoiximan (28/12/2026)
    estimated = bool(price and not odds_row.get("stx_price") and str(odds_row.get("best_source") or "").endswith("_max"))
    if estimated:
        price = max(1.01, round(price * (1 - float((ctx.cfg.get("selection") or {}).get("max_price_haircut", 0))), 2))
    p = (blend * p_model + (1 - blend) * q) if (odds_row and q is not None) else p_model
    # ΠΛΑΦΟΝ ΑΙΣΙΟΔΟΞΙΑΣ ΜΟΝΤΕΛΟΥ (27/11/2026): όταν το δικό μας μοντέλο είναι ΠΙΟ αισιόδοξο από την αγορά κατά ≥4 μονάδες, τα σκέλη κέρδισαν
    # 51% έναντι 62% αναμενόμενου (n=61, z=−1.9, ROI μονό −23%)· όταν συμφωνεί ή είναι πιο συντηρητικό, βγαίνουν κανονικά. Άρα δεν «πιστεύουμε»
    # το μοντέλο πάνω από την αγορά + `selection.market_cap` μονάδες.
    mcap = (ctx.cfg.get("selection") or {}).get("market_cap")
    if mcap is not None and odds_row and q is not None:
        p = min(p, q + float(mcap))
    p_raw, cal_d = p, 0.0
    if ctx.sport == "football" and market == "1X2" and odds_row and q is not None:
        p, cal_d = calibrate_football(p, ctx.cfg)
    mv = ctx.moves.get(key)
    c = {
        "match_id": m["match_id"], "league": m["league"], "league_name": ctx.lg["name"], "sport": ctx.sport,
        "kickoff": m["kickoff"], "home": ctx.home, "away": ctx.away,
        "market": market, "selection": sel, "line": line, "family": MARKET_FAMILY.get(market, market),
        "label": label(market, sel, line, ctx.home, ctx.away, extra),
        "odds": price, "p_model": p_model, "p_market": q, "p": p, "p_raw": p_raw, "cal": cal_d,
        "q_sharp": bool(q is not None and key in (getattr(ctx, "sharp", None) or {})),     # η πιθανότητα βγήκε από Pinnacle (devig)
        "min_play": (round(1 / p, 2) if (price and p > 0) else None),
        "edge": (p * price - 1) if price else None,
        "best_source": ("stoiximan" if odds_row.get("stx_price") else odds_row.get("best_source")) if odds_row else None,
        "best_other": (odds_row.get("best_price"), odds_row.get("best_source")) if odds_row else None,
        "fair_odds": 1 / p_model if p_model > 0 else None,
        "move": mv, "extra": extra or {}, "source": odds_row["source"] if odds_row else None,
        "exp": ctx.exp, "form_home": ctx.form_home, "form_away": ctx.form_away, "h2h": ctx.h2h,
        "warnings": [], "blocked": set(), "why": [],
    }
    notes, tail = [], []
    if estimated:
        notes.append(f"Τιμή: εκτίμηση για Stoiximan {price:.2f} (δεν έχουμε τη δική του σήμερα)· έλεγξέ την πριν παίξεις")
    if q is not None and key in (getattr(ctx, "sharp", None) or {}):
        qc = (getattr(ctx, "q_cons", None) or {}).get(key)
        notes.append(f"Βάση πιθανότητας: Pinnacle {q * 100:.0f}%" + (f" (μέσος όρος αγοράς {qc * 100:.0f}%)" if qc else "") + " — πρακτορείο αναφοράς")
    if market != "PLAYER":
        sn = ctx.standing_note()
        inj = ctx.injury_note()
        if not inj:
            # Να ξέρεις αν «δεν βρέθηκε τίποτα» σημαίνει «κανείς δεν λείπει» ή «δεν έχουμε δεδομένα για αυτή τη λίγκα»
            if ctx.sport in ("basketball", "nfl") or ctx.m["league"] == "EPL":
                inj = "Τραυματισμοί · κανένας βασικός δηλωμένος (ESPN/FPL)"
            elif ctx.sport == "football":
                inj = "Τραυματισμοί · ΔΕΝ έχουμε δεδομένα για αυτή τη λίγκα — έλεγξε τα νέα των ομάδων πριν παίξεις"

        ln, lw = ctx.lineup_note()
        nn = ctx.news_note()
        rf = (f"Διαιτητές (Euroleague): {ctx.referee} · ενημερωτικό, δεν επηρεάζει τον υπολογισμό"
              if ctx.referee and str(ctx.m["match_id"]).startswith("euroleague:") else None)
        notes += [x for x in (inj, nn, sn, ln, rf) if x]
        if lw:
            c["warnings"].append(lw)
    if cal_d > 0.004 and q is not None:
        tail.append(f"Πιθανότητα {p * 100:.0f}%: η αγορά δίνει {p_raw * 100:.0f}% και τα φαβορί αυτού του επιπέδου βγαίνουν στο ιστορικό "
                    f"λίγο συχνότερα (+{cal_d * 100:.1f} μονάδες)")
    c["notes"], c["notes_tail"] = notes, tail
    if (ctx.cfg or {}).get("_learn"):
        from . import learn
        learn.apply(c, ctx.cfg["_learn"], ctx.cfg)          # διόρθωση βαθμονόμησης από τα αποτελέσματά μας
    return c


def _avoided(key, avoid, sport) -> bool:
    """Επιλογές που το backtest έδειξε σταθερά ζημιογόνες (config: selection.avoid)."""
    market, sel, line = key
    for a in avoid:
        if a.get("sport", "football") != sport:
            continue
        if a.get("market") == market and a.get("selection") in (None, sel) and a.get("line") in (None, line):
            return True
    return False


def verdict_line(c, ctx):
    """Το συμπέρασμα στο τέλος του «γιατί»: ΑΞΙΖΕΙ / ΑΞΙΖΕΙ ΜΕ ΕΠΙΦΥΛΑΞΕΙΣ / ΟΡΙΑΚΟ, με τους λόγους υπέρ και κατά.
    «Αξίζει» σημαίνει ότι η τιμή είναι πάνω από το σημείο ισορροπίας της πιθανότητας της αγοράς· ΔΕΝ είναι εγγύηση ότι θα βγει."""
    price, mp = c.get("odds"), c.get("min_play")
    if not price or not mp:
        pi = c.get("play_if")
        return f"Συμπέρασμα: παίξ' το ΜΟΝΟ αν το πρακτορείο σου δίνει απόδοση ≥ {pi:.2f} (δεν βρήκαμε τιμή αγοράς)." if pi else None
    pro, con = [], []
    side = {"1X2": {"1": "home", "2": "away"}, "ML": {"HOME": "home", "AWAY": "away"}}.get(c["market"], {}).get(c["selection"])
    if side:
        team, opp = (ctx.home, ctx.away) if side == "home" else (ctx.away, ctx.home)
        fm = (ctx.form_home if side == "home" else ctx.form_away)[:6]
        fo = (ctx.form_away if side == "home" else ctx.form_home)[:6]
        if fm:
            w = sum(1 for x in fm if x["r"] == "Ν")
            if w >= 4:
                pro.append(f"{team}: {w} νίκες στα τελευταία {len(fm)}")
            elif w <= 1:
                con.append(f"{team}: μόνο {w} νίκη στα τελευταία {len(fm)}")
        if fo:
            wo = sum(1 for x in fo if x["r"] == "Ν")
            if wo <= 1:
                pro.append(f"{opp}: μόνο {wo} νίκη στα τελευταία {len(fo)}")
            elif wo >= 5:
                con.append(f"{opp}: {wo} νίκες στα τελευταία {len(fo)}")
        try:
            r1, r2 = ctx.db.standing_for(ctx.m["league"], team), ctx.db.standing_for(ctx.m["league"], opp)
            if r1 and r2 and r1.get("rank") and r2.get("rank"):
                gap = r2["rank"] - r1["rank"]
                if gap >= 6:
                    pro.append(f"βαθμολογία: {team} {r1['rank']}ος, {opp} {r2['rank']}ος")
                elif gap <= -6:
                    con.append(f"βαθμολογία: {team} {r1['rank']}ος, {opp} {r2['rank']}ος")
        except Exception:
            pass

        def key_out(t):
            return [r["player"] for r in ctx.lineups if r["team"] == t and r["status"] == "missing" and r["source"] in ("espn", "fpl") and "|" in (r.get("reason") or "")]
        ko, oo = key_out(team), key_out(opp)
        if ko:
            con.append(f"λείπουν βασικοί του {team} ({', '.join(ko[:2])})")
        if oo:
            pro.append(f"λείπουν βασικοί του {opp} ({', '.join(oo[:2])})")
    con += list(c.get("warnings") or [])[:2]
    ok = price >= mp
    gap = mp / price - 1                      # πόσο % πάνω από την τιμή βρίσκεται το σημείο ισορροπίας
    verdict = ("ΑΞΙΖΕΙ ΜΕ ΕΠΙΦΥΛΑΞΕΙΣ" if con else "ΑΞΙΖΕΙ") if ok else ("ΟΡΙΑΚΟ" if gap <= 0.05 else "ΔΕΝ ΑΞΙΖΕΙ ΣΤΗΝ ΤΙΜΗ")
    out = (f"Συμπέρασμα: {verdict} — η αγορά δίνει {c['p'] * 100:.0f}% και η τιμή {price:.2f} "
           f"{'είναι πάνω από' if ok else 'είναι ΚΑΤΩ από'} το σημείο ισορροπίας {mp:.2f}")
    if pro:
        out += " · υπέρ: " + "; ".join(pro)
    if con:
        out += " · κατά: " + "; ".join(con)
    if not ok:
        out += f" · παίξ' το μόνο αν το πρακτορείο σου δίνει ≥ {mp:.2f}"
    return out + "."


def fresh_odds(rows, max_age_h, now) -> list:
    """Κρύβει τιμές παλιότερες από το όριο της πηγής τους (`selection.odds_max_age_h`)· πηγές χωρίς όριο μένουν όπως είναι."""
    lim = {src: iso(now - timedelta(hours=float(h))) for src, h in (max_age_h or {}).items()}
    return [r for r in rows if r["fetched_at"] >= lim.get(r["source"], "")]


def build_candidates(db, cfg, models, now):
    """Επιστρέφει dict: with_odds (λίστα), fair (λίστα χωρίς απόδοση), contexts (match_id -> ctx)."""
    sel_cfg = cfg["selection"]
    leagues = {lg["id"]: lg for lg in cfg["leagues"]}
    horizon = now + timedelta(hours=cfg["slip"]["hours_ahead"])
    if cfg["slip"].get("single_day", True):
        # ΜΟΝΟ αγώνες της τρέχουσας «ημέρας στοιχημάτων» (ως 06:00 ώρα Ελλάδας της επόμενης): κάθε δελτίο ανήκει σε μία ημέρα (17/11/2026)
        from zoneinfo import ZoneInfo
        from .util import DAY_START_HOUR
        loc = now.astimezone(ZoneInfo(cfg["timezone"]))
        edge = loc.replace(hour=DAY_START_HOUR, minute=0, second=0, microsecond=0)
        if loc >= edge:
            edge += timedelta(days=1)
        horizon = min(horizon, edge)
    upcoming = [m for m in db.matches(status="scheduled", since=iso(now + timedelta(minutes=20)),
                                      until=iso(horizon)) if m["league"] in leagues and not leagues[m["league"]].get("scout")]   # scout: μόνο καταγραφή ιστορικού, ΔΕΝ μπαίνει σε δελτία
    b = sel_cfg["market_blend"]
    b_fb = sel_cfg.get("market_blend_football", b)    # ποδόσφαιρο: backtest -> βάρος μοντέλου 0
    avoid = sel_cfg.get("avoid") or []
    min_g = sel_cfg["min_team_matches"]
    with_odds, fair, contexts, prop_cands, skipped = [], [], {}, [], []
    fm, bms, cms, pm = models.get("football"), models.get("basketball", {}), models.get("counts", {}), models.get("players")

    for m in upcoming:
        lg = leagues[m["league"]]
        ctx = MatchContext(m, lg, models, db, cfg)
        rows_now = fresh_odds(db.odds_for(m["match_id"]), sel_cfg.get("odds_max_age_h"), now)
        odds = _best_odds(rows_now)
        q = _devig(odds) if odds else {}
        # Pinnacle = το «πιο ακριβές» πρακτορείο (τιμές κλεισίματος Pinnacle χρησιμοποιήθηκαν και στη βαθμονόμηση 15.910 αγώνων)· όπου έχουμε
        # πλήρη αγορά του, αυτό γίνεται η βάση της πιθανότητας· αλλιώς μένει η συναίνεση των πρακτορείων
        pin = {(r["market"], r["selection"], r["line"]): r for r in rows_now if r["source"] == "pinnacle"}
        ctx.q_cons = dict(q)
        ctx.sharp = _devig_full(pin) if pin else {}
        q.update(ctx.sharp)
        probs = {}                       # key -> (p_model, extra)

        if lg["sport"] == "football":
            if fm and fm.known(m["home"], min_g) and fm.known(m["away"], min_g):
                pred = fm.predict(m["home"], m["away"])
                for k, v in fm.market_probs(pred).items():
                    probs[k] = (v, None)
                g = np.add.outer(np.arange(pred.matrix.shape[0]), np.arange(pred.matrix.shape[1]))
                for (mk, s, l) in odds:
                    if mk == "OU" and l is not None and (mk, s, l) not in probs and l % 1:
                        ov = float(pred.matrix[g > l].sum())
                        probs[("OU", "OVER", l)], probs[("OU", "UNDER", l)] = (ov, None), (1 - ov, None)
                ctx.model = fm
                ctx.mat = pred.matrix                # για το Bet Builder (κοινές πιθανότητες ίδιου αγώνα)
                ctx.exp = f"{pred.lam_home:.2f} – {pred.lam_away:.2f} γκολ"
                ctx.form_home, ctx.form_away = fm.form(m["home"], 10), fm.form(m["away"], 10)
                ctx.h2h = fm.h2h(m["home"], m["away"])
                ctx.form_home_v, ctx.form_away_v = fm.form_venue(m["home"], True, 10), fm.form_venue(m["away"], False, 10)
            for metric, cm in cms.items():
                if not (cm.known(m["home"], 5) and cm.known(m["away"], 5)):
                    continue
                pr = cm.predict(m["home"], m["away"], m["league"], ctx.referee if metric == "cards" else None)
                ctx.counts[metric] = pr
                mk = COUNT_MARKET[metric]
                lines = set(pr["lines"]) | {l for (k2, s, l) in odds if k2 == mk and l is not None}
                for L in lines:
                    if L not in pr["lines"]:
                        continue
                    probs[(mk, "OVER", L)] = (pr["lines"][L], None)
                    probs[(mk, "UNDER", L)] = (1 - pr["lines"][L], None)
                if metric == "corners":
                    probs[("CORNERS_MORE", "HOME", None)] = (pr["more_home"], None)
                    probs[("CORNERS_MORE", "AWAY", None)] = (pr["more_away"], None)
            if pm:
                for team in (m["home"], m["away"]):
                    starters = [r for r in ctx.lineups if r["team"] == team and r["status"] == "starter"]
                    confirmed = any(r["confirmed"] for r in starters)
                    if starters:
                        players = [(r["player"], confirmed) for r in starters]
                    else:   # χωρίς ενδεκάδα: πιθανοί βασικοί από το ιστορικό
                        players = [(pl, False) for (tk, pl) in pm.hist if tk == pm_key(pm, team)
                                   and pm.probable_starter(team, pl)]
                    absent = {r["player"] for r in ctx.absences(team)}
                    for pl, conf in players:
                        if pl in absent:
                            continue
                        pr = pm.predict(team, pl)
                        if not pr:
                            continue
                        for prop, d in pr["props"].items():
                            for k, pk in d["p"].items():
                                key = ("PLAYER", f"{pl}|{prop}", float(k))
                                probs[key] = (pk, {"player": pl, "team": team, "prop": prop, "k": k,
                                                   "confirmed": conf, "stats": d, "exp_min": pr["exp_min"]})
        else:
            bm = bms.get(m["league"])
            if bm and bm.known(m["home"], min_g) and bm.known(m["away"], min_g):
                pred = bm.predict(m["home"], m["away"])
                lines = defaultdict(list)
                for (mk, s, l) in odds:
                    if mk in ("TOTAL", "SPREAD") and l is not None and l % 1:
                        lines[mk].append(l)
                for k, v in bm.market_probs(pred, lines).items():
                    probs[k] = (v, None)
                ctx.model = bm
                ctx.bpred, ctx.brho = pred, getattr(bm, "rho_mt", 0.0)       # για το Bet Builder
                ctx.exp = f"{pred.exp_home:.0f} – {pred.exp_away:.0f} πόντοι"
                ctx.form_home, ctx.form_away = bm.form(m["home"], 10), bm.form(m["away"], 10)
                ctx.h2h = bm.h2h(m["home"], m["away"])
                ctx.form_home_v, ctx.form_away_v = bm.form_venue(m["home"], True, 10), bm.form_venue(m["away"], False, 10)
        try:
            from . import props as _props
            pc_ = _props.build(ctx, db, cfg)
        except Exception as e:                       # πειραματική κατηγορία: ποτέ δεν χαλάει τις υπόλοιπες
            pc_ = []
            log.error("Πόντοι NBA %s: %s", m["match_id"], e)
        prop_cands += pc_
        if not probs:
            skipped.append({"m": m, "lg": lg, "referee": ctx.referee,
                            "odds": {f"{k[0]}|{k[1]}|{k[2]}": r["price"] for k, r in odds.items() if k[0] in ("1X2", "ML", "TOTAL", "OU") and k[2] in (None, 2.5)}})
            continue
        contexts[m["match_id"]] = ctx

        for key, (pm_, extra) in probs.items():
            orow = odds.get(key)
            c = _cand(ctx, key, pm_, orow, q.get(key), extra, blend=b_fb if lg["sport"] == "football" else b)
            rules.apply(c, ctx, cfg)
            c["why"] = c.pop("notes", []) + rules.reasons(c, ctx, cms) + c.pop("notes_tail", [])
            v_ = verdict_line(c, ctx)
            if v_:
                c["verdict"] = v_
                c["why"].append(v_)
            if orow:
                if _avoided(key, avoid, lg["sport"]):
                    continue
                if sel_cfg["min_odds"] <= orow["price"] <= sel_cfg["max_odds_any"]:
                    with_odds.append(c)
            elif key[0] in ("CORNERS", "CORNERS_MORE", "CARDS", "THROWINS", "PLAYER"):
                fair_o = 1 / pm_ if pm_ > 0 else 99
                if pm_ >= sel_cfg["fair_min_prob"] and fair_o >= sel_cfg["fair_min_odds"]:
                    c["play_if"] = round((1 / pm_) * (1 + sel_cfg["fair_value_margin"]), 2)
                    fair.append(c)
    return {"with_odds": with_odds, "fair": fair, "contexts": contexts, "props": prop_cands, "skipped": skipped}


def pm_key(pm, team):
    from .util import norm_team
    return norm_team(team, pm.aliases)


# =====================================================================
#  Δελτία
# =====================================================================
US_SPORTS = ("basketball", "nfl")      # αθλήματα «πόντων» με αγορές ML/SPREAD/TOTAL· μετράνε μαζί στο όριο max_basketball_legs


def build_slip(cands, lo, hi, min_legs, max_legs, cfg, exclude=frozenset(), max_basket=99,
               step=0.02, keep=6, require_families=None, objective="p"):
    """Group-knapsack DP: το πολύ μία επιλογή ανά αγώνα, μέγιστο Σlog(p),
    με συνολική απόδοση στο [lo, hi]."""
    max_per_league = cfg["selection"]["max_legs_per_league"]
    llo, lhi = math.log(lo), math.log(hi)
    W = int(lhi / step) + 1
    by_match = defaultdict(list)
    for c in cands:
        if c["match_id"] not in exclude and c.get("odds"):
            by_match[c["match_id"]].append(c)
    states = {(0, 0): [(0.0, ())]}
    for mid, items in by_match.items():
        items = sorted(items, key=lambda c: -c["p"])[:8]
        new = {k: list(v) for k, v in states.items()}
        for (k, w), sols in states.items():
            if k >= max_legs:
                continue
            for it in items:
                w2 = w + int(round(math.log(it["odds"]) / step))
                if w2 > W:
                    continue
                for score, legs in sols:
                    if sum(1 for l in legs if l["league"] == it["league"]) >= max_per_league:
                        continue
                    if it["sport"] in US_SPORTS and sum(1 for l in legs if l["sport"] in US_SPORTS) >= max_basket:
                        continue
                    new.setdefault((k + 1, w2), []).append((score + math.log(it["odds"] if objective == "odds" else it["p"]), legs + (it,)))
        for key in new:
            new[key] = sorted(new[key], key=lambda x: -x[0])[:keep]
        states = new
    best = None
    for (k, w), sols in states.items():
        if k < min_legs or w * step < llo - 2 * step:
            continue
        for score, legs in sols:
            tot = math.prod(l["odds"] for l in legs)
            if not (lo <= tot <= hi):
                continue
            if require_families and len({l["family"] for l in legs}) < require_families:
                continue
            if best is None or score > best[0]:
                best = (score, legs)
    if not best:
        return None
    legs = sorted(best[1], key=lambda l: l["kickoff"])
    total = math.prod(l["odds"] for l in legs)
    from . import learn
    p, p_ind = learn.slip_probability(legs, cfg)             # με συσχέτιση σκελών (ίδια λίγκα/τύπος αγοράς)
    pq = [l["p_market"] for l in legs if l["p_market"]]
    return {"legs": list(legs), "total_odds": total, "p_win": p, "p_ind": p_ind,
            "p_market": math.prod(pq) if len(pq) == len(legs) else None, "ev": p * total - 1}


def strongest_slip(cands, bc, cfg):
    """Όλα τα δυνατά σκέλη της ημέρας σε ένα δελτίο: το πιο πιθανό σκέλος ανά αγώνα, από το πιο πιθανό προς το λιγότερο, χωρίς εύρος απόδοσης.
    Όρια μόνο για διασπορά (ανά λίγκα, μπάσκετ) και `max_legs`. Δεν βγαίνει δελτίο αν τα σκέλη είναι λιγότερα από `min_legs`."""
    best = {}
    for c in cands:
        if c.get("odds") and (c["match_id"] not in best or c["p"] > best[c["match_id"]]["p"]):
            best[c["match_id"]] = c
    legs, per_lg, basket = [], defaultdict(int), 0
    for c in sorted(best.values(), key=lambda c: -c["p"]):
        if len(legs) >= bc.get("max_legs", 10):
            break
        if per_lg[c["league"]] >= cfg["selection"]["max_legs_per_league"]:
            continue
        if c["sport"] in US_SPORTS and basket >= bc.get("max_basketball_legs", 2):
            continue
        per_lg[c["league"]] += 1
        basket += c["sport"] in US_SPORTS
        legs.append(c)
    if len(legs) < bc.get("min_legs", 2):
        return None
    legs = [dict(l, pin_ok=bool(l.get("q_sharp") and (l.get("edge") or 0) >= 0)) for l in sorted(legs, key=lambda l: l["kickoff"])]
    total = math.prod(l["odds"] for l in legs)
    from . import learn
    p, p_ind = learn.slip_probability(legs, cfg)
    pq = [l["p_market"] for l in legs if l["p_market"]]
    return {"legs": legs, "total_odds": total, "p_win": p, "p_ind": p_ind,
            "p_market": math.prod(pq) if len(pq) == len(legs) else None, "ev": p * total - 1}


def tier_cfg(cfg, tier):
    """Αντίγραφο του config για επίπεδο ρίσκου (strong/balanced/bold): μετατοπίζει το `min_leg_prob` κάθε λίστας
    και εφαρμόζει τις ειδικές τιμές του `tiers.<tier>` (π.χ. άλλο εύρος απόδοσης). balanced = το config όπως είναι."""
    import copy
    t = (cfg.get("tiers") or {}).get(tier) or {}
    if not t:
        return cfg
    c = copy.deepcopy(cfg)
    d = float(t.get("leg_prob_delta", 0))
    for name, lst in c["lists"].items():
        if name in ("x10", "x30", "x100", "duo", "top2", "best", "morning"):
            continue            # λαχεία: το όριο σκέλους ΔΕΝ χαλαρώνει στο «Χαμηλή πιθανότητα» (28/11/2026: δελτίο 100+ με σκέλη ~58% δεν ήταν «safe»)
        if isinstance(lst, dict) and "min_leg_prob" in lst:
            lst["min_leg_prob"] = round(min(0.92, max(0.45, lst["min_leg_prob"] + d)), 3)
    c["lists"]["recommended"]["single_min_prob"] = round(min(0.92, c["lists"]["recommended"]["single_min_prob"] + d), 3)
    for k, v in t.items():
        if k != "leg_prob_delta" and k in c["lists"]:
            c["lists"][k].update(v)
    return c


def thing_key(c) -> tuple:
    """«Το ίδιο πράγμα» σε έναν αγώνα: αγορά-οικογένεια + επιλογή (π.χ. Over 1.5 και Over 2.5 γκολ = το ίδιο πράγμα· Over 2.5 και BTTS = διαφορετικά)."""
    return (c["match_id"], c.get("family") or c.get("market"), c.get("selection"))


def contradicts(a, b) -> bool:
    """Δύο σκέλη στον ΙΔΙΟ αγώνα που δεν γίνεται να κερδίσουν και τα δύο (π.χ. νίκη Spurs / νίκη Knicks, Over 2.5 / Under 2.5)."""
    if a["match_id"] != b["match_id"] or a["market"] != b["market"] or a["selection"] == b["selection"]:
        return False
    if a["market"] in ("1X2", "ML", "BTTS", "CORNERS_MORE"):
        return True
    if {a["selection"], b["selection"]} == {"OVER", "UNDER"}:
        over, under = (a, b) if a["selection"] == "OVER" else (b, a)
        return over["line"] >= under["line"]
    return False


def build_lists(cands: dict, cfg, exclude=None, exclude_things=None, against=None) -> dict:
    """Όλες οι λίστες/δελτία της ημέρας. Επιστρέφει dict list_id -> περιεχόμενο.
    exclude: σύνολο match_id που ΔΕΝ επιτρέπονται (π.χ. για «επιπλέον δελτίο» με εντελώς διαφορετικούς αγώνες από το κύριο).
    against: σκέλη άλλων δελτίων της ημέρας· αποκλείονται οι αντίθετες επιλογές στον ίδιο αγώνα (27/12/2026)."""
    if exclude or exclude_things or against:
        ex, et = set(exclude or ()), set(exclude_things or ())
        okc = lambda c: c["match_id"] not in ex and thing_key(c) not in et and not any(contradicts(c, l) for l in against or ())
        cands = {**cands, "with_odds": [c for c in cands["with_odds"] if okc(c)],
                 "fair": [c for c in cands["fair"] if okc(c)],
                 "props": [c for c in cands.get("props", []) if okc(c)]}
    L = cfg["lists"]
    wo = cands["with_odds"]
    ok = [c for c in wo if (c["edge"] or 0) >= cfg["selection"]["min_edge"]]
    not_blocked = lambda c, what: what not in c["blocked"]
    out = {}

    # ⭐ Προτεινόμενο: 2–3 σκέλη, όλοι οι κανόνες, + ένα μονό
    rc = L["recommended"]
    pool = [c for c in ok if not_blocked(c, "recommended") and c["p"] >= rc["min_leg_prob"]
            and c["odds"] <= rc["max_leg_odds"]]
    # Μέρα με ΛΙΓΟ ποδόσφαιρο (π.χ. Δευτέρα: 2 ματς LaLiga 2 + 8 NBA): αλλιώς το δελτίο θα ήταν αδύνατο με 1 σκέλος μπάσκετ.
    n_fb = len({c["match_id"] for c in pool if c["sport"] == "football"})
    max_basket = rc["max_basketball_legs"]
    thin = n_fb < rc.get("thin_football_matches", 4)
    if thin:
        max_basket = max(max_basket, rc.get("max_basketball_legs_thin", 2))
    slip = build_slip(pool, rc["min_total"], rc["max_total"], rc["min_legs"], rc["max_legs"], cfg, max_basket=max_basket)
    if slip:
        slip["thin_day"] = thin and sum(1 for l in slip["legs"] if l["sport"] in US_SPORTS) > rc["max_basketball_legs"]
    used = {l["match_id"] for l in slip["legs"]} if slip else set()
    spool = [c for c in ok if not_blocked(c, "recommended") and c["p"] >= rc["single_min_prob"]
             and rc["single_min_odds"] <= c["odds"] <= rc["single_max_odds"] and c["match_id"] not in used]
    singles = sorted(spool, key=lambda c: -(c["p"] * 0.7 + (c["edge"] or 0) * 0.3))
    out["recommended"] = {"slip": slip, "single": singles[0] if singles else None}

    # 🎯 Top2 «πιο δυνατά παιχνίδια» (22/12/2026, από το σκιώδες top2): ακριβώς 2 σκέλη με p ≥ 70%, ίδιοι κανόνες φίλτρου με το Προτεινόμενο
    tc = L.get("top2")
    if tc:
        tpool = [c for c in ok if not_blocked(c, "recommended") and c["p"] >= tc["min_leg_prob"] and c["odds"] <= tc.get("max_leg_odds", rc["max_leg_odds"])]
        if tc.get("require_value", False):       # 23/12/2026: μόνο σκέλη όπου η απόδοση δεν είναι κάτω από το σημείο ισορροπίας («αξίζει από»)
            tpool = [c for c in tpool if c.get("min_play") is None or round(c["odds"], 2) >= round(c["min_play"], 2)]
        out["top2"] = {"slip": build_slip(tpool, tc["min_total"], tc["max_total"], tc["min_legs"], tc["max_legs"], cfg, max_basket=max(tc.get("max_basketball_legs", 1), 2 if thin else 0))}
    else:
        out["top2"] = {"slip": None}

    # 💪 Τα πιο δυνατά (2/1/2027, αίτημα χρήστη): ΧΩΡΙΣ στόχο απόδοσης. Από ΟΛΟΥΣ τους αγώνες κρατάμε μόνο τα πολύ δυνατά σκέλη (ένα ανά αγώνα, το πιο πιθανό)
    bc_ = L.get("best")
    if bc_ and bc_.get("enabled", True):
        bpool = [c for c in ok if not_blocked(c, "recommended") and c["p"] >= bc_["min_leg_prob"] and (c["edge"] or 0) >= bc_.get("min_edge", -1)
                 and c["odds"] <= bc_.get("max_leg_odds", 99)]
        out["best"] = {"slip": strongest_slip(bpool, bc_, cfg)}
    else:
        out["best"] = {"slip": None}

    # 🛡️ Safe: μεμονωμένα με την υψηλότερη πιθανότητα
    sc = L["safe"]
    safe = sorted([c for c in ok if not_blocked(c, "safe") and c["odds"] >= sc["min_odds"]],
                  key=lambda c: -c["p"])
    seen, safe_list = set(), []
    for c in safe:
        if c["match_id"] in seen:
            continue
        seen.add(c["match_id"])
        safe_list.append(c)
        if len(safe_list) >= sc["count"]:
            break
    # Safe ΔΕΛΤΙΟ: ένα δελτίο με τις πιο πιθανές επιλογές (ο χρήστης παίζει μόνο δελτία, όχι μονά)
    spool = [c for c in ok if not_blocked(c, "safe") and c["odds"] >= sc["min_odds"] and c["p"] >= sc.get("min_leg_prob", 0)]
    out["safe"] = {"picks": safe_list,
                   "slip": build_slip(spool, sc["min_total"], sc["max_total"], sc["min_legs"], sc["max_legs"], cfg,
                                      max_basket=sc.get("max_basketball_legs", 1)) if "min_total" in sc else None}

    # ☀️ ΠΡΩΙΝΟ ΔΕΛΤΙΟ (30/11/2026, αίτημα χρήστη): μόνο αγώνες με έναρξη μέσα στο παράθυρο ωρών (Ελλάδα), ≥3 ΠΟΛΥ σίγουρα σκέλη (p ≥ 75%) με Pinnacle· αν δεν
    # υπάρχουν αρκετά, ΔΕΝ βγαίνει δελτίο. Φτιάχνεται ΠΡΩΤΟ (βλ. main.save_lists) ώστε να πάρει τους δυνατότερους αγώνες του παραθύρου.
    mc = L.get("morning") or {}
    if mc and mc.get("enabled", True):
        from zoneinfo import ZoneInfo
        _tz = ZoneInfo(cfg["timezone"])
        fh, th = int(mc.get("from_hour", 10)), int(mc.get("to_hour", 17))
        inwin = lambda c: fh <= parse_iso(c["kickoff"]).astimezone(_tz).hour < th
        _mk = set(mc.get("markets") or [])                  # προαιρετικά: μόνο αυτές οι αγορές (π.χ. ["OU", "TOTAL"] για πρωινό Over)
        _weak_ok = bool(mc.get("ignore_weak", False))        # πειραματικά (σκιώδη) πρωινά: δεν αποκλείουμε «αδύναμες» αγορές, για να τις μετρήσουμε
        mpool = [c for c in ok if (_weak_ok or (not_blocked(c, "recommended") and not_blocked(c, "safe"))) and (not _mk or c["market"] in _mk) and c["p"] >= mc["min_leg_prob"]
                 and mc.get("min_odds", 1.1) <= c["odds"] <= mc.get("max_leg_odds", 1.7) and (c.get("q_sharp") or not mc.get("require_sharp", True)) and inwin(c)]
        out["morning"] = {"slip": build_slip(mpool, mc["min_total"], mc["max_total"], mc["min_legs"], mc["max_legs"], cfg,
                                              max_basket=mc.get("max_basketball_legs", 99), objective=mc.get("objective", "p"))}
    else:
        out["morning"] = {"slip": None}

    # 🎯 10+ · 🔥 30+ · 🎰 100+
    for lid in ("x10", "x30", "x100", "duo"):
        x = L[lid]
        pool = [c for c in ok if not_blocked(c, "slips") and c["p"] >= x.get("min_leg_prob", 0)]
        out[lid] = {"slip": build_slip(pool, x["min_total"], x["max_total"], x["min_legs"], x["max_legs"], cfg,
                                       max_basket=x.get("max_basketball_legs", 99))}

    # ⚽ Μόνο Over/Under γκολ
    oc = L["overs"]
    goals = [c for c in ok if c["market"] in ("OU", "BTTS") and not_blocked(c, "slips")
             and c["p"] >= oc.get("min_leg_prob", 0)]
    if oc.get("only_over"):
        goals = [c for c in goals if c["selection"] in ("OVER", "YES")]
    out["overs"] = {"picks": sorted(goals, key=lambda c: -c["p"])[:oc["count"]],
                    "slip": build_slip(goals, oc["min_total"], oc["max_total"], oc["min_legs"], oc["max_legs"], cfg)}

    # ⚽⚽ BTTS: και οι δύο ομάδες σκοράρουν (YES) ή όχι (NO)· πιθανότητες από την αγορά (Pinnacle όπου υπάρχει)
    bc = L.get("btts")
    if bc:
        bt = [c for c in ok if c["market"] == "BTTS" and not_blocked(c, "slips") and c["p"] >= bc.get("min_leg_prob", 0)]
        out["btts"] = {"picks": sorted(bt, key=lambda c: -c["p"])[:bc["count"]],
                       "slip": build_slip(bt, bc["min_total"], bc["max_total"], bc["min_legs"], bc["max_legs"], cfg)}
    else:
        out["btts"] = {"picks": [], "slip": None}

    # 🏀 Πόντοι παικτών NBA (πειραματικό, μόνο παπέρ): ένα σκέλος ανά αγώνα
    nc = L.get("nba_pts")
    pp = [c for c in cands.get("props", []) if c["p"] >= nc.get("min_leg_prob", 0)] if nc else []
    out["nba_pts"] = {"picks": sorted(pp, key=lambda c: -c["p"])[:nc["count"]] if nc else [],
                      "slip": build_slip(pp, nc["min_total"], nc["max_total"], nc["min_legs"], nc["max_legs"], cfg, max_basket=99) if nc and len(pp) >= nc["min_legs"] else None}

    # 🚩 Κόρνερ · 🟨 Κάρτες · ↔️ Πλάγια · 👤 Παίκτες (με ή χωρίς απόδοση)
    for lid, fam in (("corners", "corners"), ("cards", "cards"), ("throw_ins", "throw_ins"), ("players", "players")):
        x = L[lid]
        priced = [c for c in wo if c["family"] == fam and (c["edge"] or 0) >= x["min_edge"]
                  and c["p"] >= x.get("min_leg_prob", 0.55)]
        unpriced = [c for c in cands["fair"] if c["family"] == fam]
        if fam == "players":
            priced = [c for c in priced if c["extra"].get("confirmed") or x["allow_probable"]]
        allp = _one_per_match_line(sorted(priced + unpriced, key=lambda c: -c["p"]), fam)
        slip = (build_slip(priced, x["min_total"], x["max_total"], x["min_legs"], x["max_legs"], cfg)
                if len(priced) >= x["min_legs"] else None)
        if slip is None and unpriced:
            # Χωρίς αποδόσεις πρακτορείου: δελτίο με «δίκαιες» αποδόσεις (η ελάχιστη απόδοση «παίξ' το αν ≥» κάθε επιλογής).
            fair_pool = [dict(c, odds=c["play_if"], edge=None, fair=True) for c in _one_per_match_line(
                sorted(unpriced, key=lambda c: -c["p"]), fam) if c.get("play_if") and c["p"] >= x.get("min_leg_prob", 0.55)]
            if len(fair_pool) >= x["min_legs"]:
                slip = build_slip(fair_pool, x.get("fair_min_total", 1.5), x["max_total"], x["min_legs"], x["max_legs"], cfg)
                if slip:
                    slip["fair"] = True
        out[lid] = {"picks": allp[:x["count"]], "slip": slip}

    # (Το Συνδυαστικό αφαιρέθηκε τελείως 22/12/2026: 64 σκιώδη κριθέντα, 12 νίκες έναντι 15,5, ROI −24%)
    return out


def _one_per_match_line(cs, fam):
    """Για τη λίστα: το πολύ 2 επιλογές ανά αγώνα (π.χ. όχι Over 8.5 ΚΑΙ Over 9.5 ΚΑΙ Over 10.5)."""
    seen, out = defaultdict(int), []
    for c in cs:
        k = (c["match_id"], c["extra"].get("player") if fam == "players" else c["market"])
        if seen[k] >= (1 if fam != "players" else 1):
            continue
        seen[k] += 1
        out.append(c)
    return out


# =====================================================================
#  Εκκαθάριση
# =====================================================================
def settle_leg(leg, match, db=None):
    """won | lost | void | open"""
    if match is None or match["status"] in ("scheduled", "live"):
        return "open"
    if match["status"] == "postponed":
        return "void"
    h, a = match["home_score"], match["away_score"]
    m, s, L = leg["market"], leg["selection"], leg["line"]
    if m == "1X2":
        res = "1" if h > a else "X" if h == a else "2"
        return "won" if res == s else "lost"
    if m == "DC":
        res = "1" if h > a else "X" if h == a else "2"
        return "won" if res in s else "lost"
    if m in ("OU", "TOTAL"):
        t = h + a
        if t == L:
            return "void"
        return "won" if (t > L) == (s == "OVER") else "lost"
    if m == "BTTS":
        return "won" if ((h > 0 and a > 0) == (s == "YES")) else "lost"
    if m == "ML":
        return "won" if (h > a) == (s == "HOME") else "lost"
    if m == "SPREAD":
        v = (h - a) + L
        if v == 0:
            return "void"
        return "won" if (v > 0) == (s == "HOME") else "lost"
    if m in ("CORNERS", "CARDS", "THROWINS", "CORNERS_MORE") and db is not None:
        col = {"CORNERS": "corners", "CORNERS_MORE": "corners", "CARDS": "yellow", "THROWINS": "throw_ins"}[m]
        ts = db.team_stats_for_match(match["match_id"])
        hv = next((r[col] for r in ts if r["is_home"] == 1), None)
        av = next((r[col] for r in ts if r["is_home"] == 0), None)
        if m == "CARDS" and hv is not None and av is not None:      # «κάρτες» = πόντοι κράτησης: κίτρινη 1, κόκκινη 2 (όπως τα πρακτορεία)
            hv += 2 * next((r["red"] or 0 for r in ts if r["is_home"] == 1), 0)
            av += 2 * next((r["red"] or 0 for r in ts if r["is_home"] == 0), 0)
        if hv is None or av is None:
            # Κόρνερ χωρίς αξιόπιστο δεδομένο (το ESPN τα έδωσε κενά/μηδενικά, βλ. espn_stats._drop_suspect_corners) ενώ υπάρχουν άλλα
            # στατιστικά του αγώνα: μετά από 30 ώρες άκυρο αντί για λάθος ❌/✅ ή για δελτίο ανοιχτό για πάντα.
            if m in ("CORNERS", "CORNERS_MORE") and ts and match["kickoff"]:
                from datetime import datetime, timezone
                from .util import parse_iso
                if (datetime.now(timezone.utc) - parse_iso(match["kickoff"])).total_seconds() > 30 * 3600:
                    return "void"
            return "open"           # θα ξαναδοκιμάσει όταν έρθουν τα στατιστικά
        if m == "CORNERS_MORE":
            if hv == av:
                return "lost"
            return "won" if (hv > av) == (s == "HOME") else "lost"
        t = hv + av
        return "won" if (t > L) == (s == "OVER") else "lost"
    if m == "PTS" and db is not None:
        from . import props
        return props.settle(leg, match, db)
    if m == "PLAYER" and db is not None:
        player, prop = s.split("|")
        col = {"SOT": "sot", "SHOTS": "shots", "FOULS": "fouls", "CARD": "yellow", "GOAL": "goals"}[prop]
        rows = [r for r in db.player_stats_for_event(match["match_id"]) if r["player"] == player]
        if not rows:
            ts = db.team_stats_for_match(match["match_id"])
            return "open" if not ts else "void"     # δεν έπαιξε -> συνήθως άκυρο (εξαρτάται από πρακτορείο)
        v = rows[0][col]
        if v is None:
            return "void"           # η πηγή δεν έδωσε αυτό το στατιστικό -> δεν μετράει
        return "won" if v >= L else "lost"
    return "open"


def link_stale_matches(db, aliases, now) -> int:
    """Αγώνες που ήρθαν από πηγή αποδόσεων (π.χ. oddsapi:…) και έμειναν «scheduled» αφού πέρασαν ώρες από την έναρξη, ενώ ΥΠΑΡΧΕΙ
    ολοκληρωμένος αγώνας με τα ίδια ονόματα (ίδια σειρά γηπεδούχου) και ώρα ±45' από άλλη πηγή (ESPN/Euroleague): παίρνουν το σκορ του.
    Έτσι τα δελτία δεν μένουν ανοιχτά για πάντα όταν η ταύτιση απέτυχε νωρίτερα (π.χ. «TBD» στο ESPN)."""
    from datetime import timedelta
    from .util import match_fixture, parse_iso, iso
    n = 0
    for m in db.matches(status="scheduled", since=iso(now - timedelta(days=10)), until=iso(now - timedelta(hours=3))):
        if m["match_id"].startswith("espn:"):
            continue
        try:
            ko = parse_iso(m["kickoff"])
        except (TypeError, ValueError):
            continue
        cands = [c for c in db.matches(league=m["league"], since=iso(ko - timedelta(hours=2)), until=iso(ko + timedelta(hours=2)))
                 if c["match_id"] != m["match_id"] and c["status"] == "finished" and c["home_score"] is not None
                 and not c["match_id"].startswith("oddsapi:") and "TBD" not in (c["home"], c["away"])
                 and abs((parse_iso(c["kickoff"]) - ko).total_seconds()) <= 2700]
        best, _sc = match_fixture(m["home"], m["away"], cands, aliases or {}, threshold=0.72)
        if best:
            with db.tx() as c:
                c.execute("UPDATE matches SET home_score=?, away_score=?, status='finished', updated_at=CURRENT_TIMESTAMP WHERE match_id=?",
                          (best["home_score"], best["away_score"], m["match_id"]))
            n += 1
    return n


def resettle_cards(db) -> int:
    """Ξαναϋπολογίζει σκέλη «κάρτες» που είχαν κριθεί μόνο με κίτρινες (πριν 16/11/2026, κόκκινη = 2 πόντοι)· ενημερώνει και το δελτίο. Idempotent."""
    fixed = 0
    for sl in db.slips():
        legs = sl["legs"]
        ch = False
        for l in legs:
            if l.get("market") == "CARDS" and l.get("result") in ("won", "lost"):
                r = settle_leg(l, db.get_match(l["match_id"]), db)
                if r in ("won", "lost", "void") and r != l["result"]:
                    l["result"] = r
                    ch = True
        if not ch:
            continue
        res = [l.get("result") or "open" for l in legs]
        if "lost" in res:
            status, payout = "lost", 0.0
        elif all(x in ("won", "void") for x in res):
            status = "void" if all(x == "void" for x in res) else "won"
            payout = sl["stake"] * math.prod((l.get("odds") or l.get("fair_odds") or l.get("play_if") or 1.0) for l in legs if l["result"] == "won")
        else:
            status, payout = "open", 0.0
        db.update_slip(sl["slip_id"], status, payout, legs)
        fixed += 1
    return fixed


def settle_slips(db, now=None):
    done = 0
    stamp = iso(now) if now is not None else None

    def mark(l, r):          # πότε γράφτηκε το αποτέλεσμα (για την υγεία αποτελεσμάτων, βλ. health.py)
        l["result"] = r
        if stamp and r in ("won", "lost", "void") and not l.get("settled_at"):
            l["settled_at"] = stamp
    for sl in db.slips(status="open"):
        legs = sl["legs"]
        for l in legs:
            if l.get("result") in (None, "open"):
                mark(l, settle_leg(l, db.get_match(l["match_id"]), db))
        res = [l["result"] for l in legs]
        if "lost" in res:
            db.update_slip(sl["slip_id"], "lost", 0.0, legs); done += 1
        elif all(r in ("won", "void") for r in res):
            mult = math.prod((l.get("odds") or l.get("fair_odds") or l.get("play_if") or 1.0) for l in legs if l["result"] == "won")   # σκέλη «χωρίς απόδοση» (κόρνερ/κάρτες σε Bet Builder) δεν έχουν odds
            status = "void" if all(r == "void" for r in res) else "won"
            db.update_slip(sl["slip_id"], status, sl["stake"] * mult, legs); done += 1
        else:
            db.update_slip(sl["slip_id"], "open", 0.0, legs)
    # Δελτία που έχουν ήδη κλείσει (π.χ. «χαμένα» μόλις έχασε ένα σκέλος): τα υπόλοιπα σκέλη τους συνεχίζουν να κρίνονται όσο
    # παίζονται οι αγώνες, ώστε το ιστορικό να δείχνει ✅/❌ σε ΚΑΘΕ αγώνα. Η κατάσταση και η πληρωμή του δελτίου δεν αλλάζουν.
    for sl in db.slips():
        if sl["status"] == "open":
            continue
        legs = sl["legs"]
        changed = False
        for l in legs:
            if l.get("result") in (None, "open"):
                r = settle_leg(l, db.get_match(l["match_id"]), db)
                if r != "open":
                    mark(l, r)
                    changed = True
        if changed:
            db.update_slip(sl["slip_id"], sl["status"], sl["payout"], legs)
    return done
