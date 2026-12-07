"""📆 Εβδομαδιαία αναφορά: τι έγινε τις τελευταίες 7 ημέρες στοιχημάτων (εικονικά ταμεία, κύρια δελτία = «Μέση πιθανότητα», χωρίς «επιπλέον»)."""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import timedelta
from zoneinfo import ZoneInfo

from .paper import CAT_NAME, LOTTERY, split_list_name
from .util import slip_day, sport_day

_LEG = lambda l: (l["match_id"], l["market"], l["selection"], l.get("line"))


def build(db, cfg, now, days: int = 7) -> dict | None:
    tz = ZoneInfo(cfg["timezone"])
    today = sport_day(now, tz)
    since = today - timedelta(days=days)
    from .insights import grp
    slips = [s for s in db.slips() if not str(s.get("list_name") or "").startswith("shadow_") and not re.search(r"-\d+$", str(s["slip_id"]))
             and since <= slip_day(s, tz) < today]
    if not slips:
        return None
    legs = {}
    for s in slips:
        for l in s["legs"]:
            if l.get("result") in ("won", "lost") and l.get("p"):
                legs[_LEG(l)] = l
    lw = sum(1 for l in legs.values() if l["result"] == "won")
    exp = sum(l["p"] for l in legs.values())
    byc = defaultdict(lambda: [0, 0, 0.0])         # κατηγορία -> κριθέντα, νίκες, κέρδος (εικονικά)
    for s in slips:
        tier, cat = split_list_name(str(s.get("list_name") or ""))
        if tier != "balanced" or "+" in str(s["slip_id"]).split("#")[-1] or s["status"] not in ("won", "lost") or cat.startswith("fair_"):
            continue
        stake = 1.0 if cat in LOTTERY else 2.0
        r = byc[cat]
        r[0] += 1
        r[1] += s["status"] == "won"
        r[2] += (stake * (s["total_odds"] - 1)) if s["status"] == "won" else -stake
    mk = defaultdict(lambda: [0, 0, 0.0, 0.0])
    for l in legs.values():
        a = mk[grp(l)]
        a[0] += 1; a[1] += l["result"] == "won"; a[2] += l["p"]; a[3] += l["p"] * (1 - l["p"])
    mrows = [(k, n, w, e, (w - e) / (v ** 0.5) if v else 0.0) for k, (n, w, e, v) in mk.items() if n >= 5]
    mrows.sort(key=lambda r: r[4])
    return {"from": since.isoformat(), "to": (today - timedelta(days=1)).isoformat(), "slips": len(slips), "legs": len(legs), "lw": lw, "exp": exp,
            "matches": len({l["match_id"] for l in legs.values()}),
            "cats": [(CAT_NAME.get(c, c), n, w, pl) for c, (n, w, pl) in sorted(byc.items(), key=lambda kv: -kv[1][0])],
            "worst": mrows[:2], "best": mrows[::-1][:2]}


def text(w) -> str:
    hit = w["lw"] / w["legs"] if w["legs"] else 0
    lines = [f"{w['from'][8:10]}/{w['from'][5:7]}–{w['to'][8:10]}/{w['to'][5:7]}: {w['matches']} ματς, {w['legs']} σκέλη · ✅ {w['lw']} ❌ {w['legs'] - w['lw']} "
             f"(επιτυχία {hit:.0%}, αναμενόταν {w['exp'] / w['legs']:.0%})" if w["legs"] else "Δεν κρίθηκαν σκέλη."]
    for n, k, wins, pl in w["cats"][:6]:
        lines.append(f"• {n}: {wins}/{k} δελτία · {pl:+.1f}€ (εικονικά)")
    if w["worst"]:
        lines.append("Πιο αδύναμο: " + ", ".join(f"{k} ({wn}/{n}, αναμ. {e:.0f})" for k, n, wn, e, _ in w["worst"]))
    if w["best"] and w["best"][0][4] > 0:
        lines.append("Πιο δυνατό: " + ", ".join(f"{k} ({wn}/{n}, αναμ. {e:.0f})" for k, n, wn, e, _ in w["best"] if _ > 0))
    return "\n".join(lines)
