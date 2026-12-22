"""Καρτέλα «⚽ Αγώνες»: ανάλυση ανά αγώνα από τα δικά μας μοντέλα (όχι αντιγραφή τρίτης εφαρμογής).

Για κάθε ποδοσφαιρικό αγώνα της ημέρας δείχνει: αναμενόμενα γκολ (xG) και πιθανότητες 1Χ2 / BTTS / Over,
αναμενόμενα κόρνερ και κάρτες (με τον διαιτητή), πιθανούς σκόρερ / σουτ εντός εστίας από τα μοντέλα παικτών,
και τη φόρμα. Όλα τα νούμερα είναι εκτιμήσεις του μοντέλου μας — όχι πρόβλεψη βεβαιότητας.
"""
from __future__ import annotations

import html
from collections import defaultdict
from zoneinfo import ZoneInfo

import math
import numpy as np

from .util import parse_iso

E = html.escape
PL_LABEL = {"GOAL": "σκόρερ", "SOT": "σουτ στην εστία", "CARD": "κάρτα"}


def pm_key(pm, team):
    from .util import norm_team
    return norm_team(team, pm.aliases)


def _pct(x) -> str:
    return f"{x * 100:.0f}%" if x is not None else "–"


def _bar(h, a, lh="", la="") -> str:
    tot = (h + a) or 1
    return (f"<div class='mp-vs'><b>{E(lh)}</b><div class='mp-bar'><i style='width:{h / tot * 100:.0f}%'></i></div><b>{E(la)}</b></div>")


def _cell(label, value) -> str:
    return f"<div class='mp-c'><small>{E(label)}</small><b>{value}</b></div>"


def _form(f) -> str:
    out = []
    for r in (f or [])[:5]:
        res = r.get("res") or r.get("r") or ""
        cls = {"W": "w", "D": "d", "L": "l", "Ν": "w", "Ι": "d", "Η": "l"}.get(res, "d")
        out.append(f"<i class='fm {cls}'>{E(str(res))}</i>")
    return "".join(out)


def _players(ctx, pm):
    """Κορυφαίοι παίκτες ανά ομάδα και προϊόν (GOAL / SOT / CARD) απευθείας από το μοντέλο παικτών (ενδεκάδα ή πιθανοί βασικοί)."""
    best = defaultdict(dict)
    if not pm:
        return best
    for team in (ctx.home, ctx.away):
        starters = [r for r in ctx.lineups if r["team"] == team and r["status"] == "starter"]
        confirmed = any(r["confirmed"] for r in starters)
        if starters:
            players = [(r["player"], confirmed) for r in starters]
        else:
            players = []
            for (tk, pl) in pm.hist:
                try:
                    if tk == pm_key(pm, team) and pm.probable_starter(team, pl):
                        players.append((pl, False))
                except Exception:
                    continue
        absent = {r["player"] for r in ctx.absences(team)}
        for pl, conf in players:
            if pl in absent:
                continue
            pr = pm.predict(team, pl)
            if not pr:
                continue
            for prop in PL_LABEL:
                d = pr["props"].get(prop)
                if d and 1 in d["p"]:
                    best[(team, prop)][pl] = (d["p"][1], conf)
    return best


def _plist(best, team, prop, n=3) -> str:
    rows = sorted(best.get((team, prop), {}).items(), key=lambda kv: -kv[1][0])[:n]
    if not rows:
        return "<em>—</em>"
    return "".join(
        f"<div class='mp-p'><span>{E(pl)}{'' if conf else ' <em>(πιθανός)</em>'}</span><b>{_pct(p)}</b></div>"
        for pl, (p, conf) in rows)


def _h2h_standings(ctx) -> str:
    """Μεταξύ τους (τελευταίες συναντήσεις από το ιστορικό μας) και θέση στη βαθμολογία. Πληροφορία μόνο."""
    out = ""
    try:
        st = []
        for tm in (ctx.home, ctx.away):
            r = ctx.db.standing_for(ctx.m["league"], tm)
            if r and r.get("rank"):
                st.append(f"{E(tm)}: {int(r['rank'])}η θέση, {r['points']:g} β. ({int(r['played'])} αγ., {int(r['gf'])}-{int(r['ga'])})")
        if st:
            out += "<h5>Βαθμολογία</h5><p class='muted'>" + "<br>".join(st) + "</p>"
    except Exception:
        pass
    hh = (getattr(ctx, "h2h", None) or [])[:5]
    if hh:
        w = sum(1 for m in hh if m["gf"] > m["ga"]); d = sum(1 for m in hh if m["gf"] == m["ga"]); l = len(hh) - w - d
        rows = "".join(f"<div class='mp-p'><span>{E(m['home'])} – {E(m['away'])}</span><b>{E(m['score'])}</b><em>{E(m['date'])}</em></div>" for m in hh)
        out += (f"<h5>Μεταξύ τους (τελευταία {len(hh)})</h5><p class='muted'>{E(ctx.home)}: {w} νίκες · {d} ισοπαλίες · {l} ήττες</p>" + rows)
    return out


def _panel_half(ctx, mat) -> str:
    """Ημίχρονα: το μερίδιο γκολ του 1ου ημιχρόνου το μετράμε από τους δικούς μας αγώνες (ESPN linescores), ΟΧΙ υπόθεση.
    Λίγκα με ≥100 αγώνες· αλλιώς όλες οι λίγκες με ≥300· αλλιώς μήνυμα ότι συγκεντρώνουμε δεδομένα. Κόρνερ/σουτ/κάρτες ανά ημίχρονο δεν υπάρχουν στην πηγή."""
    try:
        sh, n = ctx.db.half_share(ctx.m["league"])
        scope = "στη λίγκα"
        if sh is None or n < 100:
            sh, n = ctx.db.half_share(None)
            scope = "σε όλες τις λίγκες μας"
            if sh is None or n < 300:
                return f"<p class='muted'>Συγκεντρώνουμε δεδομένα ημιχρόνου από τους αγώνες μας ({n} μέχρι στιγμής)· θα εμφανιστεί όταν έχουμε αρκετούς για αξιόπιστο μέτρημα.</p>"
    except Exception:
        return "<p class='muted'>Δεν υπάρχουν δεδομένα ημιχρόνου.</p>"
    i = np.arange(mat.shape[0]); j = np.arange(mat.shape[1])
    eh, ea = float((mat.sum(axis=1) * i).sum()), float((mat.sum(axis=0) * j).sum())
    l1h, l1a = sh * eh, sh * ea
    l1, l2 = l1h + l1a, (1 - sh) * (eh + ea)
    o05 = 1 - math.exp(-l1)
    o15 = 1 - math.exp(-l1) * (1 + l1)
    return (f"<div class='mp-xg'><div><small>{E(ctx.home)} 1ο ημ.</small><strong>{l1h:.2f}</strong></div>"
            f"<div class='mid'>1ο ημ.<br><strong>{l1:.2f}</strong><br><small>2ο: {l2:.2f}</small></div>"
            f"<div><small>{E(ctx.away)} 1ο ημ.</small><strong>{l1a:.2f}</strong></div></div>"
            f"<div class='mp-g'>{_cell('Γκολ 1ου ημ. (Over 0,5)', _pct(o05))}{_cell('Over 1,5 στο 1ο ημ.', _pct(o15))}"
            f"{_cell('Μερίδιο γκολ 1ου ημ.', _pct(sh))}</div>"
            f"<p class='muted'>Το μερίδιο των γκολ στο 1ο ημίχρονο μετρήθηκε {scope} ({n} αγώνες). Οι εκτιμήσεις είναι πολλαπλασιασμός των αναμενόμενων γκολ του αγώνα με αυτό το μερίδιο, όχι ξεχωριστό μοντέλο. "
            f"Κόρνερ, σουτ και κάρτες ανά ημίχρονο δεν τις έχουμε από την πηγή.</p>")


def _panel_general(ctx, mat) -> str:
    g = np.add.outer(np.arange(mat.shape[0]), np.arange(mat.shape[1]))
    p1, px, p2 = float(np.tril(mat, -1).sum()), float(np.trace(mat)), float(np.triu(mat, 1).sum())
    btts = float(mat[1:, 1:].sum())
    o15, o25, o35 = (float(mat[g > l].sum()) for l in (1.5, 2.5, 3.5))
    return (f"<div class='mp-1x2'><span style='flex:{p1:.3f}' class='a'>{ctx.home.split()[-1]} {_pct(p1)}</span>"
            f"<span style='flex:{px:.3f}' class='x'>Ισοπ. {_pct(px)}</span><span style='flex:{p2:.3f}' class='b'>{ctx.away.split()[-1]} {_pct(p2)}</span></div>"
            f"<div class='mp-g'>{_cell('Γκολ BTTS', _pct(btts))}{_cell('Over 1,5', _pct(o15))}{_cell('Over 2,5', _pct(o25))}{_cell('Over 3,5', _pct(o35))}</div>")


def _panel_counts(ctx, metric, unit) -> str:
    pr = ctx.counts.get(metric)
    if not pr:
        return "<p class='muted'>Δεν υπάρχουν αρκετά δεδομένα για αυτή τη λίγκα.</p>"
    body = (f"<div class='mp-xg'><div><small>{E(ctx.home)}</small><strong>{pr['exp_home']:.2f}</strong></div>"
            f"<div class='mid'>σύνολο<br><strong>{pr['exp_total']:.2f}</strong></div>"
            f"<div><small>{E(ctx.away)}</small><strong>{pr['exp_away']:.2f}</strong></div></div>"
            + _bar(pr["exp_home"], pr["exp_away"]))
    lines = sorted(pr["lines"].items())
    near = sorted(lines, key=lambda kv: abs(kv[0] - pr["exp_total"]))[:5]
    body += "<div class='mp-g'>" + "".join(_cell(f"Over {l:g}".replace(".", ","), _pct(p)) for l, p in sorted(near)) + "</div>"
    if metric == "cards" and ctx.referee:
        info = None
        try:
            cmod = (getattr(ctx, "_models", None) or {}).get("counts", {}).get("cards")
            info = cmod.referee_info(ctx.referee) if cmod else None
        except Exception:
            info = None
        body += (f"<p class='muted'>Διαιτητής: <b>{E(ctx.referee)}</b>"
                 + (f" · {info['avg']:.1f} πόντοι κράτησης/αγώνα σε {info['games']} αγώνες" if info else "") + "</p>")
    body += f"<p class='muted'>{unit}: εκτίμηση μοντέλου, όχι εγγύηση.</p>"
    return body


def _badge(cands, mid, cfg) -> str:
    """Περνά ο αγώνας τους αυστηρούς κανόνες μας για δελτίο (όρια του «Προτεινόμενου»); Μόνο ενημερωτικό, δεν επηρεάζει τα δελτία."""
    rc = (cfg.get("lists") or {}).get("recommended") or {}
    pmin, omax = rc.get("min_leg_prob", 0.65), rc.get("max_leg_odds", 1.9)
    omin = (cfg.get("selection") or {}).get("min_odds", 1.15)
    ok = [c for c in cands.get("with_odds") or [] if c["match_id"] == mid and c.get("odds") and c["p"] >= pmin and omin <= c["odds"] <= omax]
    if not ok:
        return "<div class='mp-badge no'>ℹ️ Πληροφορία μόνο: κανένα σκέλος δεν περνά τους αυστηρούς κανόνες μας για δελτίο.</div>"
    c = max(ok, key=lambda x: x["p"])
    return f"<div class='mp-badge yes'>✅ Περνά τους κανόνες μας: {E(c['label'])} · {_pct(c['p'])} · απόδοση {c['odds']:.2f}</div>"


def _panel_basket(ctx) -> str:
    from scipy.stats import norm
    bp = ctx.bpred
    ph = float(1 - norm.cdf(0, bp.margin, bp.sd_margin))
    base = round(bp.total * 2) / 2
    base = base if base % 1 else base + 0.5
    cells = "".join(_cell(f"Over {l:g}".replace(".", ","), _pct(float(1 - norm.cdf(l, bp.total, bp.sd_total)))) for l in (base - 6, base - 3, base, base + 3, base + 6))
    return (f"<div class='mp-1x2'><span style='flex:{ph:.3f}' class='a'>{E(ctx.home.split()[-1])} {_pct(ph)}</span>"
            f"<span style='flex:{1 - ph:.3f}' class='b'>{E(ctx.away.split()[-1])} {_pct(1 - ph)}</span></div>"
            f"<div class='mp-xg'><div><small>{E(ctx.home)}</small><strong>{bp.exp_home:.0f}</strong></div>"
            f"<div class='mid'>σύνολο<br><strong>{bp.total:.0f}</strong></div><div><small>{E(ctx.away)}</small><strong>{bp.exp_away:.0f}</strong></div></div>"
            f"<div class='mp-g'>{cells}</div><p class='muted'>Αναμενόμενη διαφορά {abs(bp.margin):.1f} πόντοι υπέρ {E(ctx.home if bp.margin >= 0 else ctx.away)}. Εκτίμηση μοντέλου, όχι εγγύηση.</p>")


def _card(c_time, home, away, sub, form_html, body_html, badge) -> str:
    return (f"<details class='card mp-match'><summary><span class='mp-t'>{c_time}</span><span class='mp-n'><b>{E(home)}</b> – <b>{E(away)}</b></span>"
            f"<span class='mp-x'>{E(sub)}</span></summary>{badge}{form_html}{body_html}</details>")


def _tabbed(names, panels) -> str:
    tabs = "".join(f"<button data-mp='{k}' aria-selected='{str(i == 0).lower()}'>{n}</button>" for i, (k, n) in enumerate(names))
    body = "".join(f"<div class='mp-pane' data-mp='{k}'{'' if i == 0 else ' hidden'}>{panels[k]}</div>" for i, (k, _) in enumerate(names))
    return f"<div class='mp-tabs'>{tabs}</div>{body}"


def _skipped_body(sk) -> str:
    o = sk.get("odds") or {}
    price = lambda k: (f"{o[k]:.2f}" if k in o else "–")
    if "1X2|1|None" in o:
        cells = _cell("1", price("1X2|1|None")) + _cell("Χ", price("1X2|X|None")) + _cell("2", price("1X2|2|None"))
    elif "ML|HOME|None" in o:
        cells = _cell("Έδρα", price("ML|HOME|None")) + _cell("Φιλοξ.", price("ML|AWAY|None"))
    else:
        cells = ""
    return (f"<div class='mp-pane'><p class='muted'>Λίγα δεδομένα για αυτή την ομάδα ή λίγκα: το μοντέλο μας δεν δίνει πρόβλεψη. "
            f"Δείχνουμε μόνο τις τιμές της αγοράς (πληροφορία, όχι πρόταση).</p><div class='mp-g'>{cells}</div></div>")


def _panel_extra(ctx, metric, title, models) -> str:
    cm = ((models or {}).get("extra") or {}).get(metric)
    if not cm or not (cm.known(ctx.home, 5) and cm.known(ctx.away, 5)):
        return "<p class='muted'>Δεν υπάρχουν αρκετά δεδομένα για αυτή τη λίγκα.</p>"
    pr = cm.predict(ctx.home, ctx.away, ctx.m["league"])
    near = sorted(pr["lines"].items(), key=lambda kv: abs(kv[0] - pr["exp_total"]))[:5]
    return (f"<div class='mp-xg'><div><small>{E(ctx.home)}</small><strong>{pr['exp_home']:.1f}</strong></div>"
            f"<div class='mid'>σύνολο<br><strong>{pr['exp_total']:.1f}</strong></div>"
            f"<div><small>{E(ctx.away)}</small><strong>{pr['exp_away']:.1f}</strong></div></div>" + _bar(pr["exp_home"], pr["exp_away"])
            + "<div class='mp-g'>" + "".join(_cell(f"Over {l:g}".replace(".", ","), _pct(p)) for l, p in sorted(near)) + "</div>"
            f"<p class='muted'>{title}: εκτίμηση μοντέλου, όχι εγγύηση.</p>")


def _top_picks(cands, cfg, tz, n=5) -> str:
    """Οι ισχυρότερες επιλογές της ημέρας που περνούν τους κανόνες μας (ίδια όρια με το ✅): μία ανά αγώνα. Πληροφορία μόνο."""
    rc = (cfg.get("lists") or {}).get("recommended") or {}
    pmin, omax = rc.get("min_leg_prob", 0.65), rc.get("max_leg_odds", 1.9)
    omin = (cfg.get("selection") or {}).get("min_odds", 1.15)
    best = {}
    for c in cands.get("with_odds") or []:
        if not c.get("odds") or "recommended" in (c.get("blocked") or ()) or not (c["p"] >= pmin and omin <= c["odds"] <= omax):
            continue
        if c["match_id"] not in best or c["p"] > best[c["match_id"]]["p"]:
            best[c["match_id"]] = c
    top = sorted(best.values(), key=lambda c: -c["p"])[:n]
    if not top:
        return ""
    rows = "".join(f"<div class='mp-p'><span>{E(c['home'])} – {E(c['away'])}<br><em>{E(c['label'])} · απόδοση {c['odds']:.2f}</em></span><b>{_pct(c['p'])}</b></div>" for c in top)
    return ("<div class='card'><h3>⭐ Οι ισχυρότερες επιλογές της ημέρας</h3><p class='muted'>Μία ανά αγώνα, από όσες περνούν τους αυστηρούς κανόνες μας "
            "(πιθανότητα ≥65%, απόδοση 1,15–1,9). Πληροφορία: δεν αλλάζει τα δελτία και το ποσοστό δεν είναι εγγύηση.</p>" + rows + "</div>")


def build(cands, cfg, now, models=None) -> str:
    """Επιστρέφει το HTML της καρτέλας «Αγώνες» (ή μήνυμα αν δεν υπάρχουν αγώνες)."""
    tz = ZoneInfo(cfg["timezone"])
    items = []          # (λίγκα, ώρα, html)
    for c in (cands.get("contexts") or {}).values():
        m = c.m
        t = parse_iso(m["kickoff"]).astimezone(tz).strftime("%H:%M")
        try:
            badge = _badge(cands, m["match_id"], cfg)
            if c.sport == "football" and getattr(c, "mat", None) is not None:
                c._models = models or {}
                best = _players(c, (models or {}).get("players"))
                panels = {
                    "gen": _panel_general(c, c.mat) + _h2h_standings(c),
                    "ht": _panel_half(c, c.mat),
                    "cor": _panel_counts(c, "corners", "Κόρνερ"),
                    "car": _panel_counts(c, "cards", "Κάρτες"),
                    "sh": _panel_extra(c, "shots", "Σουτ", models) + "<h5>Σουτ στην εστία</h5>" + _panel_extra(c, "sot", "Σουτ στην εστία", models),
                    "pl": ("<h5>Πιθανοί σκόρερ</h5>" + "".join(f"<div class='mp-team'><b>{E(tm)}</b>{_plist(best, tm, 'GOAL')}</div>" for tm in (c.home, c.away))
                           + "<h5>Σουτ στην εστία (1+)</h5>" + "".join(f"<div class='mp-team'><b>{E(tm)}</b>{_plist(best, tm, 'SOT')}</div>" for tm in (c.home, c.away))
                           + "<h5>Πιθανή κάρτα</h5>" + "".join(f"<div class='mp-team'><b>{E(tm)}</b>{_plist(best, tm, 'CARD')}</div>" for tm in (c.home, c.away))),
                }
                fh, fa = _form(getattr(c, "form_home_v", None) or c.form_home), _form(getattr(c, "form_away_v", None) or c.form_away)
                body = f"<div class='mp-form'><span>{fh}</span><span>{fa}</span></div>" + _tabbed((("gen", "Γενικά"), ("ht", "Ημίχρονα"), ("sh", "Σουτ"), ("cor", "Κόρνερ"), ("car", "Κάρτες"), ("pl", "Παίκτες")), panels)
                items.append((c.lg["name"], m["kickoff"], _card(t, c.home, c.away, getattr(c, "exp", "") or "", "", body, badge)))
            elif getattr(c, "bpred", None) is not None:
                fh, fa = _form(c.form_home), _form(c.form_away)
                body = f"<div class='mp-form'><span>{fh}</span><span>{fa}</span></div><div class='mp-pane'>{_panel_basket(c)}</div>"
                items.append((c.lg["name"], m["kickoff"], _card(t, c.home, c.away, getattr(c, "exp", "") or "", "", body, badge)))
        except Exception as e:      # ένας προβληματικός αγώνας δεν πρέπει να χαλάει την καρτέλα
            import logging
            logging.getLogger("betbot").warning("Κάρτα αγώνα %s: %s", m.get("match_id"), e)
    for sk in cands.get("skipped") or []:
        m = sk["m"]
        t = parse_iso(m["kickoff"]).astimezone(tz).strftime("%H:%M")
        badge = "<div class='mp-badge no'>ℹ️ Πληροφορία μόνο: χωρίς μοντέλο, δεν μπαίνει σε δελτία.</div>"
        items.append((sk["lg"]["name"], m["kickoff"], _card(t, m["home"], m["away"], "λίγα δεδομένα", "", _skipped_body(sk), badge)))
    if not items:
        return "<div class='card'><p class='muted'>Δεν υπάρχουν αγώνες για σήμερα.</p></div>"
    items.sort(key=lambda x: (x[0], x[1]))
    by_lg = defaultdict(list)
    for lg, _k, h in items:
        by_lg[lg].append(h)
    out = ["<div class='card mp-intro'><h3>⚽ Ανάλυση αγώνων</h3><p class='muted'>Εκτιμήσεις των δικών μας μοντέλων για όλους τους αγώνες της ημέρας. "
           "Είναι πληροφορία δίπλα στα δελτία, δεν τα αλλάζει. Το ποσοστό δεν είναι εγγύηση: ακόμα και ένα 75% χάνει 1 στις 4 φορές.</p>"
           "<details class='mp-how'><summary>Πώς να τα διαβάσω;</summary><ul class='muted'>"
           "<li><b>1Χ2:</b> πιθανότητες νίκης/ισοπαλίας/ήττας· αθροίζουν 100%.</li><li><b>Αναμενόμενα (γκολ, σουτ, κόρνερ, κάρτες):</b> μέσοι όροι του μοντέλου, όχι πρόβλεψη σκορ.</li>"
           "<li><b>Over 2,5:</b> 3 γκολ ή περισσότερα· <b>BTTS:</b> σκοράρουν και οι δύο.</li><li><b>«(πιθανός)»:</b> δεν έχει βγει ακόμη η επίσημη ενδεκάδα.</li>"
           "<li><b>✅ / «Πληροφορία μόνο»:</b> ✅ = υπάρχει επιλογή που περνά τους κανόνες μας για δελτίο· αλλιώς είναι μόνο πληροφορία.</li><li>Όλα είναι εκτιμήσεις, όχι εγγυήσεις· περισσότερα στο κουμπί «?» πάνω δεξιά.</li></ul></details></div>"]
    out.append(_top_picks(cands, cfg, tz))
    if len(by_lg) > 1:      # φίλτρο λίγκας: μόνο όταν υπάρχουν πολλές λίγκες
        chips = "<button type='button' data-f='' aria-selected='true'>Όλες (%d)</button>" % sum(len(v) for v in by_lg.values())
        chips += "".join(f"<button type='button' data-f='{E(lg)}' aria-selected='false'>{E(lg)} ({len(hs)})</button>" for lg, hs in by_lg.items())
        out.append(f"<div class='chipnav mp-filter'>{chips}</div>")
    for lg, hs in by_lg.items():
        a = E(lg)
        out.append(f"<h4 class='mp-lg' data-lg='{a}'>{a}</h4>" + "".join(h.replace("<details", f"<details data-lg='{a}'", 1) for h in hs))
    return "".join(out)


JS = """
document.addEventListener('click',function(e){var b=e.target.closest('.mp-filter button');if(!b)return;var f=b.getAttribute('data-f');
b.parentNode.querySelectorAll('button').forEach(function(x){x.setAttribute('aria-selected',x===b?'true':'false')});
var root=b.closest('.tab,section,main')||document;root.querySelectorAll('[data-lg]').forEach(function(n){n.hidden=(f!==''&&n.getAttribute('data-lg')!==f)});});
document.addEventListener('click',function(e){var b=e.target.closest('.mp-tabs button');if(!b)return;var d=b.closest('.mp-match');
d.querySelectorAll('.mp-tabs button').forEach(function(x){x.setAttribute('aria-selected',x===b?'true':'false')});
d.querySelectorAll('.mp-pane').forEach(function(p){p.hidden=(p.getAttribute('data-mp')!==b.getAttribute('data-mp'))});});
"""
