"""Agent 7 – ESPN match summary (δωρεάν, χωρίς κλειδί) – ΕΦΕΔΡΙΚΗ πηγή στατιστικών.

Για τελειωμένους αγώνες ποδοσφαίρου που δεν έχουν ήδη στατιστικά από το Sofascore,
κατεβάζει: κόρνερ, κάρτες, φάουλ, σουτ, σουτ στην εστία, κατοχή, διαιτητή, και
στατιστικά παικτών.  ΔΕΝ δίνει πλάγια.

Endpoint: https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/summary?event={id}
  boxscore.teams[].statistics[]  -> {name, displayValue}
  rosters[].roster[]             -> {starter, athlete.displayName, stats[] {name, value}}
  gameInfo.officials[]           -> διαιτητές

Τα ονόματα των πεδίων ESPN δεν είναι επίσημα τεκμηριωμένα· ο parser δοκιμάζει
εναλλακτικά ονόματα. Αν μια μέρα βγάζει μηδενικά, δες README §9 (ESPN stats).
"""
from __future__ import annotations

from ..db import PlayerStat, TeamStat
from ..util import http_get, iso
from .base import Collector, Context

URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/summary"

TEAM_ALT = {
    "corners": ["wonCorners", "cornerKicks", "corners"],
    "yellow": ["yellowCards"],
    "red": ["redCards"],
    "fouls": ["foulsCommitted", "fouls"],
    "shots": ["totalShots", "shots"],
    "sot": ["shotsOnTarget", "shotsOnGoal"],
    "possession": ["possessionPct", "possession"],
}
PLAYER_ALT = {
    "shots": ["totalShots", "shots"],
    "sot": ["shotsOnTarget"],
    "fouls": ["foulsCommitted", "fouls"],
    "yellow": ["yellowCards"],
    "goals": ["totalGoals", "goals"],
}


def _pick(d: dict, names):
    for n in names:
        if n in d and d[n] not in (None, ""):
            try:
                return float(str(d[n]).replace("%", ""))
            except ValueError:
                continue
    return None


class EspnStatsCollector(Collector):
    name = "espn_stats"

    def run(self, ctx: Context) -> str:
        cc = ctx.cfg["collectors"]["espn_stats"]
        ctx.db.sanitize_espn_corners()           # καθαρισμός παλιών ύποπτων «0 κόρνερ» (idempotent)
        done = skipped = 0
        leagues = {lg["id"]: lg for lg in ctx.leagues(sport="football") if lg.get("espn")}
        from datetime import timedelta
        since = iso(ctx.now - timedelta(days=cc["lookback_days"]))
        for m in ctx.db.matches(sport="football", status="finished", since=since):
            if not m["match_id"].startswith("espn:") or m["league"] not in leagues:
                continue
            if ctx.db.team_stats_for_match(m["match_id"]):      # ήδη έχουμε (π.χ. από Sofascore)
                continue
            key = f"espn:{m['match_id'][5:]}"
            if ctx.db.cached(key):
                continue
            if done >= cc["max_calls_per_run"]:
                skipped += 1
                continue
            try:
                self._one(ctx, leagues[m["league"]], m, key)
                done += 1
            except Exception as e:
                ctx.db.mark_cached(key, iso(ctx.now), ok=False)
                skipped += 1
        half = self._half_backfill(ctx, leagues, since, int(cc.get("half_calls_per_run", 150)))
        return f"{done} αγώνες με στατιστικά, {half} με ημίχρονα" + (f", {skipped} για επόμενη εκτέλεση/αποτυχίες" if skipped else "")

    def _half_backfill(self, ctx, leagues, since, budget) -> int:
        """Γκολ ανά ημίχρονο από το ESPN summary (header.competitions[0].competitors[].linescores = [1ο, 2ο])· σταδιακά, budget κλήσεις ανά εκτέλεση.
        Αν δεν υπάρχουν γραμμές (π.χ. κύπελλο με παράταση), γράφουμε NULL για να μην ξαναρωτάμε."""
        n = 0
        for m in ctx.db.matches(sport="football", status="finished", since=since):
            if n >= budget:
                break
            if not m["match_id"].startswith("espn:") or m["league"] not in leagues or ctx.db.has_half(m["match_id"]):
                continue
            try:
                data, _ = http_get(URL.format(league=leagues[m["league"]]["espn"]), params={"event": m["match_id"][5:]})
                comp = ((data.get("header") or {}).get("competitions") or [{}])[0]
                ls = {c.get("homeAway"): [_half_i((x or {}).get("displayValue")) for x in (c.get("linescores") or [])] for c in comp.get("competitors", [])}
                h, a = ls.get("home") or [], ls.get("away") or []
                if len(h) == 2 and len(a) == 2 and None not in h + a:
                    ctx.db.upsert_half(m["match_id"], m["league"], m["kickoff"], h[0], a[0], h[1], a[1])
                else:
                    ctx.db.upsert_half(m["match_id"], m["league"], m["kickoff"], None, None, None, None)
                n += 1
            except Exception:
                continue            # δίκτυο/όριο: ξαναδοκιμάζουμε στην επόμενη εκτέλεση
        return n

    def _one(self, ctx, lg, m, key):
        data, _ = http_get(URL.format(league=lg["espn"]), params={"event": m["match_id"][5:]})
        box = (data.get("boxscore") or {}).get("teams", [])
        officials = (data.get("gameInfo") or {}).get("officials") or []
        referee = None
        if officials:
            o = officials[0]
            referee = o.get("displayName") or o.get("fullName")
        by_side = {}
        for t in box:
            side = t.get("homeAway")
            if side not in ("home", "away"):
                continue
            stats = {s.get("name"): s.get("displayValue", s.get("value")) for s in t.get("statistics", [])}
            by_side[side] = {col: _pick(stats, alts) for col, alts in TEAM_ALT.items()}
        if not by_side:
            raise ValueError("χωρίς boxscore")
        rows = []
        for side, team, opp, goals in (("home", m["home"], m["away"], m["home_score"]),
                                       ("away", m["away"], m["home"], m["away_score"])):
            v = by_side.get(side, {})
            rows.append(TeamStat(key, m["match_id"], m["league"], m["kickoff"], team, opp, int(side == "home"),
                                 goals, _i(v.get("corners")), _i(v.get("yellow")), _i(v.get("red")),
                                 _i(v.get("fouls")), _i(v.get("shots")), _i(v.get("sot")), None,
                                 v.get("possession"), referee, "espn"))
        bad_feed = _drop_suspect_corners(rows)
        ctx.db.upsert_team_stats(rows)

        prow = []
        for r in data.get("rosters", []) or []:
            side = r.get("homeAway")
            team = m["home"] if side == "home" else m["away"]
            for p in r.get("roster", []) or []:
                nm = (p.get("athlete") or {}).get("displayName")
                if not nm:
                    continue
                st = {s.get("name"): s.get("value") for s in p.get("stats", []) or []}
                vals = {col: _pick(st, alts) for col, alts in PLAYER_ALT.items()}
                if bad_feed:
                    vals["shots"] = vals["sot"] = vals["fouls"] = None
                starter = bool(p.get("starter"))
                subbed_in = bool(p.get("subbedIn"))
                if not starter and not subbed_in:
                    continue
                minutes = 85 if starter else 25          # το ESPN δεν δίνει λεπτά -> εκτίμηση
                prow.append(PlayerStat(key, m["kickoff"], m["league"], team, nm, int(starter), minutes,
                                       _i(vals["shots"]), _i(vals["sot"]), _i(vals["fouls"]),
                                       _i(vals["yellow"]), _i(vals["goals"]), "espn"))
        ctx.db.upsert_player_stats(prow)
        ctx.db.mark_cached(key, iso(ctx.now), ok=True)


def _drop_suspect_corners(rows):
    """Το ESPN δίνει συχνά «0 κόρνερ» ΩΣ ΚΕΝΟ δεδομένο (π.χ. Birmingham–Watford 3–3: 0+3 κόρνερ, ή ολόκληρες λίγκες όπως AUT/SCO2).
    Μια ομάδα με ≥6 σουτ και 0 κόρνερ, ή 0 κόρνερ και στις δύο, δεν είναι αξιόπιστη: βάζουμε NULL και στις δύο ομάδες
    ώστε ο αγώνας να μη μπαίνει στα μοντέλα κόρνερ και να μη κρίνει λάθος δελτία (βλ. selector.settle_leg)."""
    sus = any(r.corners == 0 and (r.shots or 0) >= 6 for r in rows) or (len(rows) == 2 and all(r.corners == 0 for r in rows))
    if sus:
        for r in rows:
            r.corners = None
    bad = any(r.shots == 0 or r.fouls == 0 for r in rows)      # ολόκληρο το στατιστικό κενό (fdco: 0,0% πραγματικά μηδενικά σουτ/φάουλ)
    if bad:
        for r in rows:
            r.corners = r.shots = r.sot = r.fouls = None
    return bad


def _half_i(v):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def _i(v):
    return None if v is None else int(round(v))
