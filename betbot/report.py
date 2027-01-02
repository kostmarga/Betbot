"""Αναφορά: μία HTML σελίδα με καρτέλες (dashboards) + email.

Καρτέλες: ⭐ Προτεινόμενο · 🛡️ Safe · 🎯 10+ · 🔥 30+ · 🎰 100+ · ⚽ Over · 🚩 Κόρνερ ·
          🟨 Κάρτες · ↔️ Πλάγια · 👤 Παίκτες · 🔀 Συνδυαστικό · 📉 Κινήσεις · 📊 Ιστορικό · ⚙️ Πηγές

Η σελίδα γράφεται στο docs/index.html (GitHub Pages) + docs/archive/ΗΗΗΗ-ΜΜ-ΗΗ.html.
Διαγράμματα: Chart.js (CDN). Χρώματα: validated παλέτα (μπλε = μοντέλο, πορτοκαλί = αγορά).
"""
from __future__ import annotations

import html
import re
import io
import json
import math
import os
from collections import defaultdict
from zoneinfo import ZoneInfo

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .live import CORE_JS
from . import help as _help
from .util import iso, parse_iso, sport_day

BLUE, ORANGE, MUTED = "#2a78d6", "#eb6834", "#898781"
SERIES = ["var(--s1)", "var(--s2)", "var(--s3)", "var(--s4)", "var(--s5)", "var(--s6)", "var(--s7)", "var(--s8)"]
E = html.escape

TABS = [
    ("today", "🎯 Σήμερα"), ("matches", "⚽ Αγώνες"), ("morning", "☀️ Πρωινό"), ("recommended", "⭐ Προτεινόμενο"), ("top2", "🎯 Top2"), ("best", "💪 Τα πιο δυνατά"), ("safe", "Safe"), ("x10", "🎯 10+"), ("x30", "🔥 30+"),
    ("x100", "🎰 100+"), ("duo", "🎲 Δίδυμο 5–10"), ("overs", "Over"), ("btts", "BTTS"), ("nba_pts", "🏀 Πόντοι NBA"), ("corners", "🚩 Κόρνερ"), ("cards", "🟨 Κάρτες"),
    ("throw_ins", "↔️ Πλάγια"), ("players", "👤 Παίκτες"),
    ("check", "🔍 Έλεγχος δελτίου"), ("live", "Live αξία"), ("builder", "🧩 Bet Builder"), ("moves", "📉 Κινήσεις"), ("analysis", "📊 Ανάλυση"), ("calendar", "📆 Ημερολόγιο"), ("sources", "⚙️ Πηγές"),
]
SLIP_TABS = ("morning", "recommended", "top2", "best", "safe", "x10", "x30", "x100", "duo", "overs", "btts", "nba_pts", "corners", "cards", "throw_ins", "players")
GROUPS = [   # κάτω μπάρα: (id, ετικέτα, εικονίδιο SVG path, καρτέλες)
    ("today", "Σήμερα", "M3 11l9-8 9 8M5 10v10h14V10", ("today", "matches")),
    ("slips", "Δελτία", "M7 4h10a2 2 0 012 2v14l-3-2-2 2-2-2-2 2-2-2-3 2V6a2 2 0 012-2zM9 9h6M9 13h6", SLIP_TABS),
    ("analysis", "Ανάλυση", "M4 20V10M10 20V4M16 20v-8M22 20H2", ("analysis",)),
    ("calendar", "Ημερολόγιο", "M5 5h14a1 1 0 011 1v13a1 1 0 01-1 1H5a1 1 0 01-1-1V6a1 1 0 011-1zM4 10h16M8 3v4M16 3v4", ("calendar",)),
    ("more", "Άλλα", "M5 12h.01M12 12h.01M19 12h.01", ("check", "live", "builder", "moves", "sources")),
]
LIST_NAMES = dict(TABS) | {"single": "⭐ Μονό της ημέρας", "safe1": "Safe (μονά)",
                           "fair_corners": "🚩 Κόρνερ (δίκαιη)", "fair_cards": "🟨 Κάρτες (δίκαιη)",
                           "fair_throw_ins": "↔️ Πλάγια (δίκαιη)", "fair_players": "👤 Παίκτες (δίκαιη)"}


def plain(name) -> str:
    """Το όνομα χωρίς το αρχικό emoji (π.χ. «🛡️ Safe» -> «Safe»)."""
    return re.sub(r"^[^0-9A-Za-zΑ-Ωα-ωΆ-Ώά-ώ]+", "", name or "")


def _local(iso_s, tz):
    return parse_iso(iso_s).astimezone(ZoneInfo(tz))


def _pct(x):
    return "—" if x is None else f"{x * 100:.0f}%"


GR_DAYS = ["Δευ", "Τρι", "Τετ", "Πεμ", "Παρ", "Σαβ", "Κυρ"]


BOOKIES = (('Stoiximan', 'https://www.stoiximan.gr/'), ('Novibet', 'https://www.novibet.gr/'))


def _when(iso_s, tz):
    d = _local(iso_s, tz)
    return f"{GR_DAYS[d.weekday()]} {d:%H:%M}"


def tier_rule(cfg, tier, lid) -> str:
    """Σύντομη περιγραφή του επιπέδου για μια λίστα: «σκέλη ≥75%» (+ εύρος απόδοσης όταν το επίπεδο το αλλάζει)."""
    from .selector import tier_cfg
    try:
        L = tier_cfg(cfg, tier)["lists"].get(lid.replace("fair_", "")) or {}
    except Exception:
        return ""
    parts = []
    from .paper import _stake
    stake = _stake(lid.replace("fair_", ""), cfg.get("paper") or {"unit": cfg["bankroll"]["unit"]}, cfg)
    if L.get("min_leg_prob"):
        parts.append(f"σκέλη ≥{L['min_leg_prob'] * 100:.0f}%")
    if lid in ("recommended", "safe") and L.get("min_total") and tier != "balanced":
        parts.append(f"απόδοση {L['min_total']:.2f}–{L['max_total']:.2f}")
    parts.append(f"ποντάρισμα {stake:g}€")
    return " · ".join(parts)


def day_tag(legs, now, tz) -> str:
    """«ΣΗΜΕΡΑ» / «ΑΥΡΙΟ Τρι 17/11» / «Σήμερα–Αύριο» ανάλογα με το πότε παίζονται οι αγώνες του δελτίου (ώρα Ελλάδας)."""
    if not legs or now is None:
        return ""
    z = ZoneInfo(tz)
    today = sport_day(now, z)         # «ημέρα στοιχημάτων» (06:00–05:59)· τα νυχτερινά NBA ανήκουν στη βραδιά της ημέρας τους
    days = sorted({sport_day(parse_iso(l["kickoff"]), z) for l in legs})
    def nm(d):
        k = (d - today).days
        if k == 0:
            return "Σήμερα"
        if k == 1:
            return "ΑΥΡΙΟ " + f"{GR_DAYS[d.weekday()]} {d:%d/%m}"
        if k < 0:
            return f"{GR_DAYS[d.weekday()]} {d:%d/%m}"
        return f"{GR_DAYS[d.weekday()]} {d:%d/%m}"
    txt = nm(days[0]) if len(days) == 1 else f"{nm(days[0])} → {nm(days[-1])}"
    warn = any(d > today for d in days) and all(d > today for d in days)
    return f" <span class='vd daytag{' fut' if warn else ''}' title='Πότε παίζονται οι αγώνες του δελτίου'>{E(txt)}</span>"


def _badges(form):
    cls = {"Ν": "w", "Ι": "d", "Η": "l"}
    return "".join(f'<span class="fb {cls[f["r"]]}" title="{E(f["date"])} {f["venue"]} vs {E(f["opp"])} '
                   f'{f["gf"]}-{f["ga"]}">{f["r"]}</span>' for f in reversed(form[:6])) or "—"


_CRESTS = {"t": {}, "al": {}}


def _crest(name) -> str:
    """Σήμα ομάδας: αληθινό λογότυπο από το ESPN όταν υπάρχει (docs/crests.json), αλλιώς μονόγραμμα σε χρωματιστό κύκλο.
    Το μονόγραμμα μένει πάντα από κάτω, οπότε αν η εικόνα δεν φορτώσει (offline) φαίνεται αυτό."""
    import zlib
    from . import crests as _c
    w = [x for x in re.split(r"[^A-Za-zΑ-Ωα-ωά-ώ0-9]+", str(name or "")) if x]
    ini = ((w[0][0] + (w[1][0] if len(w) > 1 else (w[0][1] if len(w[0]) > 1 else ""))) if w else "?").upper()
    url = _c.find(_CRESTS["t"], name, _CRESTS["al"])
    img = f"<img src='{E(url)}' alt='' loading='lazy' decoding='async' referrerpolicy='no-referrer' onerror='this.remove()'>" if url else ""
    return f"<span class='crest{' has' if url else ''}' style='--h:{zlib.crc32(str(name).encode('utf-8')) % 360}'>{E(ini)}{img}</span>"


class Page:
    def __init__(self, cfg):
        self.cfg = cfg
        self.tz = cfg["timezone"]
        self.charts = []
        self.n = 0

    def chart(self, cfg, small=False, tall=False):
        self.n += 1
        cid = f"c{self.n}"
        self.charts.append((cid, cfg))
        return f'<div class="chart{" sm" if small else " tall" if tall else ""}"><canvas id="{cid}" role="img"></canvas></div>'

    # ---------------- μία επιλογή ----------------
    def pick_row(self, c, show_fair=True, find=False):
        odds_cell = (f"<b>{c['odds']:.2f}</b>" + (f"<div class='minp {'ok' if c['odds'] >= c['min_play'] else 'ko'}'>αξίζει από {c['min_play']:.2f}</div>" if c.get("min_play") else "")) if c.get("odds") else \
            (f"<span class='muted'>δίκαιη {c['fair_odds']:.2f}</span><br><b>παίξ' το αν ≥ {c['play_if']:.2f}</b>"
             if c.get("play_if") else "—")
        edge = c.get("edge")
        edge_cell = f"<span class='{'pos' if edge > 0 else 'neg'}'>{edge * 100:+.1f}%</span>" if edge is not None else "—"
        mv = c.get("move")
        mv_cell = ""
        if mv and abs(mv["pct"]) >= 0.04:
            arrow = "▼" if mv["pct"] < 0 else "▲"
            mv_cell = f"<span class='mv {'dn' if mv['pct'] < 0 else 'up'}' title='{mv['open']:.2f} → {mv['now']:.2f}'>" \
                      f"{arrow}{abs(mv['pct']) * 100:.0f}%</span>"
        warn = "".join(f"<div class='wr'>⚠️ {E(w)}</div>" for w in c.get("warnings", []))
        warn += "".join(f"<div class='wr'>🔔 {E(w)}</div>" for w in c.get("changes", []))
        why = "".join(f"<li>{E(w)}</li>" for w in c.get("why", []))
        whyline = f"<div class='whyline'>{E(c['why'][0])}</div>" if c.get("why") else ""
        if c.get("verdict"):
            vt = c["verdict"]
            vcls = "ok" if "ΑΞΙΖΕΙ —" in vt else "mid" if ("ΕΠΙΦΥΛΑΞΕΙΣ" in vt or "ΟΡΙΑΚΟ" in vt) else "ko" if "ΔΕΝ ΑΞΙΖΕΙ" in vt else ""
            whyline += f"<div class='verdict {vcls}'>{E(vt)}</div>"
        form = ""
        if c.get("form_home") or c.get("form_away"):
            form = f"<p class='muted'>{E(c['home'])}: {_badges(c.get('form_home', []))} &nbsp; " \
                   f"{E(c['away'])}: {_badges(c.get('form_away', []))}</p>"
        tk, scr, attr = "", "", ""
        if "res" in c:        # σκέλος καταγεγραμμένου δελτίου: ✅/❌/⚽/🏁/⏳ + σκορ (ενημερώνεται και ζωντανά από τον browser)
            _code, ic, txt = leg_state(c, getattr(self, "now", None))
            tk = f"<span class='tk' data-c='{_code}'>{ic}</span> "
            scr = f"<div class='scr'>{E(txt)}</div>"
            if c.get("eid") and c.get("lg"):
                leg = {k: c.get(k) for k in ("eid", "lg", "sport", "market", "ko", "res", "sc", "fair", "act")}
                leg["sel"] = c.get("selection")
                leg["line"] = c.get("line")
                attr = f' data-leg="{E(json.dumps(leg, ensure_ascii=False))}"'
        fnd = ""
        if find:
            fnd = "<div class='find'>" + "".join(
                f"<button type='button' class='findbtn' data-q=\"{E(c['home'])}\" data-u='{u}'>{n}</button>"
                for n, u in BOOKIES) + "</div>"
        pv = c.get("p") or 0
        pl = "hi" if pv >= 0.75 else "mid" if pv >= 0.62 else "lo"
        details_body = f"{whyline}<ul class='why'>{why}</ul>{form}"
        return f"""<tr{attr}>
<td class="t">{tk}<span class="tt">{_when(c['kickoff'], self.tz)}</span>{scr}</td>
<td class="m"><div class="teams"><span class="tm">{_crest(c['home'])}<b>{E(c['home'])}</b></span><span class="vs">–</span><span class="tm">{_crest(c['away'])}<b>{E(c['away'])}</b></span></div><div class="muted lg">{E(c['league_name'])}</div>{fnd}</td>
<td class="p"><div class="sel"><b>{E(c['label'])}</b> {mv_cell}</div>{warn}
<details><summary>Γιατί αυτή η επιλογή</summary>{details_body}</details></td>
<td class="n o" data-l="Απόδ.">{odds_cell}</td><td class="n q" data-l="Πιθαν."><b>{_pct(c['p'])}</b><div class="pbar {pl}"><i style="width:{min(100, round(pv * 100))}%"></i></div></td><td class="n v" data-l="Value">{edge_cell}</td></tr>"""

    def pick_table(self, picks, empty="Καμία επιλογή σήμερα.", find=False):
        if not picks:
            return f"<p class='muted'>{empty}</p>"
        rows = "".join(self.pick_row(c, find=find) for c in picks)
        return ("<div class='tbl'><table class='picks v2'><thead><tr><th>Ώρα</th><th>Αγώνας</th><th>Επιλογή</th><th>Απόδ.</th>"
                f"<th>Πιθαν.</th><th>Value</th></tr></thead><tbody>{rows}</tbody></table></div>")

    # ---------------- δελτίο ----------------
    def slip_block(self, sl, title, stake=None, note=""):
        if sl and any(l.get("veto_now") for l in sl.get("legs") or []):
            bad = "".join(f"<li>{E(plain(l['label']))} — {E(l['veto_now'])}</li>" for l in sl["legs"] if l.get("veto_now"))
            note = ("<div class='card' style='border-left:4px solid #c62828'><b>🚫 ΜΗΝ το παίξεις όπως είναι.</b> Μία ή περισσότερες επιλογές δεν θα περνούσαν πια τους κανόνες "
                    "(νέα στοιχεία μετά το κλείδωμα του δελτίου):<ul>" + bad + "</ul></div>") + note
        if not sl:
            return (f"<div class='card'><h3>{E(title)}</h3><p class='muted'>Δεν βγήκε δελτίο σήμερα: δεν υπήρχαν αρκετές "
                    "επιλογές που να περνούν τους κανόνες για αυτό το εύρος απόδοσης. Αυτό είναι καλό σημάδι – "
                    "το bot δεν «γεμίζει» δελτία με αδύναμες επιλογές. (Στα επίπεδα Υψηλή/Χαμηλή πιθανότητα μπορεί επίσης να σημαίνει ότι το δελτίο θα ήταν ίδιο με άλλου επιπέδου, οπότε δεν το επαναλαμβάνουμε.)</p></div>")
        stake_txt = f"<div class='tile'><div class='k'>Ποντάρισμα</div><div class='v'>{stake:.2f}€</div></div>" if stake else ""
        ret = f"<div class='tile'><div class='k'>Αν κερδίσει</div><div class='v pos'>{stake * sl['total_odds']:.2f}€</div></div>" if stake else ""
        pm = f"{sl['p_market'] * 100:.1f}%" if sl.get("p_market") else "—"
        # Δελτίο χωρίς απόδοση πρακτορείου («δίκαιη» ελάχιστη απόδοση): το αναμενόμενο κέρδος δεν έχει νόημα
        ev_tile = ""        # 1/12/2026 (αίτημα χρήστη): δεν δείχνουμε «αναμενόμενο κέρδος»/δίκαιη τιμή στα δελτία· μόνο πιθανότητα
        lbl = [f"{l['home'][:12]}–{l['away'][:12]}" for l in sl["legs"]]
        ch = self.chart({
            "type": "bar",
            "data": {"labels": lbl, "datasets": [
                {"label": "Μοντέλο", "data": [round(l["p_model"] * 100, 1) for l in sl["legs"]], "backgroundColor": "var(--s1)"},
                {"label": "Αγορά (χωρίς γκανιότα)", "data": [round((l["p_market"] or 0) * 100, 1) for l in sl["legs"]],
                 "backgroundColor": "var(--s2)"}]},
            "options": {"indexAxis": "y", "scales": {"x": {"min": 0, "max": 100, "title": {"display": True, "text": "Πιθανότητα %"}}}},
        }, small=len(sl["legs"]) <= 3)
        vd, dslip = "", ""
        if any("res" in l for l in sl["legs"]):
            vcode, vtxt = verdict([leg_state(l, getattr(self, "now", None))[0] for l in sl["legs"]])
            vd = f" <span class='vd b-{vcode}'>{vtxt}</span>"
            if sl.get("list"):
                dslip = f' data-slip="{E(sl["list"])}"'
        ttl = plain(title)
        mps = [l.get("min_play") for l in sl["legs"]]
        minp_total = (f"<div class='minp {'ok' if sl['total_odds'] >= math.prod(mps) else 'ko'}'>αξίζει από {math.prod(mps):.2f}</div>" if (mps and all(mps) and not sl.get("fair")) else "")
        lines = [f"{ttl} · απόδοση {sl['total_odds']:.2f} · πιθανότητα {fmt_p(sl['p_win'])}"]
        lines += [f"{_when(l['kickoff'], self.tz)} {l['home']} – {l['away']}: {plain(l['label'])} @ {l['odds']:.2f}" if l.get("odds")
                  else f"{_when(l['kickoff'], self.tz)} {l['home']} – {l['away']}: {plain(l['label'])}" for l in sl["legs"]]
        copy_btn = f'<button type="button" class="copybtn" data-copy="{E(chr(10).join(lines))}">Αντιγραφή δελτίου</button>'
        stake_v = f"{stake:.2f}€" if stake else "—"
        ret_v = f"{stake * sl['total_odds']:.2f}€" if stake else "—"
        return f"""<div class="card slip"{dslip}><div class="slip-top"><div><div class="eyebrow">{E(ttl)}</div>{vd}{day_tag(sl['legs'], getattr(self, 'now', None), self.tz)}</div>
<div class="slip-odds"><small>Συνολική απόδοση</small><b>{sl['total_odds']:.2f}</b>{minp_total}<div class="slip-prob" style="font-size:.82rem;font-weight:600">πιθανότητα {fmt_p(sl['p_win'])}</div></div></div>
<div class="slip-body">{_cnt_html(sl['legs'], getattr(self, 'now', None))}{self.pick_table(sl['legs'], find=True)}</div>
<div class="slip-stub"><div><small>Ποντάρισμα</small><b>{stake_v}</b></div><div><small>Αν κερδίσει</small><b class="pos">{ret_v}</b></div>
<div><small>Πιθανότητα</small><b>{fmt_p(sl['p_win'])}</b></div></div>
<div class="slip-copy">{copy_btn}</div>
<details class="slip-more"><summary>Λεπτομέρειες, σημειώσεις και διάγραμμα</summary>{note}<div class="tiles">
<div class="tile"><div class="k">Επιλογές</div><div class="v">{len(sl['legs'])}</div></div>
<div class="tile"><div class="k">Κατά την αγορά</div><div class="v">{pm}</div></div>{ev_tile}</div>{ch}</details></div>"""


from .theme import CSS, calm  # noqa: E402


END_MIN = {"football": 150, "basketball": 180, "nfl": 210}      # εκτίμηση διάρκειας αγώνα (λεπτά) – ίδιο με το BetbotLive.byTime στο JS
ENRICH = ("why", "form_home", "form_away", "warnings", "move", "verdict")


def leg_state(c, now):
    """(κωδικός, εικονίδιο, κείμενο) ενός σκέλους καταγεγραμμένου δελτίου. ⏳ ΜΟΝΟ πριν την έναρξη· μετά ⚽ ή 🏁 ή το αποτέλεσμα."""
    res = c.get("res")
    sc = c.get("sc")
    score = f"{sc[0]}-{sc[1]} ΤΕΛΟΣ" if sc else ""
    if res in ("won", "lost", "void"):
        return res, {"won": "✅", "lost": "❌", "void": "↩️"}[res], score
    ko = parse_iso(c.get("ko") or c.get("kickoff")) if (c.get("ko") or c.get("kickoff")) else None
    if ko is None or now is None or now < ko:
        return "pending", "⏳", ""
    if (now - ko).total_seconds() < END_MIN.get(c.get("sport"), 150) * 60:
        return "play", "⚽", "παίζεται"
    return "wait", "🏁", "τελείωσε · περιμένω αποτέλεσμα"


def verdict(codes):
    """(κωδικός, κείμενο) δελτίου από τους κωδικούς των σκελών (ίδια λογική με το BetbotLive.slipVerdict)."""
    if any(c == "lost" for c in codes):
        return "lost", "❌ ΔΕΝ ΠΕΡΑΣΕ"
    if codes and all(c in ("won", "void") for c in codes):
        return "won", "✅ ΠΕΡΑΣΕ"
    if any(c == "play" for c in codes):
        return "live", "⚽ Παίζεται"
    if any(c == "wait" for c in codes):
        return "wait", "🏁 Περιμένω αποτελέσματα"
    if any(c == "won" for c in codes):
        return "live", "🟢 Σε εξέλιξη"
    return "pending", "⏳ Δεν ξεκίνησε"
RESIC = {"won": "✅", "lost": "❌", "void": "↩️", "open": "⏳"}
EXTRA_CSS = ""      # όλο το CSS είναι στο betbot/theme.py

INDEX_JS = r"""
(function(){
const B = window.BetbotLive;
document.addEventListener('change', e => {
  const i = e.target.closest('.oddsin'); if (!i || !window.BetbotOdds) return;
  const v = parseFloat(String(i.value).replace(',', '.'));
  window.BetbotOdds.push(i.dataset.id, v > 1 ? v : '', i.closest('.oddsrow').querySelector('.oddssync'));
});
document.addEventListener('input', e => {
  const i = e.target.closest('.oddsin'); if (!i || !window.BetbotOdds) return;
  const BO = window.BetbotOdds, m = BO.load(), v = parseFloat(String(i.value).replace(',', '.'));
  if (v > 1) m[i.dataset.id] = v; else m[i.dataset.id] = 0;
  BO.save(m);
  const r = i.closest('.oddsrow').querySelector('.oddsres'); if (r) r.textContent = BO.res(i.dataset.s, v > 1 ? v : 0);
  const sm = document.querySelector('.oddssum');
  if (sm) { const el = document.getElementById('caldata'), D = JSON.parse(el.textContent), all = []; Object.keys(D).forEach(d => D[d].forEach(x => { if (x.k === sm.dataset.k) all.push(x); })); sm.textContent = BO.sum(all); }
});
document.addEventListener('click', e => {
  const tr = e.target.closest('.trow[data-k]'); if (!tr) return;
  const nxt = tr.nextElementSibling;
  if (nxt && nxt.classList.contains('lgpanel')) { nxt.remove(); tr.classList.remove('open'); return; }
  const el = document.getElementById('caldata'); if (!el) return;
  const D = JSON.parse(el.textContent), k = tr.dataset.k, all = [];
  Object.keys(D).sort().reverse().forEach(d => D[d].forEach(s => { if (s.k === k) all.push({d, s}); }));
  const esc = x => String(x).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const IC = {won: '✅', lost: '❌', void: '↩️', open: '⏳'}, panel = document.createElement('div'); panel.className = 'lgpanel';
  let flt = 'all';
  const cnt = f => all.filter(x => f === 'all' || x.s.s === f).length;
  const draw = () => {
    const chips = [['all', 'Όλα'], ['won', 'Κερδισμένα'], ['lost', 'Χαμένα'], ['open', 'Σε εξέλιξη']].map(([f, n]) =>
      '<button type="button" class="lgchip' + (flt === f ? ' on' : '') + '" data-f="' + f + '">' + n + ' (' + cnt(f) + ')</button>').join('');
    const list = all.filter(x => flt === 'all' || x.s.s === flt).map(({d, s}) =>
      '<div class="lgslip"><div class="lgh"><b>' + d.split('-').reverse().slice(0, 2).join('/') + '</b> · ' + (IC[s.s] || '⏳') + ' · απόδοση ' + s.o.toFixed(2) +
      ' · πιθανότητα ' + (s.p >= 0.1 ? Math.round(s.p * 100) + '%' : (s.p * 100).toFixed(1) + '%') + ' (1 στις ' + Math.round(1 / s.p) + ')</div>' + (s.f && window.BetbotOdds ? window.BetbotOdds.row(s) : '') + s.L.map(l => '<div class="lgl">' + (IC[l.r] || '⏳') + ' ' + esc(l.h) + ' – ' + esc(l.a) +
      (l.sc ? ' <span class="sc">' + esc(l.sc) + '</span>' : '') + '<span class="muted"> · ' + esc(l.lb) + (l.o ? ' @ ' + Number(l.o).toFixed(2) : '') + '</span></div>').join('') + '</div>').join('');
    panel.innerHTML = '<div class="lgchips">' + chips + '</div>' + (k.indexOf('fair_') === 0 && window.BetbotOdds ? '<p class="muted oddssum" data-k="' + k + '">' + window.BetbotOdds.sum(all.map(x => x.s)) + '</p>' : '') + (list || '<p class="muted">Κανένα δελτίο σε αυτή την επιλογή.</p>');
    panel.querySelectorAll('.lgchip').forEach(b => b.onclick = ev => { ev.stopPropagation(); flt = b.dataset.f; draw(); });
  };
  draw(); tr.after(panel); tr.classList.add('open');
});
document.addEventListener('click', e => {
  const f = e.target.closest('.findbtn');
  if (f) {   // άνοιγμα πρακτορείου + αντιγραφή ονόματος ομάδας για την αναζήτηση εκεί
    window.open(f.dataset.u, '_blank', 'noopener');
    const q = f.dataset.q, o = f.dataset.o || f.textContent; f.dataset.o = o; f.textContent = 'Αντιγράφηκε: ' + q;
    setTimeout(() => f.textContent = o, 2500);
    if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(q).catch(() => {});
    return;
  }
  const b = e.target.closest('.copybtn'); if (!b) return;
  const t = b.dataset.copy, done = () => { const o = b.dataset.o || b.textContent; b.dataset.o = o; b.textContent = 'Αντιγράφηκε ✓'; setTimeout(() => b.textContent = o, 1800); };
  const fb = () => { const a = document.createElement('textarea'); a.value = t; a.style.position = 'fixed'; a.style.opacity = '0'; document.body.appendChild(a); a.select(); try { document.execCommand('copy'); done(); } catch (x) {} a.remove(); };
  if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(t).then(done, fb); else fb();
});
// 1) ✅/❌/⚽/🏁 + σκορ σε κάθε αγώνα των δελτίων (ζωντανά, μόνο όσο παίζεται αγώνας)
const rows = [];
document.querySelectorAll('tr[data-leg]').forEach(tr => { try { rows.push({tr, leg: JSON.parse(tr.dataset.leg)}); } catch (e) {} });
const CODE = {'✅': 'won', '❌': 'lost', '↩️': 'void', '⚽': 'play', '🟢': 'ok', '🔴': 'ok', '🏁': 'wait', '⏳': 'pending', '➖': 'pending'};
const VIC = {won: '✅', lost: '❌', live: '⚽', wait: '🏁', pending: '⏳'};
function update() {
  rows.forEach(r => {
    const l = r.leg, st = B.trackable(l) ? B.cache[B.key(l)] : null, j = B.judge(l, st), c = j[0];
    const tk = r.tr.querySelector('.tk'); if (tk) { tk.textContent = B.IC[c]; tk.dataset.c = c; }
    const scr = r.tr.querySelector('.scr');
    if (scr) {
      let t = '';
      if (st && st.state !== 'pre') t = st.hs + '-' + st.as + (st.state === 'in' ? ' ' + st.clock : ' ΤΕΛΟΣ');
      else if (l.sc) t = l.sc[0] + '-' + l.sc[1] + ' ΤΕΛΟΣ';
      else if (c === 'play' || c === 'wait') t = j[1];
      // τι έγινε ΠΡΑΓΜΑΤΙΚΑ στην επιλογή (κόρνερ/κάρτες/παίκτης): τελικό από τη βάση, αλλιώς πρόοδος live από το ESPN
      let det = l.act || '';
      if (!det && st && st.state !== 'pre' && j[1] && ['OU', 'TOTAL', 'CORNERS', 'CARDS', 'CORNERS_MORE'].indexOf(l.market) >= 0) det = j[1];
      scr.textContent = t + (det ? ' · ' + det : '');
    }
  });
  // ανά δελτίο: μετρητής + ετικέτα ΠΕΡΑΣΕ / ΔΕΝ ΠΕΡΑΣΕ
  const lists = {};
  document.querySelectorAll('.card[data-slip]').forEach(card => {
    const codes = Array.from(card.querySelectorAll('.tk')).map(x => CODE[x.textContent] || 'pending');
    const v = B.slipVerdict(codes);
    const vd = card.querySelector('.vd'); if (vd) { vd.className = 'vd b-' + v[0]; vd.textContent = v[1]; }
    const cnt = card.querySelector('.slipcnt');
    if (cnt) { const n = k => codes.filter(x => k.indexOf(x) >= 0).length; cnt.innerHTML = '✅ <b>' + n(['won']) + '</b> · ❌ <b>' + n(['lost']) + '</b> · ⚽ <b>' + n(['play', 'ok']) + '</b> παίζονται · 🏁 <b>' + n(['wait']) + '</b> περιμένω αποτέλεσμα · ⏳ <b>' + n(['pending']) + '</b> δεν ξεκίνησαν'; }
    const name = card.dataset.slip; if (!(name in lists)) lists[name] = v[0];
  });
  const tally = {won: 0, lost: 0, live: 0, wait: 0, pending: 0};
  document.querySelectorAll('.chip[data-chip]').forEach(ch => {
    const v = lists[ch.dataset.chip]; if (!v) return;
    const nm = ch.textContent.replace(/^\S+\s/, ''); ch.textContent = VIC[v] + ' ' + nm; ch.className = 'chip b-' + v; tally[v]++;
  });
  const line = document.querySelector('#daysum .line');
  if (line && document.querySelector('.chip[data-chip]')) line.innerHTML = 'Σήμερα: <b class="ok">✅ ' + tally.won + '</b> πέρασαν · <b class="ko">❌ ' + tally.lost + '</b> δεν πέρασαν · ⚽ <b>' + tally.live + '</b> παίζονται · 🏁 <b>' + tally.wait + '</b> περιμένω αποτέλεσμα · ⏳ <b>' + tally.pending + '</b> δεν ξεκίνησαν';
  if (window.__calRefresh) window.__calRefresh();
  // γραμμή κατάστασης (μόνο όταν έχει νόημα): τι συμβαίνει αυτή τη στιγμή και αν ο browser φτάνει στο ESPN
  const S = B.status(), ls = document.getElementById('livestat'); if (!ls) return;
  const link = ' <a href="https://github.com/olatalive2/Betbot/actions/workflows/daily.yml"><b>Ανανέωση αποτελεσμάτων →</b></a>';
  const blocked = !S.browserOk && S.lastErr;
  if (tally.live) ls.innerHTML = '🔴 ' + tally.live + ' δελτία με αγώνες που παίζονται· ενημερώνεται κάθε 2 λεπτά' + (blocked ? ' · ⚠️ δεν φτάνω στο ESPN από τη συσκευή σου, δείχνω εκτίμηση από την ώρα.' + link : '');
  else if (tally.wait) ls.innerHTML = blocked ? ('⚠️ Δεν μπόρεσα να φέρω τα τελικά αποτελέσματα από τη συσκευή σου. Δείχνω ό,τι ήξερε το bot στην τελευταία εκτέλεση.' + link) : '🏁 Περιμένω τα τελικά αποτελέσματα· ελέγχω κάθε 2 λεπτά.';
  else ls.textContent = '';
}
const legs = rows.map(r => r.leg).concat(window.__calLegs ? window.__calLegs() : []);   // + αγώνες του ημερολογίου (σκορ live χωρίς να ανοίξεις τα δελτία)
if (legs.length) B.start(legs, update); else update();
// Αυτοέλεγχος: φτάνει η συσκευή σου στο ESPN; (μία ερώτηση κατά το άνοιγμα)
(function(){ var c = document.getElementById('espnchk'); if (!c) return;
  B.probe().then(function(r){ c.innerHTML = r === 'ok' ? '📡 Σύνδεση με ESPN από τη συσκευή σου: ✅ λειτουργεί' :
    '📡 Σύνδεση με ESPN από τη συσκευή σου: ⚠️ δεν απαντά (' + r + '). Τα αποτελέσματα θα φανούν μετά το επόμενο τρέξιμο του bot.'; }); })();

// 2) Προειδοποίηση όταν η σελίδα είναι ξεπερασμένη (το GitHub καθυστερεί τα προγραμματισμένα τρεξίματα)
const GEN = new Date(document.querySelector('meta[name=generated]').content), NOW = new Date();
const day = d => d.toLocaleDateString('el-GR', {timeZone: 'Europe/Athens'});
const ageH = (NOW - GEN) / 3600000;
const ban = document.getElementById('stale');
if (ban && (day(GEN) !== day(NOW) || ageH > 10)) {
  const when = GEN.toLocaleString('el-GR', {timeZone: 'Europe/Athens', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false});
  ban.hidden = false;
  ban.innerHTML = '⚠️ <b>Η σελίδα είναι ξεπερασμένη</b>: ενημερώθηκε ' + when + ' (πριν ' + Math.round(ageH) + ' ώρες). Το GitHub καθυστερεί τα προγραμματισμένα τρεξίματα. ' +
    '<a href="https://github.com/olatalive2/Betbot/actions/workflows/daily.yml">▶️ Πάτα εδώ → Run workflow για να τρέξει τώρα</a>';
}
// 3) Κάθε 5' ελέγχουμε αν υπάρχει νεότερη έκδοση και ΜΟΝΟ τότε ανανεώνουμε
async function checkNew() {
  try {
    const t = await (await fetch(location.pathname + '?t=' + Date.now())).text();
    const m = t.match(/<meta name="generated" content="([^"]+)"/);
    if (m && m[1] !== document.querySelector('meta[name=generated]').content) location.reload();
  } catch (e) { /* χωρίς δίκτυο: αγνοείται */ }
}
setInterval(checkNew, 5 * 60 * 1000);
})();
"""


def _pkey(c):
    return (c.get("match_id"), c.get("market"), c.get("selection"), c.get("line"))


def _cnt_html(legs, now=None) -> str:
    """Μέτρηση ✅/❌/⚽/🏁/⏳ ενός δελτίου (όταν τα σκέλη έχουν αποτέλεσμα). Ενημερώνεται και ζωντανά από τον browser."""
    if not any("res" in l for l in legs):
        return ""
    codes = [leg_state(l, now)[0] for l in legs]
    c = lambda *k: sum(1 for x in codes if x in k)
    return (f"<div class='cnt slipcnt'>✅ <b>{c('won')}</b> · ❌ <b>{c('lost')}</b> · ⚽ <b>{c('play')}</b> παίζονται · "
            f"🏁 <b>{c('wait')}</b> περιμένω αποτέλεσμα · ⏳ <b>{c('pending')}</b> δεν ξεκίνησαν</div>")


def _health_card(h) -> str:
    """Κάρτα «Υγεία αποτελεσμάτων»: γράφονται εγκαίρως τα ✅/❌;"""
    if not h:
        return ""
    if h["ok"]:
        head = "✅ Όλα τα αποτελέσματα που έπρεπε να γραφτούν, έχουν γραφτεί."
    else:
        head = (f"⚠️ {len(h['late'])} σκέλη εκκρεμούν πάνω από {20} λεπτά μετά το εκτιμώμενο τέλος του αγώνα"
                + (f" · {len(h['stuck'])} με αγώνα που έχει ήδη τελειώσει αλλά δεν κρίθηκαν (ΛΑΘΟΣ — πες το)" if h["stuck"] else "") + ".")
    rows = ""
    if h.get("n_lat"):
        rows = (f"<p class='muted'>Τελευταίες 14 ημέρες ({h['n_lat']} σκέλη): το αποτέλεσμα γράφεται κατά μέσο όρο <b>{h['avg']:.0f}'</b> μετά το εκτιμώμενο τέλος του αγώνα "
                f"(διάμεσος {h['med']:.0f}', χειρότερο {h['max']:.0f}'), και το <b>{h['within30'] * 100:.0f}%</b> μέσα σε 30'.</p>")
    else:
        rows = "<p class='muted'>Το ιστορικό καθυστερήσεων αρχίζει να μαζεύεται από 17/11/2026 (νέα δελτία).</p>"
    lt = "".join(f"<li>{E(x['label'])} ({E(x['slip'])}) — {x['min']}' μετά το τέλος</li>" for x in h["late"][:8])
    lt = f"<ul class='rules'>{lt}</ul>" if lt else ""
    return (f"<div class='card'><h3>Υγεία αποτελεσμάτων</h3><p>{head}</p>{lt}{rows}"
            "<p class='muted'>Το «εκτιμώμενο τέλος» = έναρξη + 150' (ποδόσφαιρο), 180' (μπάσκετ), 210' (NFL). Ο φύλακας ξεκινά νέο γύρο ~10' μετά.</p></div>")


def fmt_p(p) -> str:
    """Πιθανότητα δελτίου για την οθόνη: «49% · 1 στις 2», «0,9% · 1 στις 115» (κάτω από 10% με δεκαδικό ώστε τα λαχεία να μη δείχνουν «1%»)."""
    if not p or p <= 0:
        return "—"
    t = f"{p * 100:.0f}%" if p >= 0.1 else f"{p * 100:.1f}%".replace(".", ",")
    return f"{t} · 1 στις {round(1 / p)}"


def _enrich(legs, cidx, fair=False, tctx=None):
    """Προσθέτει «Γιατί;», φόρμα, κινήσεις από τις τωρινές επιλογές (όπου υπάρχουν) στα κλειδωμένα σκέλη της βάσης.
    Με tctx = {"scores":…, "lgmap":…}: προσθέτει και τα πεδία παρακολούθησης (αποτέλεσμα, σκορ, id αγώνα ESPN) για ✅/❌."""
    out = []
    for l in legs:
        d = dict(l)
        if tctx is not None:
            mid = l.get("match_id")
            sc = (tctx["scores"] or {}).get(mid)
            d["res"] = l.get("result")
            d["sc"] = [sc[0], sc[1]] if sc and sc[0] is not None else None
            d["eid"] = mid[5:] if isinstance(mid, str) and mid.startswith("espn:") else (mid[11:] if isinstance(mid, str) and mid.startswith("euroleague:") else None)
            d["lg"] = "EL" if isinstance(mid, str) and mid.startswith("euroleague:") else tctx["lgmap"].get(l.get("league"))
            d["ko"] = l.get("kickoff")
            d["fair"] = fair
            d["act"] = (tctx.get("acts") or {}).get(f"{mid}|{l.get('market')}|{l.get('selection')}|{l.get('line')}", "")   # τι έγινε πραγματικά (κόρνερ, κάρτες, παίκτης)
            if l.get("result") in (None, "open"):          # 🔔 αλλαγές από την προηγούμενη εκτέλεση (διαιτητής, απουσίες, απόδοση)
                d["changes"] = [x["detail"] for x in (tctx.get("changes") or {}).get(mid, [])
                                if str(x.get("kind")) != "odds" or l.get("label", "") in x["detail"]]
        c = (cidx or {}).get(_pkey(l)) or {}
        for k in ENRICH:
            if c.get(k) is not None and not d.get(k):
                d[k] = c[k]
        d.setdefault("league_name", l.get("league"))
        # Έλεγχος ΞΑΝΑ τώρα: αν η επιλογή (σε κλειδωμένο δελτίο) δεν θα περνούσε πια τους κανόνες (π.χ. βασικός παίκτης εκτός), προειδοποίηση
        if c and "slips" in (c.get("blocked") or ()) and l.get("result") in (None, "open"):
            d["veto_now"] = "; ".join(c.get("warnings") or [])[:240] or "δεν περνά πια τους κανόνες"
        if fair and d.get("odds"):                 # σκέλος χωρίς απόδοση: «παίξ' το αν ≥»
            d["play_if"] = d["odds"]
            d["fair_odds"] = (1 / d["p"]) if d.get("p") else d["odds"]
            d["odds"] = None
        out.append(d)
    return out


def _lot_note(sl) -> str:
    """Ειλικρινής σημείωση για δελτία μεγάλης απόδοσης: πιθανότητα και αναμενόμενο αποτέλεσμα."""
    if not sl or not sl.get("p_win"):
        return ""
    p = sl["p_win"]
    ev = (p * sl["total_odds"] - 1) * 100
    return (f"<p class='muted'><b>Λαχείο, όχι στρατηγική.</b> Πιθανότητα να βγει: <b>{p * 100:.1f}%</b> (1 στις {round(1 / p)}). "
            f"Αναμενόμενο ανά 1€: <b>{ev:+.0f}%</b>. Παίζεται μόνο για πλάκα, με το ποσό του λαχείου.</p>")


def _tiles(items) -> str:
    return "<div class='tiles'>" + "".join(f"<div class='tile'><div class='k'>{k}</div><div class='v {c}'>{v}</div></div>"
                                           for k, v, c in items) + "</div>"


def _plan_html(P, plan, cfg, tz, cidx, tctx=None) -> str:
    if not plan:
        return "<div class='card'><p class='muted'>Το πλάνο δεν είναι διαθέσιμο.</p></div>"
    ws = plan["week"]
    head = ("<details class='card'><summary><b>ℹ️ Πώς υπολογίζεται το πλάνο</b> <span class='muted'>· ποσά, όρια, λογιστική</span></summary>"
            + _tiles([("Σύνολο σήμερα", f"{plan['total']:.2f}€", ""), ("Διαθέσιμο εβδομάδας", f"{ws['remaining']:.2f}€", ""),
                      ("Ζημιά εβδομάδας", f"{ws['settled_loss']:.2f}€ / {ws['loss_limit']:.0f}€", ""),
                      ("Ανοιχτά", f"{ws['open_stake']:.2f}€", "")])
            + "".join(f"<p>{E(n)}</p>" for n in plan["notes"])
            + "<p class='muted'>Παίζεις ΜΟΝΟ δελτία (όχι μονά). Τα ποσά είναι ΑΝΩΤΑΤΑ όρια, όχι υποχρέωση. Το αναμενόμενο μακροπρόθεσμο "
              "αποτέλεσμα είναι μικρή ζημιά (περίπου −3% του ποσού, βλ. backtest)· παίζεις μόνο ό,τι μπορείς να χάσεις. "
              "Η εβδομαδιαία λογιστική υποθέτει ότι έπαιξες το πλάνο κάθε μέρα.</p></details>")
    cards = []
    for it in plan["items"]:
        legs = _enrich(it["legs"], cidx, tctx=tctx)
        ev = it["ev"] * 100
        srcs = sorted({SRC_NAME.get(l.get("best_source") or "", "") for l in it["legs"]} - {""})
        _vc, _vt = verdict([leg_state(l, tctx["now"] if tctx else None)[0] for l in legs]) if tctx else ("pending", "")
        sl_ = {"legs": legs, "total_odds": it["total_odds"], "p_win": it["p_win"], "p_market": None, "fair": False, "list": it["list"]}
        cards.append(P.slip_block(sl_, it["title"], it["stake"],
                                  f"<p class='muted'>Τιμές: {E(', '.join(srcs) or 'αγοράς')}. Πάτα «Γιατί;» σε κάθε επιλογή. "
                                  "Ψάξε την ίδια επιλογή στο πρακτορείο σου· αν η απόδοση εκεί είναι αισθητά χαμηλότερη, προτίμησε να μην παίξεις.</p>"))
    return head + "".join(cards)


SRC_NAME = {"espn": "ESPN", "espn_max": "ESPN", "fdco": "μέσος όρος πρακτορείων", "fdco_max": "καλύτερη τιμή πρακτορείων",
            "oddsapi": "μέσος όρος πρακτορείων", "oddsapi_max": "καλύτερη τιμή πρακτορείων"}


def _slip_compact(P, title, sl, cidx, fair=False, tctx=None) -> str:
    legs = _enrich(sl["legs"], cidx, fair=fair, tctx=tctx)
    if fair:
        stats = _tiles([("Ελάχιστη απόδοση", f"{sl['total_odds']:.2f}", ""), ("Πιθανότητα", f"{sl['p_win'] * 100:.0f}%", "")])
        note = "<p class='muted'>Δεν βρέθηκε απόδοση πρακτορείου: παίζεις μόνο αν σου δίνει τουλάχιστον την «ελάχιστη απόδοση».</p>"
    else:
        ev = (sl["p_win"] * sl["total_odds"] - 1) * 100
        stats = _tiles([("Απόδοση", f"{sl['total_odds']:.2f}", ""), ("Πιθανότητα", f"{sl['p_win'] * 100:.0f}%", ""),
                        ("Αναμενόμενο ανά 1€", f"{ev:+.0f}%", "")])
        note = ""
    return f"<h4>{E(title)}</h4>{stats}{note}{P.pick_table(legs)}"


def _alternatives_html(P, lists, plan, cfg, cidx, tctx=None, view=None) -> str:
    """Άλλα δελτία (από όλες τις κατηγορίες) που θα μπορούσες να παίξεις σήμερα αντί/εκτός των προτεινόμενων."""
    if plan and plan.get("week", {}).get("stop"):
        return ""
    in_plan = {it.get("list") for it in (plan or {}).get("items", [])}
    unit = cfg["bankroll"]["unit"]
    blocks = []
    for lid, key, title in (("morning", "morning", "☀️ Πρωινό δελτίο"), ("safe", "safe", "Safe δελτίο"), ("overs", "overs", "Over δελτίο"),
                            ("fair_corners", "corners", "🚩 Δελτίο κόρνερ"),
                            ("fair_cards", "cards", "🟨 Δελτίο καρτών"), ("fair_throw_ins", "throw_ins", "↔️ Δελτίο πλάγιων"),
                            ("fair_players", "players", "👤 Δελτίο παικτών")):
        if lid in in_plan or (lid == "safe" and "safe" in in_plan):
            continue
        if not ((cfg.get("lists") or {}).get(key) or {}).get("enabled", True):
            continue                      # κλειστή λίστα (μόνο σκιώδης): δεν προτείνεται ούτε φαίνεται στο ημερολόγιο
        sl = view(lid, lists[key].get("slip"), fair=lid.startswith("fair_")) if view else lists[key].get("slip")
        if sl and (sl["total_odds"] <= 8):
            blocks.append(_slip_compact(P, title, sl, cidx, fair=bool(sl.get("fair")), tctx=tctx))
    if not blocks:
        return ""
    return ("<div class='card'><h3>➕ Δελτία που επίσης θα μπορούσες να παίξεις σήμερα</h3>"
            "<p class='muted'>Τα δελτία των άλλων κατηγοριών (Safe, κόρνερ, κάρτες, παίκτες): είναι ΤΑ ΙΔΙΑ που βλέπεις στα «Δελτία» και στο Ημερολόγιο, εικονικά τα μετράμε όλα. Δεν προστίθενται στο πλάνο ποσών: αν προτιμάς κάποιο "
            f"<b>αντί</b> για τα προτεινόμενα, κράτα το ίδιο ποσό ({unit:.2f}€) και το όριο των στοιχημάτων της ημέρας.</p>"
            + "".join(blocks) + "</div>")


def _lottery_html(P, lists, cfg, cidx, tctx=None, view=None) -> str:
    """Δελτία μεγάλης απόδοσης (10+/30+/100+): ΜΟΝΟ ως λαχεία, στο τέλος, με ειλικρινή πιθανότητα."""
    parts = []
    for lid, title in (("x10", "🎯 Δελτίο 10+"), ("x30", "🔥 Δελτίο 30+"), ("x100", "🎰 Δελτίο 100+")):
        if not ((cfg.get("lists") or {}).get(lid) or {}).get("enabled", True):
            continue                      # λαχεία κλειστά από 27/11/2026 (μόνο σκιώδη)
        sl = view(lid, lists[lid]["slip"]) if view else lists[lid]["slip"]
        if sl:
            parts.append(f"<h4>{title}: απόδοση {sl['total_odds']:.1f}</h4>{_lot_note(sl)}{P.pick_table(_enrich(sl['legs'], cidx, tctx=tctx))}")
    if not parts:
        return ""
    return ("<details class='card'><summary><b>🎰 Λαχεία</b> <span class='muted'>· μόνο για πλάκα · πιθανότητα κάτω από ~10%</span></summary>"
            "<p class='muted'>Δελτία με μεγάλη απόδοση βγαίνουν σπάνια και έχουν τη μεγαλύτερη αναμενόμενη ζημιά. "
            f"Αν θες ένα, παίζεις το πολύ {cfg['bankroll']['lottery_stake']:.2f}€ τη βδομάδα.</p>" + "".join(parts) + "</details>")


def _picks_details(P, picks, title="Όλες οι επιλογές της κατηγορίας (για αναφορά)") -> str:
    if not picks:
        return ""
    return f"<details class='card'><summary>{E(title)}</summary>{P.pick_table(picks)}</details>"


def _leg_ticks(legs, scores, fair=False) -> str:
    rows = []
    for l in legs:
        ic = RESIC.get(l.get("result") or "open", "⏳")
        sc = scores.get(l["match_id"])
        stxt = f"{sc[0]}-{sc[1]}" if sc and sc[0] is not None else ""
        price = (f"≥ {l['odds']:.2f}" if fair else f"@ {l['odds']:.2f}") if l.get("odds") else ""
        rows.append(f"<div class='tk'><span class='ic'>{ic}</span><div><b>{E(l['home'])} – {E(l['away'])}</b> "
                    f"<span class='sc'>{stxt}</span><div class='muted'>{E(str(l.get('label') or ''))} {price}</div></div></div>")
    return "".join(rows)


def _slip_history_body(sl, st, lid) -> tuple[str, str]:
    """(επικεφαλίδα-ετικέτα, σώμα) ενός κλεισμένου δελτίου με ✅/❌ ανά αγώνα."""
    res = [l.get("result") or "open" for l in sl["legs"]]
    done = sum(1 for r in res if r in ("won", "lost", "void"))
    verdict = {"won": "<span class='ok'>✅ ΠΕΡΑΣΕ</span>", "lost": "<span class='ko'>❌ ΔΕΝ ΠΕΡΑΣΕ</span>",
               "void": "↩️ Άκυρο"}.get(sl["status"], f"⏳ Σε εξέλιξη ({done}/{len(res)} κρίθηκαν)")
    fair = lid.startswith("fair_")
    price = f"ελάχιστη απόδοση {sl['total_odds']:.2f}" if fair else f"απόδοση {sl['total_odds']:.2f}"
    body = (f"<p class='muted'>{price} · πιθανότητα που είχαμε εκτιμήσει {sl['model_prob'] * 100:.0f}% · "
            f"{sum(1 for r in res if r == 'won')}/{len(res)} επιλογές βγήκαν</p>" + _leg_ticks(sl["legs"], st["scores"], fair))
    return verdict, body


def _yesterday_card(st, lid) -> str:
    """📅 Το δελτίο ΤΗΣ ΧΘΕΣΙΝΗΣ ημέρας αυτής της κατηγορίας, με ✅/❌ ανά αγώνα. Αν χθες δεν υπήρχε δελτίο, το λέει καθαρά
    και δείχνει (αναδιπλωμένο) το τελευταίο δελτίο που υπήρξε."""
    if not st:
        return ""
    from datetime import timedelta
    yday = st["today"] - timedelta(days=1)
    sl = st["yesterday"].get(lid)
    name = NAMES_HIST.get(lid, lid)
    if sl and sl["day"] == yday:
        verdict, body = _slip_history_body(sl, st, lid)
        return f"<div class='card'><h3>📅 Χθες ({yday:%d/%m}) · {E(name)}: {verdict}</h3>{body}</div>"
    head = f"<div class='card'><h3>📅 Χθες ({yday:%d/%m}) · {E(name)}</h3><p class='muted'>Χθες δεν υπήρχε δελτίο σε αυτή την κατηγορία.</p>"
    if not sl:
        return head + "</div>"
    verdict, body = _slip_history_body(sl, st, lid)
    return head + f"<details><summary>Τελευταίο δελτίο ({sl['day']:%d/%m}): {verdict}</summary>{body}</details></div>"


NAMES_HIST = {"morning": "☀️ Πρωινό", "recommended": "⭐ Προτεινόμενο", "top2": "🎯 Top2", "best": "💪 Τα πιο δυνατά", "safe": "Safe", "x10": "🎯 10+", "x30": "🔥 30+", "x100": "🎰 100+", "duo": "🎲 Δίδυμο 5–10",
              "overs": "Over", "btts": "BTTS", "nba_pts": "🏀 Πόντοι NBA", "corners": "🚩 Κόρνερ", "cards": "🟨 Κάρτες", "combo": "🔀 Συνδυαστικό", "fair_corners": "🚩 Κόρνερ", "fair_cards": "🟨 Κάρτες",
              "fair_throw_ins": "↔️ Πλάγια", "fair_players": "👤 Παίκτες"}


def _pct1(x):
    return "—" if x is None else f"{x * 100:.0f}%"


def _history_stats_html(st) -> str:
    """Στατιστικά ιστορικού: ποια δελτία πέρασαν, ημερολόγιο, ανάλυση επιλογών."""
    if not st or not st["n_slips"]:
        return ("<div class='card'><h3>📊 Στατιστικά δελτίων</h3><p class='muted'>Δεν υπάρχει ακόμα ιστορικό. Από αύριο κάθε πρωί "
                "καταγράφεται ΕΝΑ δελτίο ανά κατηγορία και την επόμενη μέρα φαίνεται αν πέρασε.</p></div>")
    rows, rows2 = [], []
    for lid, h in st["summary"].items():
        if not h["n"]:
            continue
        pl = "—" if h["pl"] is None else f"{h['pl']:+.2f}"
        nm = E(NAMES_HIST[lid])
        rows.append(f"<tr><td>{nm}</td><td class='n'>{h['n']}</td><td class='n ok'>{h['won']}</td>"
                    f"<td class='n ko'>{h['lost']}</td><td class='n'>{h['open']}</td><td class='n'><b>{_pct1(h['pass'])}</b></td></tr>")
        rows2.append(f"<tr><td>{nm}</td><td class='n'>{_pct1(h['avg_p'])}</td><td class='n'>{_pct1(h['leg_hit'])}</td>"
                     f"<td class='n'>{h['avg_odds']:.2f}</td><td class='n'>{pl}</td></tr>")
    summ = ("<div class='card'><h3>📊 Πόσα δελτία πέρασαν ανά κατηγορία</h3><p class='muted'>«Πέρασε» = βγήκαν ΟΛΕΣ οι επιλογές.</p>"
            "<div class='tbl'><table><thead><tr><th>Κατηγορία</th><th>Δελτία</th><th>✅</th><th>❌</th><th>⏳</th><th>Επιτυχία</th></tr></thead>"
            "<tbody>" + "".join(rows) + "</tbody></table></div>"
            "<h4>Ακρίβεια και απόδοση</h4><p class='muted'>«Αναμενόταν» = η πιθανότητα που είχαμε εκτιμήσει για τα δελτία που κρίθηκαν· αν η πραγματική "
            "επιτυχία είναι σταθερά πιο χαμηλή, το bot είναι υπερβολικά αισιόδοξο. Κ/Ζ σε μονάδες του 1 (όχι για κατηγορίες χωρίς απόδοση).</p>"
            "<div class='tbl'><table><thead><tr><th>Κατηγορία</th><th>Αναμενόταν</th><th>Επιτ. επιλογών</th><th>Μέση απόδ.</th><th>Κ/Ζ</th></tr></thead>"
            "<tbody>" + "".join(rows2) + "</tbody></table></div></div>")
    # ημερολόγιο
    cols = [l for l in st["summary"] if st["summary"][l]["n"]]
    grid_rows = []
    for d, cells in st["grid"].items():
        tds = "".join(f"<td>{RESIC.get(cells.get(l), '·')}</td>" for l in cols)
        n_ok = sum(1 for c in cells.values() if c == "won")
        n_ko = sum(1 for c in cells.values() if c == "lost")
        grid_rows.append(f"<tr><td class='d'>{d:%d/%m}</td>{tds}<td><b class='ok'>{n_ok}</b> / <b class='ko'>{n_ko}</b></td></tr>")
    grid = ("<div class='card'><h3>🗓️ Ημερολόγιο: ποια δελτία πέρασαν κάθε μέρα</h3><p class='muted'>✅ πέρασε · ❌ δεν πέρασε · ⏳ σε εξέλιξη · "
            "· δεν υπήρχε. Τελευταία στήλη: πόσα πέρασαν / πόσα όχι εκείνη τη μέρα.</p><div class='tbl'><table class='grid'><thead><tr><th></th>"
            + "".join(f"<th>{E(NAMES_HIST[l].split(' ')[0])}</th>" for l in cols) + "<th>✅/❌</th></tr></thead><tbody>"
            + "".join(grid_rows) + "</tbody></table></div></div>") if grid_rows else ""

    def table(title, rows_, keyname, note=""):
        if not rows_:
            return ""
        tr = "".join(f"<tr><td>{E(str(r['key']))}</td><td class='n'>{r['n']}</td><td class='n'>{r['won']}</td>"
                     f"<td class='n'><b>{r['hit'] * 100:.0f}%</b></td><td class='n'>{_pct1(r['p'])}</td></tr>" for r in rows_)
        return (f"<h4>{title}</h4>{note}<div class='tbl'><table><thead><tr><th>{keyname}</th><th>Επιλογές</th><th>Βγήκαν</th>"
                f"<th>Επιτυχία</th><th>Αναμενόταν</th></tr></thead><tbody>{tr}</tbody></table></div>")

    lg = st["legs"]
    legs = ""
    if lg["n"]:
        legs = ("<div class='card'><h3>🔬 Ανάλυση επιλογών (για να βελτιώνουμε το bot)</h3>"
                f"<p class='muted'>{lg['n']} διακριτές επιλογές που έχουν κριθεί (η ίδια επιλογή σε πολλά δελτία μετράει μία φορά). "
                "Με λίγες επιλογές τα ποσοστά είναι ασταθή· χρειάζονται δεκάδες για συμπέρασμα.</p>"
                + table("Ανά πιθανότητα (βαθμονόμηση)", lg["by_p"], "Πιθανότητα")
                + table("Ανά άθλημα", lg["by_sport"], "Άθλημα") + table("Ανά αγορά", lg["by_market"], "Αγορά")
                + table("Ανά διοργάνωση", lg["by_league"], "Διοργάνωση", "<p class='muted'>Μόνο διοργανώσεις με ≥5 επιλογές.</p>") + "</div>")
    # αναλυτικά τελευταίων ημερών
    byday = {}
    for sl in st["recent"]:
        byday.setdefault(sl["created_at"][:10], []).append(sl)
    det = []
    for day, ss in list(byday.items())[:7]:
        inner = "".join(f"<h4>{E(NAMES_HIST[s['list_name']])}: {RESIC.get(s['status'], '⏳')}</h4>"
                        f"{_leg_ticks(s['legs'], st['scores'], s['list_name'].startswith('fair_'))}" for s in ss)
        det.append(f"<details><summary><b>{day[8:10]}/{day[5:7]}</b> · "
                   f"✅ {sum(1 for s in ss if s['status'] == 'won')} · ❌ {sum(1 for s in ss if s['status'] == 'lost')}</summary>{inner}</details>")
    detail = ("<div class='card'><h3>📅 Αναλυτικά οι τελευταίες μέρες (✅/❌ σε κάθε αγώνα)</h3>" + "".join(det) + "</div>") if det else ""
    return summ + grid + legs + detail


VERDICT_IC = {"won": "✅", "lost": "❌", "live": "⚽", "wait": "🏁", "pending": "⏳"}


def _day_summary_html(today_slips, cidx, tctx) -> str:
    """Γραμμή πάνω-πάνω: ποια δελτία της ημέρας πέρασαν / δεν πέρασαν / παίζονται, ένα «chip» ανά κατηγορία."""
    from .stats import LISTS, NAMES
    if not today_slips:
        return "<div class='daysum' id='daysum'><div class='line muted'>Σήμερα δεν έχει καταγραφεί ακόμα δελτίο.</div></div>"
    chips, cnt = [], {"won": 0, "lost": 0, "live": 0, "wait": 0, "pending": 0}
    for lid in LISTS:
        fz = today_slips.get(lid)
        if not fz:
            continue
        legs = _enrich(fz["legs"], cidx, fair=lid.startswith("fair_"), tctx=tctx)
        code, _ = verdict([leg_state(l, tctx["now"])[0] for l in legs])
        cnt[code] += 1
        chips.append(f"<span class='chip b-{code}' data-chip=\"{lid}\">{VERDICT_IC[code]} {E(NAMES[lid])}</span>")
    line = (f"Σήμερα: <b class='ok'>✅ {cnt['won']}</b> πέρασαν · <b class='ko'>❌ {cnt['lost']}</b> δεν πέρασαν · ⚽ <b>{cnt['live']}</b> παίζονται · "
            f"🏁 <b>{cnt['wait']}</b> περιμένω αποτέλεσμα · ⏳ <b>{cnt['pending']}</b> δεν ξεκίνησαν")
    return f"<div class='daysum' id='daysum'><div class='line'>{line}</div><div class='chips'>{''.join(chips)}</div></div>"


DASH_JS = r"""
(function(){
  var d=document.getElementById('dash'); if(!d) return;
  var IC={won:'✅',lost:'❌',live:'⚽',wait:'🏁',pending:'⏳'};
  var esc=function(t){return String(t==null?'':t).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});};
  function nxt(){var a=[];try{a=JSON.parse(d.getAttribute('data-next')||'[]');}catch(e){} var now=Date.now(),b=null;
    a.forEach(function(x){var t=new Date(x.ko).getTime(); if(t>now&&(!b||t<b.t))b={t:t,x:x};});
    var el=document.getElementById('dash-next'); if(!el)return;
    if(!b){el.innerHTML='Κανένας άλλος αγώνας των δελτίων δεν περιμένει να ξεκινήσει.';return;}
    var m=Math.round((b.t-now)/60000), when=m<60?('σε '+m+' λεπτά'):('σε '+Math.floor(m/60)+'ω '+(m%60)+'λ');
    el.innerHTML='⏱ Επόμενος αγώνας: <b>'+esc(b.x.t)+'</b> <span class="muted">· '+esc(b.x.c)+' · '+new Date(b.t).toLocaleTimeString('el-GR',{hour:'2-digit',minute:'2-digit'})+' ('+when+')</span>';}
  function sync(){var chips=document.querySelectorAll('#daysum .chip'); if(!chips.length)return; var cnt={won:0,lost:0,live:0,wait:0,pending:0};
    Array.prototype.forEach.call(chips,function(c){var m=(c.className.match(/b-(\w+)/)||[])[1]; if(m&&cnt[m]!=null)cnt[m]++; var id=c.getAttribute('data-chip'), r=d.querySelector('[data-chip-row="'+id+'"]'); if(r&&m){r.className='drow s-'+m; var ic=r.querySelector('.dic'); if(ic)ic.textContent=IC[m]||'';}});
    var set=function(k,v){var e=document.getElementById('dt-'+k); if(e)e.textContent=v;}; set('won',cnt.won); set('lost',cnt.lost); set('live',cnt.live); set('pending',cnt.pending+cnt.wait);}
  d.addEventListener('click',function(e){var r=e.target.closest('[data-go]'); if(!r)return; var g=document.querySelector('.bar button[data-g=slips]'); if(g)g.click(); var c=document.querySelector('#cn-slips button[data-t="'+r.getAttribute('data-go')+'"]'); if(c)c.click();});
  var ds=document.getElementById('daysum'); if(ds&&window.MutationObserver){new MutationObserver(sync).observe(ds,{subtree:true,attributes:true,childList:true,characterData:true});}
  sync(); nxt(); setInterval(nxt,60000);
})();
"""


def _today_dashboard(today_slips, cidx, tctx, loc, n_matches, cfg) -> str:
    """Η αρχική σε μία ματιά: πόσα δελτία πέρασαν/έπεσαν/παίζονται, ο επόμενος αγώνας και τα σημερινά δελτία χωρισμένα σε «☀️ Πρωινά» και «Υπόλοιπης ημέρας»
    (ένα πάτημα ανοίγει την κατηγορία). Οι αριθμοί συγχρονίζονται ζωντανά με τη γραμμή #daysum που ενημερώνει το live JS."""
    from .stats import LISTS, NAMES, TAB_LIST
    inv = {v: k for k, v in TAB_LIST.items()}
    now = tctx["now"]
    cnt = {"won": 0, "lost": 0, "live": 0, "wait": 0, "pending": 0}
    grp_m, grp_r, kos = [], [], []
    for lid in LISTS:
        fz = today_slips.get(lid)
        if not fz:
            continue
        legs = _enrich(fz["legs"], cidx, fair=lid.startswith("fair_"), tctx=tctx)
        states = [leg_state(l, now)[0] for l in legs]
        code, _ = verdict(states)
        cnt[code] = cnt.get(code, 0) + 1
        nw = sum(1 for c in states if c in ("won", "void"))
        for l, c in zip(legs, states):
            if c == "pending" and (l.get("ko") or l.get("kickoff")):
                kos.append({"ko": l.get("ko") or l.get("kickoff"), "t": f"{l.get('home', '')} – {l.get('away', '')}", "c": NAMES.get(lid, lid)})
        odds = "" if lid.startswith("fair_") else f" · απόδοση {fz['total_odds']:.2f}"
        row = (f"<button type='button' class='drow s-{code}' data-chip-row='{lid}' data-go='{inv.get(lid, lid)}'>"
               f"<span class='dic'>{VERDICT_IC[code]}</span><span class='dmain'><b>{E(NAMES.get(lid, lid))}</b>"
               f"<small>{nw}/{len(legs)} σκέλη ✅{odds}</small></span><span class='dp'>{fmt_p(fz['model_prob'])}</span><span class='dgo'>›</span></button>")
        (grp_m if lid == "morning" else grp_r).append(row)
    tile = lambda key, ic, lab, cls="": f"<div class='dtile {cls}'><div class='dn' id='dt-{key}'>{cnt.get(key, 0) + (cnt.get('wait', 0) if key == 'pending' else 0)}</div><div class='dl'>{ic} {lab}</div></div>"
    body = ""
    if grp_m:
        body += "<div class='dgrp'>☀️ Πρωινά</div>" + "".join(grp_m)
    if grp_r:
        body += "<div class='dgrp'>Υπόλοιπης ημέρας</div>" + "".join(grp_r)
    if not body:
        body = "<p class='muted' style='margin:8px 2px'>Δεν έχει βγει ακόμα δελτίο σήμερα.</p>"
    import json as _json
    nxt = _json.dumps(sorted(kos, key=lambda x: x["ko"])[:12], ensure_ascii=False)
    return (f"<section class='dash' id='dash' data-next='{E(nxt)}'><div class='dtiles'>" + tile("won", "✅", "πέρασαν", "ok") + tile("lost", "❌", "έπεσαν", "ko")
            + tile("live", "⚽", "παίζονται") + tile("pending", "⏳", "περιμένουν") + "</div>"
            "<div class='dnext' id='dash-next'></div>" + body + "</section><script>" + DASH_JS + "</script>")


def _goals_card(g) -> str:
    if not g:
        return ""
    t = g["targets"]
    ws = g["week"]
    ok = lambda b: "✅" if b else "⏳"
    clv_n = g["n_clv"]
    clv_txt = "—" if g["clv_mean"] is None else f"{g['clv_mean'] * 100:+.1f}%"
    pos_txt = "—" if g["clv_pos"] is None else f"{g['clv_pos'] * 100:.0f}%"
    done = clv_n >= t["clv_n"] and g["weeks"] >= t["weeks"]
    if done:
        good = (g["clv_mean"] or 0) >= t["clv_mean"] and (g["clv_pos"] or 0) > 0.5
        verdict = ("✅ Το CLV ξεπερνά το +1% και η πλειοψηφία των επιλογών έχει καλύτερη τιμή από το κλείσιμο: συνεχίζουμε· αύξηση ποσού το πολύ ×2."
                   if good else "⚠️ Το CLV δεν δείχνει πλεονέκτημα: κράτα το ποσό σταθερό ως διασκέδαση ή σταμάτα. ΔΕΝ αυξάνουμε ποσό.")
    else:
        verdict = f"Χρειάζονται ≥{t['clv_n']} διακριτές επιλογές και ≥{t['weeks']} εβδομάδες για απόφαση."
    rec = "—" if g["rec_hit"] is None else f"{g['rec_hit'] * 100:.0f}% ({g['rec_n']} δελτία)"
    rows = [
        ("1. Προστασία", f"ζημιά εβδομάδας {ws['settled_loss']:.2f}€ από όριο {ws['loss_limit']:.0f}€", ok(not ws["stop"])),
        ("2. Μάθηση (CLV)", f"{clv_n}/{t['clv_n']} διακριτές επιλογές · μέσο CLV {clv_txt} (στόχος ≥ +1%) · θετικές {pos_txt} · "
                            f"{g['weeks']:.1f}/{t['weeks']} εβδομάδες", ok(done)),
        ("3. Προτεινόμενο δελτίο", f"βγήκε στο {rec} (στόχος ~{t['rec_hit'][0] * 100:.0f}–{t['rec_hit'][1] * 100:.0f}% μετά από {t['rec_days']}+ δελτία)",
         ok(g["rec_n"] >= t["rec_days"])),
        ("4. Αύξηση ποσού", "μόνο αν επιτευχθεί ο στόχος 2 με θετικό αποτέλεσμα", "⏳"),
    ]
    return ("<div class='card'><h3>🎯 Στόχοι</h3><div class='tbl'><table><tbody>"
            + "".join(f"<tr><td>{c}</td><td><b>{E(a)}</b></td><td>{E(b)}</td></tr>" for a, b, c in rows)
            + f"</tbody></table></div><p>{E(verdict)}</p></div>")


def _clv_card(clv) -> str:
    if not clv or not clv.get("n"):
        return ("<div class='card'><h3>🎯 CLV – παίρνουμε καλύτερη τιμή από την αγορά;</h3><p class='muted'>Δεν υπάρχουν ακόμα αρκετά "
                "δεδομένα. Μετά τους πρώτους αγώνες θα φαίνεται αν οι τιμές που προτείνουμε είναι υψηλότερες από τις τελευταίες πριν το ματς.</p></div>")
    good = clv["mean"] > 0
    return (f"<div class='card'><h3>🎯 CLV – παίρνουμε καλύτερη τιμή από την αγορά;</h3><p class='muted'>Σύγκριση της τιμής που "
            "προτείναμε με την τελευταία τιμή που είδαμε πριν τον αγώνα. Θετικό CLV σε βάθος χρόνου = πραγματική αξία· "
            "χρειάζονται 200+ επιλογές για σοβαρό συμπέρασμα.</p><div class='tiles'>"
            f"<div class='tile'><div class='k'>Επιλογές</div><div class='v'>{clv['n']}</div></div>"
            f"<div class='tile'><div class='k'>Μέσο CLV</div><div class='v {'pos' if good else ''}'>{clv['mean'] * 100:+.1f}%</div></div>"
            f"<div class='tile'><div class='k'>Με καλύτερη τιμή</div><div class='v'>{clv['pos'] * 100:.0f}%</div></div>"
            + (f"<div class='tile'><div class='k'>Αναμ. κέρδος vs Pinnacle ({clv['fair_n']})</div><div class='v {'pos' if clv['fair_mean'] > 0 else 'neg'}'>{clv['fair_mean'] * 100:+.1f}%</div></div>"
               if clv.get("fair_mean") is not None else "") + "</div></div>")


CHECK_JS = r"""
(function(){
  var root=document.getElementById('chk'); if(!root) return;
  var rows=[], mine=[], q='';
  var esc=function(t){return String(t==null?'':t).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});};
  var KEY='betbot_check1';
  function save(){try{localStorage.setItem(KEY,JSON.stringify(mine.map(function(r){return rid(r);})));}catch(e){}}
  function rid(r){return r.id+'|'+r.lb;}
  function hh(ko){var d=new Date(ko);return d.toLocaleString('el-GR',{weekday:'short',hour:'2-digit',minute:'2-digit'});}
  function pc(p){return Math.round(p*100)+'%';}
  function face(p){return p>=0.75?'🟢':p>=0.62?'🟡':'🔴';}
  function render(){
    var box=document.getElementById('chk-mine'), res=document.getElementById('chk-res'), sum=document.getElementById('chk-sum');
    if(!mine.length){box.innerHTML='<p class="muted">Δεν έχεις βάλει ακόμα επιλογές. Ψάξε αγώνα πάνω και πάτα +.</p>';sum.innerHTML='';}
    else{
      var p=1,o=1,allo=true,warn=[],grpd={};
      box.innerHTML=mine.map(function(r,i){
        (grpd[r.id]=grpd[r.id]||[]).push(r.p); p*=r.p; if(r.o)o*=r.o; else allo=false; if(r.w)warn.push(r.h+' – '+r.a); if(r.wn)warn.push(r.wn);
        return '<div class="chkrow"><div><b>'+esc(r.h)+' – '+esc(r.a)+'</b><div class="muted">'+hh(r.ko)+' · '+esc(r.lg||'')+'</div><div>'+esc(r.lb)+(r.o?' @'+r.o.toFixed(2):'')+
               (r.w?' <span class="muted">⛔ αδύναμη αγορά για τα βασικά δελτία</span>':'')+(r.wn?' <span class="muted">⚠️ '+esc(r.wn)+'</span>':'')+'</div></div>'+
               '<div class="chkp">'+face(r.p)+' <b>'+pc(r.p)+'</b>'+(r.pq?'<div class="muted">αγορά '+pc(r.pq)+'</div>':'')+'</div><button type="button" data-rm="'+i+'" aria-label="Αφαίρεση">✕</button></div>';
      }).join('');
      var odds=allo?o:null, plo=1, phi=1, bb=false;
      Object.keys(grpd).forEach(function(k){var a=grpd[k]; if(a.length>1){bb=true; var sum=a.reduce(function(x,y){return x+y;},0); plo*=Math.max(0,sum-(a.length-1)); phi*=Math.min.apply(null,a);} else {plo*=a[0]; phi*=a[0];}});
      sum.innerHTML='<div class="tiles"><div class="tile"><div class="k">Πιθανότητα να περάσουν ΟΛΑ</div><div class="v">'+(p>=0.1?pc(p):(p*100).toFixed(1)+'%')+'</div><div class="muted">1 στις '+Math.max(1,Math.round(1/p))+'</div></div>'+
        (odds?'<div class="tile"><div class="k">Συνολική απόδοση</div><div class="v">'+odds.toFixed(2)+'</div></div>':'<div class="tile"><div class="k">Απόδοση</div><div class="v">—</div><div class="muted">λείπει τιμή σε κάποιο σκέλος</div></div>')+
        '</div><p class="muted">Γινόμενο των πιθανοτήτων του bot (χωρίς διόρθωση συσχέτισης).'+(bb?' <b>Έχεις δύο ή περισσότερες επιλογές στον ίδιο αγώνα (Bet Builder):</b> είναι συσχετισμένες, οπότε η πιθανότητα να περάσουν όλες είναι ανάμεσα σε '+pc(plo)+' και '+pc(phi)+'.':'')+' 🟢 ≥75% · 🟡 62–75% · 🔴 κάτω από 62%.</p>'+
        (warn.length?'<p>⚠️ Προσοχή σε: '+warn.slice(0,4).map(esc).join(' · ')+'</p>':'');
    }
    var f=q.trim().toLowerCase(), list=rows;
    if(f){list=rows.filter(function(r){return (r.h+' '+r.a+' '+(r.lg||'')+' '+(r.lb||'')).toLowerCase().indexOf(f)>=0;});}
    var shown=list.slice(0,60);
    res.innerHTML=shown.map(function(r,i){return '<div class="chkrow"><div><b>'+esc(r.h)+' – '+esc(r.a)+'</b><div class="muted">'+hh(r.ko)+' · '+esc(r.lg||'')+'</div><div>'+esc(r.lb)+(r.o?' @'+r.o.toFixed(2):(r.fo?' · παίξ\' το αν ≥ '+r.fo.toFixed(2):''))+'</div></div>'+
      '<div class="chkp">'+face(r.p)+' <b>'+pc(r.p)+'</b></div><button type="button" data-add="'+rows.indexOf(r)+'" aria-label="Προσθήκη">＋</button></div>';}).join('')||'<p class="muted">Δεν βρέθηκε αγώνας.</p>';
    if(list.length>shown.length)res.innerHTML+='<p class="muted">Δείχνω τους πρώτους '+shown.length+' από '+list.length+'· γράψε περισσότερα γράμματα.</p>';
  }
  root.addEventListener('click',function(e){
    var a=e.target.closest('[data-add]'), r=e.target.closest('[data-rm]'), c=e.target.closest('[data-clear]');
    if(a){var x=rows[+a.getAttribute('data-add')]; if(x&&!mine.some(function(m){return rid(m)===rid(x);})){mine.push(x);save();render();}}
    if(r){mine.splice(+r.getAttribute('data-rm'),1);save();render();}
    if(c){mine=[];save();render();}
  });
  function renderVal(){var el=document.getElementById('chk-val'); if(!el)return; var now=Date.now(), OKM=['1X2','OU','BTTS','ML','SPREAD','TOTAL'];
    var v=rows.filter(function(r){var d=new Date(r.ko)-now; return r.sh&&r.o&&r.pq&&!r.st&&d>0&&d<6*3600*1000&&r.pq>=0.2&&r.pq<=0.9&&r.o<=6&&OKM.indexOf(r.mk)>=0&&(r.pq*r.o-1)>=0.03;});
    v.sort(function(a,b){return (b.pq*b.o)-(a.pq*a.o);}); v=v.slice(0,8);
    el.innerHTML=v.length?v.map(function(r){return '<div class="chkrow"><div><b>'+esc(r.h)+' – '+esc(r.a)+'</b><div class="muted">'+hh(r.ko)+' · '+esc(r.lg||'')+'</div><div>'+esc(r.lb)+' @'+r.o.toFixed(2)+' <span class="muted">(+'+Math.round((r.pq*r.o-1)*100)+'% πάνω από την αγορά)</span></div></div><div class="chkp">'+face(r.p)+' <b>'+pc(r.p)+'</b></div><button type="button" data-add="'+rows.indexOf(r)+'" aria-label="Προσθήκη">＋</button></div>';}).join(''):'<p class="muted">Τώρα δεν υπάρχει καμία ευκαιρία.</p>';}
  window.__chkRows=function(){return rows;};
  window.__chkAdd=function(x){ if(mine.some(function(m){return rid(m)===rid(x);}))return false; mine.push(x); save(); render(); return true; };
  document.getElementById('chk-q').addEventListener('input',function(e){q=e.target.value;render();});
  fetch('candidates.json',{cache:'no-store'}).then(function(r){return r.json();}).then(function(j){
    rows=j.rows||[]; document.getElementById('chk-gen').textContent=rows.length+' επιλογές · ενημερώθηκε '+new Date(j.generated).toLocaleString('el-GR',{hour:'2-digit',minute:'2-digit',day:'2-digit',month:'2-digit'});
    try{var ids=JSON.parse(localStorage.getItem(KEY)||'[]'); mine=ids.map(function(id){return rows.filter(function(r){return rid(r)===id;})[0];}).filter(Boolean);}catch(e){}
    render(); renderVal();
  }).catch(function(){document.getElementById('chk-gen').textContent='Δεν φορτώθηκαν τα δεδομένα (άνοιξε τη σελίδα από το site, όχι από αρχείο).';});
})();
"""

SHOT_JS = r"""
(function(){
  var root=document.getElementById('chk'); if(!root) return;
  var inp=document.getElementById('shot-in'), st=document.getElementById('shot-st'), out=document.getElementById('shot-out');
  if(!inp) return;
  var esc=function(t){return String(t==null?'':t).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});};
  var norm=function(t){return String(t||'').normalize('NFD').replace(/[̀-ͯ]/g,'').toLowerCase().replace(/[^a-z0-9α-ωͰ-Ͽ ]+/g,' ').replace(/\s+/g,' ').trim();};
  function lev(a,b){var m=a.length,n=b.length; if(!m)return n; if(!n)return m; var d=[],i,j; for(i=0;i<=m;i++){d[i]=[i];} for(j=1;j<=n;j++){d[0][j]=j;}
    for(i=1;i<=m;i++)for(j=1;j<=n;j++){d[i][j]=Math.min(d[i-1][j]+1,d[i][j-1]+1,d[i-1][j-1]+(a[i-1]===b[j-1]?0:1));} return d[m][n];}
  function sim(a,b){var L=Math.max(a.length,b.length); return L?1-lev(a,b)/L:0;}
  var STOP={fc:1,cf:1,sc:1,ac:1,as:1,afc:1,real:0,club:0,city:0,united:0,de:1,la:1,el:1,sk:1,fk:1,sv:1,vfl:1,vfb:1,tsg:1,rc:1,cd:1,ud:1,sd:1,us:1,ss:1,bk:1,if:1,ik:1};
  // τι ποσοστό των «ουσιωδών» λέξεων μιας ομάδας εμφανίζεται (θολά) μέσα στο κείμενο της γραμμής
  function teamScore(team,text){var toks=norm(team).split(' ').filter(function(t){return t.length>=3&&!STOP[t];}); if(!toks.length)toks=norm(team).split(' ').filter(Boolean); if(!toks.length)return 0;
    var words=text.split(' '),hit=0; toks.forEach(function(t){var best=0; for(var i=0;i<words.length;i++){var w=words[i]; if(w.length<2)continue; var s=w===t?1:(w.indexOf(t)>=0||t.indexOf(w)>=0)&&Math.min(w.length,t.length)>=4?0.9:sim(t,w); if(s>best)best=s;} if(best>=0.78)hit+=best;}); return hit/toks.length;}
  function oddsOf(t){var m=String(t).match(/(?:^|[^\d.,])(\d{1,3}[.,]\d{2})(?![\d])/g)||[]; return m.map(function(x){return parseFloat(x.replace(/[^\d.,]/g,'').replace(',','.'));}).filter(function(v){return v>=1.01&&v<=1000;});}
  function parseSel(t){var n=norm(t),r={};
    var ou=n.match(/(over|under|ανω|κατω|υπερ|ovr|und)\D{0,8}(\d{1,3})[ .,]?(\d)?/); if(ou){var line=parseFloat(ou[2]+(ou[3]!=null&&ou[3]!==''?'.'+ou[3]:'')); r.ou=/^(over|ανω|υπερ|ovr)/.test(ou[1])?'O':'U'; r.line=line;}
    if(/goal ?goal|\bgg\b|btts|και οι δυο|both teams/.test(n)){r.btts=/no goal|\bng\b|οχι|\bno\b/.test(n)?'N':'Y';}
    if(/κορνερ|corner/.test(n))r.mk='C'; else if(/καρτ|card|booking/.test(n))r.mk='K'; else if(/πλαγι|throw/.test(n))r.mk='T';
    return r;}
  function scoreCand(c,s,txt,homeOcc,awayOcc){var sc=0,lb=norm(c.lb);
    var isOU=/over|under/.test(lb), cl=lb.match(/(\d+[.,]?\d*)/), cline=cl?parseFloat(cl[1].replace(',','.')):null, dir=/^over|\bover\b/.test(lb)?'O':'U';
    var isC=/κορνερ/.test(lb), isK=/καρτ/.test(lb), isT=/πλαγι/.test(lb);
    if(s.ou){ if(isOU){ if(dir===s.ou)sc+=3; else sc-=4; if(cline!=null&&s.line!=null&&Math.abs(cline-s.line)<0.01)sc+=5; else sc-=2;
        var want=s.mk==='C'?isC:s.mk==='K'?isK:s.mk==='T'?isT:(!isC&&!isK&&!isT); if(want)sc+=3; else sc-=5; } else sc-=3; }
    if(s.btts){ if(c.mk==='BTTS'||/goal goal|goal-goal/.test(lb)){sc+=6; if((s.btts==='N')===/no goal/.test(lb))sc+=1;} else sc-=2; }
    if(!s.ou&&!s.btts){ // αποτέλεσμα
      if(/^1 |^2 |^x /.test(lb)||/νικη|ισοπαλια|διπλη/.test(lb)){ var side=null; if(/(^|\s)1(\s|$)/.test(txt)||homeOcc)side='1'; if(awayOcc&&!homeOcc)side='2'; if(/(^|\s)2(\s|$)/.test(txt)&&!side)side='2'; if(/(^|\s)x(\s|$)/.test(txt)&&!side)side='X';
        if(side&&lb.charAt(0).toLowerCase()===side.toLowerCase())sc+=4; else if(side)sc-=2; else sc+=0.5; } else sc-=1; }
    if(c.o&&txt){var os=oddsOf(txt); if(os.length&&Math.abs(os[0]-c.o)/c.o<0.08)sc+=1;}
    return sc;}
  window.__shotParse=function(lines,rows){
    var byMatch={}; rows.forEach(function(r){(byMatch[r.id]=byMatch[r.id]||{h:r.h,a:r.a,ko:r.ko,rows:[]}).rows.push(r);});
    var L=lines.map(function(t){return norm(t);}), found=[], used={};
    Object.keys(byMatch).forEach(function(id){var m=byMatch[id],best=null;
      for(var i=0;i<L.length;i++){ if(!L[i])continue; var h=teamScore(m.h,L[i]),a=teamScore(m.a,L[i]); var sc=Math.min(h,a)>=0.5?h+a:0, at=i;
        if(sc<1.2&&L[i+1]){var win=L[i]+' '+L[i+1]; h=teamScore(m.h,win); a=teamScore(m.a,win); sc=Math.min(h,a)>=0.5?h+a-0.2:0; at=i+1;}   // ονόματα σπασμένα σε 2 γραμμές
        if(h>=0.99&&a>=0.5)sc+=0.3; if(a>=0.99&&h>=0.5)sc+=0.3; if(sc>=1.2&&(!best||sc>best.sc))best={sc:sc,i:at};}
      if(best)found.push({id:id,m:m,i:best.i,sc:best.sc});});
    found.sort(function(x,y){return x.i-y.i;});
    // αφαίρεση διπλοτύπων της ίδιας γραμμής: κρατάμε το καλύτερο
    var res=[],lastI=-9; found.forEach(function(f,k){var next=found[k+1]; var end=Math.min(f.i+4,next&&next.i>f.i?next.i:f.i+4,L.length);
      var win=lines.slice(f.i,end).join('\n'); var tail=lines.slice(f.i,end).map(norm).join(' ');
      // η γραμμή του αγώνα περιέχει τα ονόματα· για το «1/2» κοιτάμε και τις επόμενες γραμμές χωρίς τα ονόματα
      var after=lines.slice(f.i+1,end).map(norm).join(' ');
      var homeOcc=teamScore(f.m.h,after)>=0.6, awayOcc=teamScore(f.m.a,after)>=0.6;
      var s=parseSel(win); var os=oddsOf(win);
      var scored=f.m.rows.map(function(c){return {c:c,s:scoreCand(c,s,after||tail,homeOcc,awayOcc)};}).sort(function(x,y){return y.s-x.s;});
      res.push({id:f.id,m:f.m,text:win.replace(/\n/g,' · '),odds:os.length?os[0]:null,pick:scored[0]&&scored[0].s>=2?scored[0].c:null,opts:scored.slice(0,12).map(function(x){return x.c;}),conf:scored[0]?scored[0].s:0});});
    return res;};
  // ===== Μορφή Stoiximan: επιλογή (έντονα) + απόδοση στην κορυφή του μπλοκ, γραμμή αγοράς, μετά οι δύο ομάδες (ΕΛΛΗΝΙΚΑ) και ημερομηνία =====
  var GR={'α':'a','β':'v','γ':'g','δ':'d','ε':'e','ζ':'z','η':'i','θ':'t','ι':'i','κ':'k','λ':'l','μ':'m','ν':'n','ξ':'ks','ο':'o','π':'p','ρ':'r','σ':'s','ς':'s','τ':'t','υ':'i','φ':'f','χ':'k','ψ':'ps','ω':'o'};
  function skel(s){ s=String(s||'').replace(/µ/g,'μ').normalize('NFD').replace(/[̀-ͯ]/g,'').toLowerCase();
    s=s.replace(/μπ/g,'b').replace(/ντ/g,'d').replace(/γκ/g,'g').replace(/γγ/g,'ng').replace(/τσ/g,'ts').replace(/τζ/g,'j').replace(/ου/g,'u').replace(/αυ/g,'af').replace(/ευ/g,'ef');
    s=s.replace(/[α-ω]/g,function(c){return GR[c]||'';});
    s=s.replace(/sch/g,'sk').replace(/ph/g,'f').replace(/th/g,'t').replace(/ch/g,'k').replace(/ck/g,'k').replace(/qu/g,'k').replace(/x/g,'ks').replace(/w/g,'v').replace(/c(?=[eiy])/g,'s').replace(/c/g,'k').replace(/y/g,'i');
    s=s.replace(/[^a-z ]+/g,' ').replace(/h/g,'');
    return s.split(' ').filter(Boolean).map(function(w){var k=w.replace(/[aeiou]/g,'').replace(/[bpvf]/g,'p').replace(/[dt]/g,'t').replace(/[gk]/g,'k').replace(/[sz]/g,'s').replace(/(.)\1+/g,'$1'); return k;}).filter(function(w){return w.length>0;});}
  var LSTOP={sk:1,fk:1,if:1,fc:1,cf:1,ac:1,sc:1,afc:1,bk:1,sv:1,vfl:1,vfb:1,tsg:1,rc:1,cd:1,ud:1,us:1,ss:1,la:1,de:1,el:1};
  function nameSim(gr,lat){ var g=skel(gr); var l=skel(lat); if(!g.length||!l.length)return 0; var tot=0,wt=0;
    g.forEach(function(w){var best=0; l.forEach(function(x){var s=sim(w,x); if(w.length>=3&&x.length>=3&&(w.indexOf(x)>=0||x.indexOf(w)>=0))s=Math.max(s,0.85); if(s>best)best=s;}); var len=Math.max(1,w.length); tot+=best*len; wt+=len;}); return wt?tot/wt:0;}
  function athens(ko){var p=new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/Athens',hour12:false,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'}).formatToParts(new Date(ko)),o={}; p.forEach(function(x){o[x.type]=x.value;}); return {d:+o.day,mo:+o.month,y:+o.year,h:(+o.hour)%24,mi:+o.minute};}
  var MK=[['1x2',/τελικο αποτελεσμα/],['ou',/γκολ over|γκολ ανω|σκορ over|goals over/],['corn',/κορνερ/],['card',/καρτ/],['ml',/νικητης|ποιος θα κερδισει/],['dc',/διπλη ευκαιρια/],['btts',/και οι δυο|goal goal|btts/],['ou?',/over ?\/? ?under|ανω ?\/? ?κατω/]];
  function mkOf(line){var n=norm(line); for(var i=0;i<MK.length;i++){if(MK[i][1].test(n))return MK[i][0];} return null;}
  var DATE=/(?:(\d{1,2})\s*)?[\/.]\s*(\d{1,2})\s*[\/.]\s*(\d{4})\D{0,3}(\d{1,2})\s*[:.]\s*(\d{2})/;
  function cleanTitle(t){var x=String(t||'').replace(/(\d{1,3}[.,]\d{2})\s*$/,'').replace(/[✓✔☑⚽●○•®©@&\]\[()|]+/g,' ').replace(/\s+/g,' ').trim().split(' ').filter(Boolean);
    var keep=function(w){return w.length>1||/^[0-9xXχΧ]$/.test(w);}; while(x.length>1&&!keep(x[0]))x.shift(); while(x.length>1&&!keep(x[x.length-1]))x.pop(); return x.join(' ');}
  window.__stxBlocks=function(lines){
    var T=[]; for(var i=0;i<lines.length;i++){var ln=lines[i],nx=lines[i+1]||''; var hasOdds=/(\d{1,3}[.,]\d{2})\s*$/.test(ln.trim());
      if(hasOdds&&/bet ?builder/i.test(ln))T.push({i:i,bb:true}); else if(hasOdds&&mkOf(nx)&&!/bet ?builder/i.test(nx))T.push({i:i,bb:false});}
    var stop=lines.length; for(i=0;i<lines.length;i++){if(/^(στοιχημα|για επιστροφη|cash ?out)/.test(norm(lines[i]))&&i>(T.length?T[0].i:0)){stop=i;break;}}
    return T.map(function(t,k){var end=k+1<T.length?T[k+1].i:stop, seg=lines.slice(t.i,end), title=seg[0], odds=oddsOf(title); odds=odds.length?odds[odds.length-1]:null;
      var rest=seg.slice(1), mk=null, subs=[];
      if(!t.bb){mk=mkOf(rest[0]); rest=rest.slice(1);}
      var date=null, teams=[], txt=rest.join(' ');
      var dm=txt.match(DATE); if(dm)date={d:dm[1]?+dm[1]:null,mo:+dm[2],y:+dm[3],h:+dm[4],mi:+dm[5]};
      var cleaned=[], cidx=[]; rest.forEach(function(l,ix){ var x=l.replace(DATE,' ').replace(/\b\d{1,3}['’′]?\s*$/,' ').replace(/[⚡ϟ»«>^v]+/g,' ').replace(/\s+/g,' ').trim(); if(/[a-zα-ωά-ώ]{3,}/i.test(x)){cleaned.push(x);cidx.push(ix);}});
      teams=cleaned.slice(0,2);
      if(t.bb){ // Bet Builder: μετά τις 2 ομάδες έρχονται ζευγάρια (επιλογή, αγορά)· οι επιλογές μπορεί να είναι μικρές («12»)
        var tail=rest.slice((cidx[1]!=null?cidx[1]:1)+1).filter(function(l){return !DATE.test(l)&&/[a-zα-ωά-ώ0-9]/i.test(l);}).map(function(l){return l.trim();});
        for(var j=1;j<tail.length;j++){ var m2=mkOf(tail[j]); if(m2&&!mkOf(tail[j-1])){subs.push({sel:cleanTitle(tail[j-1]),mk:m2});} } }
      return {title:cleanTitle(title),odds:odds,mk:mk,bb:t.bb,teams:teams,date:date,subs:subs,raw:seg.join(' | ')};});
  };
  window.__stxMatch=function(b,rows){
    var byMatch={}; rows.forEach(function(r){(byMatch[r.id]=byMatch[r.id]||{h:r.h,a:r.a,ko:r.ko,rows:[]}).rows.push(r);});
    if(b.teams.length<2)return null;
    function run(useTime,needSim){var best=null;
      Object.keys(byMatch).forEach(function(id){var m=byMatch[id],a=athens(m.ko);
        if(b.date){ if(b.date.d!=null&&a.d!==b.date.d)return; if(a.mo!==b.date.mo)return; if(useTime&&Math.abs((a.h*60+a.mi)-(b.date.h*60+b.date.mi))>20)return; }
        var s1=(nameSim(b.teams[0],m.h)+nameSim(b.teams[1],m.a))/2, s2=(nameSim(b.teams[0],m.a)+nameSim(b.teams[1],m.h))/2, s=Math.max(s1,s2);
        if(!best||s>best.s)best={s:s,m:m,id:id,swap:s2>s1};});
      return best&&best.s>=needSim?best:null;}
    if(b.date)return run(true,0.42)||run(false,0.55);      // η ώρα μπορεί να διαβαστεί λάθος (π.χ. 15:30 αντί 19:30)
    return run(false,0.7);};
  function pickFor(b,sel,mk,mm){ var rows=mm.m.rows, side=null, t=norm(sel);
    function ouPick(kind){var low=String(sel).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,''), n=low.match(/(over|under|ανω|κατω)\D{0,4}(\d{1,3}(?:[.,]\d)?)/), dir,line;
      if(n){dir=/^(over|ανω)/.test(n[1])?'over':'under'; line=parseFloat(n[2].replace(',','.'));}
      else{ var num=low.match(/(\d{1,2}[.,]\d)/), wd=(low.match(/[a-zα-ω]{2,}/)||[''])[0]; if(!num||!wd)return null;      // το OCR κατέστρεψε τη λέξη (π.χ. «Ονε: 1.5»): πλησιέστερο στο over/under
        var lat=wd.replace(/[α-ω]/g,function(c){return GR[c]||'';}); dir=lev(lat,'over')<=lev(lat,'under')?'over':'under'; line=parseFloat(num[1].replace(',','.')); }
      if(line===Math.floor(line))line=line+0.5;      // το OCR συχνά χάνει την υποδιαστολή («over1s» = Over 1.5)
      var cands=rows.filter(function(c){var lb=norm(c.lb); var isC=/κορνερ/.test(lb),isK=/καρτ/.test(lb),isT=/πλαγι/.test(lb); var m=String(c.lb).toLowerCase().match(/(over|under)\s+(\d+(?:[.,]\d)?)/); if(!m||m[1]!==dir||Math.abs(parseFloat(m[2].replace(',','.'))-line)>0.01)return false;
        if(kind==='corn')return isC; if(kind==='card')return isK; if(kind==='goal')return !isC&&!isK&&!isT; return true;});
      if(kind==='any'){ // το OCR δεν διάβασε τη λέξη της αγοράς: γκολ αν η γραμμή ≤5.5, αλλιώς κόρνερ
        var pref=line<=5.5?cands.filter(function(c){return !/κορνερ|καρτ|πλαγι/.test(norm(c.lb));}):cands.filter(function(c){return /κορνερ/.test(norm(c.lb));}); return pref[0]||cands[0]||null; }
      return cands[0]||null;}
    if(mk==='ou')return ouPick('goal'); if(mk==='corn')return ouPick('corn'); if(mk==='card')return ouPick('card'); if(mk==='ou?')return ouPick('any');
    if(mk==='btts'){var yes=!/οχι|\bno\b/.test(t); return rows.filter(function(c){var lb=norm(c.lb); return /goal goal/.test(lb)&&(yes?!/no goal/.test(lb):/no goal/.test(lb));})[0]||null;}
    if(mk==='dc'){var s=t.replace(/\s+/g,'').replace(/χ/g,'x'); return rows.filter(function(c){var lb=norm(c.lb).replace(/\s+/g,'').replace(/χ/g,'x'); return /διπλη/.test(lb)&&lb.indexOf(s)===0;})[0]||null;}
    if(mk==='1x2'||mk==='ml'){ var cs=b.teams.map(cleanTitle), i0=nameSim(sel,cs[0]), i1=nameSim(sel,cs[1]); var idx=i0>=i1?0:1; var homeIdx=mm.swap?1:0;
      if(/ισοπαλια|^x$/.test(t))side='X'; else side=(idx===homeIdx)?'1':'2';
      if(mk==='1x2'){ return rows.filter(function(c){return /^(1|2|x) /i.test(String(c.lb))&&String(c.lb).charAt(0).toUpperCase()===side;})[0]||null; }
      var nm=side==='1'?mm.m.h:mm.m.a; var w=norm(nm).split(' ')[0]; return rows.filter(function(c){var lb=norm(c.lb); return /νικη/.test(lb)&&lb.indexOf(w)>=0;})[0]||null; }
    return null;}
  window.__stxParse=function(lines,rows){
    var blocks=window.__stxBlocks(lines), res=[];
    blocks.forEach(function(b){ var mm=window.__stxMatch(b,rows);
      var legs=b.bb?b.subs:[{sel:b.title,mk:b.mk}];
      if(!mm){res.push({unmatched:true,teams:b.teams,title:b.title,odds:b.odds,date:b.date,bb:b.bb,raw:b.raw});return;}
      legs.forEach(function(l,k){var c=pickFor(b,l.sel,l.mk,mm); res.push({m:mm.m,id:mm.id,conf:mm.s,text:(l.sel||'')+' · '+(l.mk||'?')+' · '+b.teams.join(' – '),odds:b.bb?null:b.odds,bb:b.bb,sel:l.sel,mk:l.mk,pick:c,opts:mm.m.rows.slice().sort(function(x,y){return y.p-x.p;}).slice(0,20)});});
    });
    return {res:res,n:blocks.length};};
  var tess=null;
  function loadTess(cb){ if(window.Tesseract)return cb(); if(tess){tess.push(cb);return;} tess=[cb]; var s=document.createElement('script'); s.src='https://cdn.jsdelivr.net/npm/tesseract.js@5.1.1/dist/tesseract.min.js'; s.onload=function(){tess.forEach(function(f){f();});}; s.onerror=function(){st.textContent='Δεν φορτώθηκε το εργαλείο ανάγνωσης εικόνας (έλεγξε το internet).';}; document.head.appendChild(s);}
  function prep(file,cb){var url=URL.createObjectURL(file),img=new Image(); img.onload=function(){var W=Math.min(1800,Math.max(img.width,1100)),sc=W/img.width,c=document.createElement('canvas'); c.width=W; c.height=Math.round(img.height*sc); var g=c.getContext('2d'); g.drawImage(img,0,0,c.width,c.height);
      var d=g.getImageData(0,0,c.width,c.height),px=d.data,hist=new Array(256).fill(0),n=0,i;
      for(i=0;i<px.length;i+=16){hist[Math.round(px[i]*0.3+px[i+1]*0.59+px[i+2]*0.11)]++;n++;}
      var acc=0,bg=128; for(i=0;i<256;i++){acc+=hist[i]; if(acc>=n/2){bg=i;break;}}      // φόντο = διάμεσος φωτεινότητας (η οθόνη είναι κυρίως φόντο)
      for(i=0;i<px.length;i+=4){var v=px[i]*0.3+px[i+1]*0.59+px[i+2]*0.11; v=255-Math.min(255,Math.abs(v-bg)*3.2); px[i]=px[i+1]=px[i+2]=v;} g.putImageData(d,0,0); URL.revokeObjectURL(url); cb(c);}; img.onerror=function(){st.textContent='Δεν άνοιξε η εικόνα.';}; img.src=url;}
  function show(res,ocrText){
    window.__shotRes=res;
    if(!res.length){out.innerHTML='<p>Δεν αναγνώρισα αγώνες. Δοκίμασε πιο καθαρό screenshot (μόνο το δελτίο, χωρίς τίποτα από πάνω) ή πρόσθεσε χειροκίνητα από κάτω.</p>';return;}
    out.innerHTML='<p class="muted">Αναγνώρισα '+res.length+' γραμμές. Έλεγξε την επιλογή κάθε γραμμής (μπορεί να χρειαστεί διόρθωση) και πάτα «Προσθήκη».</p>'+res.map(function(r,i){
      if(r.unmatched)return '<div class="chkrow"><div><b>❓ '+esc(r.teams.join(' – ')||r.title)+'</b><div class="muted">'+esc(r.title)+(r.odds?' @'+r.odds.toFixed(2):'')+' — δεν βρήκα αυτόν τον αγώνα στη λίστα του bot (έχει ήδη ξεκινήσει, είναι άλλη διοργάνωση ή δεν τον καλύπτω).</div></div></div>';
      var opt=r.opts.map(function(c,j){return '<option value="'+j+'"'+(r.pick===c?' selected':'')+'>'+esc(c.lb)+(c.o?' @'+c.o.toFixed(2):'')+' — '+Math.round(c.p*100)+'%</option>';}).join('');
      return '<div class="chkrow" style="align-items:flex-start"><div style="flex:1"><b>'+esc(r.m.h)+' – '+esc(r.m.a)+'</b><div class="muted">διάβασα: '+esc(r.text.slice(0,90))+(r.odds?' · απόδοση '+r.odds.toFixed(2):'')+(r.bb?' · Bet Builder':'')+(r.m.rows[0]&&r.m.rows[0].st?' · ⏱ ο αγώνας έχει ήδη ξεκινήσει (πιθανότητα όπως ήταν πριν την έναρξη)':'')+'</div>'+
        '<select data-sel="'+i+'" style="width:100%;margin-top:6px;padding:8px;border-radius:10px;border:1px solid var(--border);background:var(--surface);color:var(--ink)">'+(r.pick?'':'<option value="-1" selected>— διάλεξε επιλογή —</option>')+opt+'</select></div></div>';}).join('')+
      '<p><button type="button" id="shot-add" style="padding:10px 14px;border-radius:12px;border:1px solid var(--border);background:var(--ink);color:var(--plane)">Προσθήκη στο δελτίο μου</button></p>';
    document.getElementById('shot-add').onclick=function(){var sels=out.querySelectorAll('select[data-sel]'),added=0; Array.prototype.forEach.call(sels,function(s){var i=+s.getAttribute('data-sel'),j=+s.value; if(j<0)return; var c=window.__shotRes[i].opts[j]; if(c&&window.__chkAdd(c))added++;}); st.textContent='Προστέθηκαν '+added+' σκέλη στο «Το δελτίο μου» πάνω.'; window.scrollTo({top:root.offsetTop,behavior:'smooth'});};
  }
  inp.addEventListener('change',function(){var f=inp.files&&inp.files[0]; if(!f)return; out.innerHTML=''; st.textContent='Φορτώνω το εργαλείο ανάγνωσης…';
    var rows=window.__chkRows&&window.__chkRows(); if(!rows||!rows.length){st.textContent='Δεν έχουν φορτωθεί ακόμα οι σημερινές επιλογές. Περίμενε λίγο και ξαναδοκίμασε.';return;}
    loadTess(function(){prep(f,function(canvas){st.textContent='Διαβάζω το screenshot… (10–40 δευτερόλεπτα, την πρώτη φορά κατεβαίνουν τα δεδομένα γλώσσας)';
      Tesseract.recognize(canvas,'ell+eng',{langPath:'tessdata',gzip:true,logger:function(m){if(m.status==='recognizing text')st.textContent='Διαβάζω το screenshot… '+Math.round((m.progress||0)*100)+'%';}}).then(function(r){
        var lines=(r.data.lines||[]).map(function(l){return l.text.trim();}).filter(Boolean);
        if(!lines.length)lines=String(r.data.text||'').split('\n').filter(Boolean);
        window.__shotLines=lines; st.textContent='Έτοιμο.'; window.__shotDbg=function(){var d=document.getElementById('shot-dbg'); if(!d){d=document.createElement('details'); d.id='shot-dbg'; out.parentNode.insertBefore(d,out.nextSibling);} d.innerHTML='<summary class="muted">Τι διάβασε η εφαρμογή από την εικόνα</summary><pre style="white-space:pre-wrap;font-size:12px">'+esc(lines.join('\n'))+'</pre>';}; window.__shotDbg();
        var sx=window.__stxParse(lines,rows);
        if(sx.n>=2){show(sx.res,r.data.text);} else {show(window.__shotParse(lines,rows),r.data.text);}
      }).catch(function(e){st.textContent='Αποτυχία ανάγνωσης: '+e;});});});
  });
})();

"""

CHECK_CSS = """<style>
.chkrow{display:flex;gap:10px;align-items:center;justify-content:space-between;padding:10px 0;border-top:1px solid var(--border)}
.chkrow:first-child{border-top:0}.chkp{text-align:right;min-width:62px;white-space:nowrap}
.chkrow button{border:1px solid var(--border);background:var(--surface);color:var(--ink);border-radius:10px;min-width:40px;min-height:40px;font-size:18px;cursor:pointer}
#chk-q{width:100%;padding:12px;border-radius:12px;border:1px solid var(--border);background:var(--surface);color:var(--ink);font-size:16px;box-sizing:border-box}
</style>"""


CAT_DESC = {
    "morning": "Τα πιο σίγουρα σκέλη (≥75%, με Pinnacle) αγώνων που ξεκινούν 10:00–17:00, όσο μεγαλύτερη απόδοση γίνεται (2,0–6,0). Αν δεν υπάρχουν, δεν βγαίνει.",
    "recommended": "Το βασικό μας δελτίο: 2–3 σκέλη με υψηλή πιθανότητα και απόδοση περίπου 1,9–2,2 (στο «Χαμηλή πιθανότητα» μεγαλύτερη απόδοση με πιο χαλαρά όρια).",
    "safe": "Το πιο συντηρητικό δελτίο: τα πιο πιθανά σκέλη της ημέρας με χαμηλές αποδόσεις, απόδοση περίπου 1,9–2,3.",
    "overs": "Μόνο Over/Under γκολ, πολλά σκέλη, απόδοση περίπου 8–25. Λαχείο: χαμηλή πιθανότητα, ποντάρισμα 1€.",
    "btts": "Μόνο «Goal-Goal» (και οι δύο σκοράρουν), απόδοση περίπου 3–9.",
    "x10": "Δελτίο με απόδοση περίπου 10, από τους πιο δυνατούς αγώνες της ημέρας. Λαχείο, ποντάρισμα 1€.",
    "x30": "Δελτίο με απόδοση περίπου 30. Λαχείο, ποντάρισμα 1€.",
    "x100": "Δελτίο με απόδοση περίπου 100. Λαχείο, ποντάρισμα 1€.",
    "top2": "Τα 2 πιο δυνατά παιχνίδια της ημέρας: ακριβώς 2 σκέλη με πιθανότητα ≥70% το καθένα, απόδοση 1,5–2,2. Παρακολουθείται ως εικονικό ταμείο (paper)· μικρό δείγμα, όχι εγγύηση.",
    "best": "Από όλους τους αγώνες της ημέρας, ΜΟΝΟ τα πιο δυνατά σκέλη (πιθανότητα ≥75%, καλή τιμή), ένα ανά αγώνα, χωρίς στόχο απόδοσης: όσα δυνατά υπάρχουν, τόσα μπαίνουν. Όσο περισσότερα σκέλη, τόσο μικρότερη η πιθανότητα να βγει ολόκληρο. Λαχείο, 1€, μόνο paper.",
    "duo": "ΜΟΝΟ 2 αγώνες, συνολική απόδοση 5–10. Η πιο πιθανή τέτοια δυάδα, αλλά περίπου 15–20% πιθανότητα (όχι «σίγουρη»). Ποντάρισμα 1€, μόνο paper.",
    "corners": "Κόρνερ Over/Under (χωρίς απόδοση πρακτορείου: δίνει την ελάχιστη απόδοση που αξίζει).",
    "cards": "Κάρτες Over/Under (πόντοι κράτησης, χωρίς απόδοση πρακτορείου).",
    "throw_ins": "Πλάγια Over/Under (χωρίς απόδοση πρακτορείου).",
    "players": "Σκέλη παικτών (σουτ, φάουλ κ.λπ.), μόνο με επίσημη ενδεκάδα.",
    "nba_pts": "Πόντοι παικτών NBA (πειραματικό).",
    "combo": "Συνδυαστικό από διαφορετικές αγορές (κλειστό: μόνο σκιώδες).",
}


def _cat_story(tid, cfg, paper, st) -> str:
    """Για κάθε κατηγορία: τι κάνει, αποτελέσματα ανά επίπεδο (Υψηλή/Μέση/Χαμηλή) και «τι μάθαμε από τα λάθη»."""
    from .insights import grp
    from .paper import CAT_NAME, split_list_name
    from .stats import TAB_LIST
    cat = TAB_LIST.get(tid, tid)
    rows = {r["tier"]: r for r in (paper or {}).get("rows", []) if r["cat"] == cat}
    need = int(((paper or {}).get("need")) or 30)
    tn = {"strong": "Υψηλή πιθανότητα", "balanced": "Μέση πιθανότητα", "bold": "Χαμηλή πιθανότητα"}
    trs = ""
    for t in ("strong", "balanced", "bold"):
        r = rows.get(t)
        rule = E(tier_rule(cfg, t, cat) or "")
        if not r or not r["n"]:
            trs += f"<tr><td>{tn[t]}</td><td class='muted'>{rule}</td><td colspan='3' class='muted'>δεν έχει εκδοθεί ακόμα</td></tr>"
            continue
        hit = "—" if r["hit"] is None else f"{r['hit'] * 100:.0f}%"
        exp = "—" if not r.get("avg_p") else f"{r['avg_p'] * 100:.0f}%"
        pl = "—" if r.get("fair") else f"{r['profit']:+.1f}€"
        trs += (f"<tr><td><b>{tn[t]}</b></td><td class='muted'>{rule}</td><td>{r['settled']}/{need}<div class='bar2'><i style='width:{min(100, round(100 * r['settled'] / need))}%'></i></div></td>"
                f"<td>{r['won']}✅ {r['lost']}❌ {r['open']}⏳<div class='muted'>επιτυχία {hit} · αναμ. {exp}</div></td><td>{pl}</td></tr>")
    # λάθη: χαμένα δελτία αυτής της κατηγορίας (όλα τα επίπεδα), από τα πρόσφατα
    lost, grps, last = 0, defaultdict(int), []
    for sl in (st or {}).get("recent", []):
        ln = str(sl.get("list_name") or "")
        if split_list_name(ln)[1] != cat or sl.get("status") != "lost":
            continue
        lost += 1
        for l in sl["legs"]:
            if l.get("result") == "lost":
                grps[grp(l)] += 1
                if len(last) < 5:
                    last.append(f"{E(str(l.get('home', ''))[:16])} – {E(str(l.get('away', ''))[:16])}: <b>{E(str(l.get('label') or ''))}</b>")
    learn = ""
    if lost:
        top = sorted(grps.items(), key=lambda kv: -kv[1])[:3]
        learn = (f"<p style='margin:10px 0 4px'><b>Τι μάθαμε από τα λάθη</b> <span class='muted'>(τελευταία {lost} χαμένα δελτία αυτής της κατηγορίας)</span></p>"
                 "<ul style='margin:0 0 0 18px'><li>Σκέλη που τα έριξαν συχνότερα: " + ", ".join(f"{E(k)} ({v})" for k, v in top) + "</li>"
                 + "".join(f"<li class='muted'>{x}</li>" for x in last) + "</ul>")
    else:
        learn = "<p class='muted' style='margin:10px 0 0'>Δεν υπάρχουν ακόμα χαμένα δελτία αυτής της κατηγορίας στο πρόσφατο ιστορικό.</p>"
    return (f"<div class='card'><h3>{E(CAT_NAME.get(cat, cat))}: τι κάνει και πώς πάει</h3><p class='muted'>{E(CAT_DESC.get(tid, ''))}</p>"
            "<div class='tbl'><table><thead><tr><th>Επίπεδο</th><th>Κανόνας</th><th>Κριθέντα</th><th>Αποτέλεσμα</th><th>Κέρδος</th></tr></thead><tbody>"
            + trs + "</tbody></table></div>" + learn + "</div>")


def _check_html() -> str:
    """🔍 Έλεγχος δελτίου: ο χρήστης διαλέγει από ΟΛΕΣ τις σημερινές επιλογές του bot (candidates.json) και βλέπει την πιθανότητα κάθε σκέλους και του δελτίου."""
    return (CHECK_CSS + "<div class='card' id='chk'><h3>🔍 Έλεγχος δελτίου</h3><p class='muted'>Φτιάξε το δικό σου δελτίο από τους σημερινούς αγώνες και δες "
            "τι πιθανότητα δίνει το bot σε κάθε σκέλος και συνολικά.</p>"
            "<h4 style='margin:14px 0 6px'>📷 Βαθμολόγησε screenshot</h4><p class='muted'>Ανέβασε screenshot του δελτίου σου από το πρακτορείο. Διαβάζεται ΜΕΣΑ στη συσκευή σου (δεν στέλνεται πουθενά) και ταιριάζει τους αγώνες με όσα ξέρει το bot σήμερα. "
            "Δεν είναι τέλειο: έλεγξε τις επιλογές πριν τις προσθέσεις.</p><input id='shot-in' type='file' accept='image/*'><p class='muted' id='shot-st'></p><div id='shot-out'></div>"
            "<h4 style='margin:14px 0 6px'>Το δελτίο μου</h4><div id='chk-mine'></div><div id='chk-sum'></div>"
            "<p><button type='button' data-clear='1' style='border:1px solid var(--border);background:var(--surface);color:var(--ink);border-radius:10px;padding:8px 12px'>Καθαρισμός</button></p>"
            "<h4 style='margin:14px 0 6px'>💎 Ευκαιρίες τιμής τώρα <span class='muted'>(πείραμα)</span></h4><p class='muted'>Η τιμή του Stoiximan είναι ψηλότερη από κανονικά, για αγώνες που ξεκινούν τις επόμενες ώρες. Δεν είναι εγγύηση· μόνο ένδειξη.</p><div id='chk-val'></div>"
            "<h4 style='margin:14px 0 6px'>Αναζήτηση αγώνα</h4><input id='chk-q' type='search' placeholder='Γράψε ομάδα, λίγκα ή επιλογή (π.χ. Over, Arsenal)…' autocomplete='off'>"
            "<p class='muted' id='chk-gen' style='margin:6px 0'></p><div id='chk-res'></div>"
            "</div><script>" + CHECK_JS + "</script><script>" + SHOT_JS + "</script>")


CAL_JS = """
(function(){
  var el=document.getElementById('caldata'); if(!el) return;
  // Αποδόσεις που καταχωρεί ο χρήστης για δελτία χωρίς απόδοση πρακτορείου (μόνο σε αυτή τη συσκευή, localStorage). Στοίχημα 2€.
  window.BetbotOdds={
    load:function(){try{return JSON.parse(localStorage.getItem('betbot_odds')||'{}');}catch(e){return {};}},
    save:function(m){try{localStorage.setItem('betbot_odds',JSON.stringify(m));}catch(e){}},
    res:function(st,o){if(!o)return '';if(st==='won')return 'κέρδος +'+(2*(o-1)).toFixed(2)+'€';if(st==='lost')return 'ζημιά −2.00€';if(st==='void')return 'άκυρο';return 'σε εξέλιξη';},
    row:function(s){var v=this.load()[s.id]||'';return '<div class="oddsrow"><label>Η απόδοση που βρήκα: <input type="number" step="0.01" min="1" inputmode="decimal" class="oddsin" data-id="'+s.id+'" data-s="'+s.s+'" value="'+v+'" placeholder="π.χ. 1.85"></label> <b class="oddsres">'+this.res(s.s,v)+'</b> <span class="muted oddssync"></span></div>';},
    // Συγχρονισμός μεταξύ συσκευών: η απόδοση στέλνεται στο repo (workflow odds.yml → docs/odds_user.json) με κλειδί GitHub που αποθηκεύεται ΜΟΝΟ σε αυτό τον browser.
    msg:function(el,t){if(el)el.textContent=t;},
    push:function(id,v,el){var self=this,tk=null;try{tk=localStorage.getItem('betbot_gh');}catch(e){}
      if(tk===null){var k=window.prompt('Για να φαίνονται οι αποδόσεις σε ΟΛΕΣ τις συσκευές βάλε το κλειδί GitHub (fine-grained, μόνο το repo Betbot, Actions: Read and write). Αποθηκεύεται μόνο σε αυτή τη συσκευή. Άφησέ το κενό για να μένουν μόνο εδώ.');
        tk=(k||'').trim();try{localStorage.setItem('betbot_gh',tk);}catch(e){}}
      if(!tk){self.msg(el,'μόνο σε αυτή τη συσκευή');return;}
      self.msg(el,'αποστολή…');
      fetch('https://api.github.com/repos/olatalive2/Betbot/actions/workflows/odds.yml/dispatches',{method:'POST',headers:{'Authorization':'Bearer '+tk,'Accept':'application/vnd.github+json','Content-Type':'application/json'},body:JSON.stringify({ref:'main',inputs:{id:id,odds:v?String(v):''}})})
        .then(function(r){self.msg(el,r.status===204?'συγχρονίστηκε ✓ (στις άλλες συσκευές σε 1–2 λεπτά)':'δεν στάλθηκε ('+r.status+'): έλεγξε το κλειδί');})
        .catch(function(){self.msg(el,'δεν στάλθηκε (δίκτυο)');});},
    pull:function(){var self=this;fetch('odds_user.json?t='+Date.now()).then(function(r){return r.ok?r.json():{};}).then(function(rm){
      var m=self.load(),ch=false;Object.keys(rm||{}).forEach(function(k){if(m[k]===undefined){m[k]=rm[k];ch=true;}});
      if(ch)self.save(m);
      Array.prototype.forEach.call(document.querySelectorAll('.oddsin'),function(i){var v=m[i.dataset.id];if(v&&!i.value){i.value=v;var r=i.closest('.oddsrow').querySelector('.oddsres');if(r)r.textContent=self.res(i.dataset.s,v);}});
    }).catch(function(){});},
    sum:function(list){var m=this.load(),n=0,p=0;list.forEach(function(s){var o=m[s.id];if(!o)return;if(s.s==='won'){n++;p+=2*(o-1);}else if(s.s==='lost'){n++;p-=2;}});return n?('Με τις αποδόσεις που έβαλες: '+n+' δελτία · '+(p>=0?'κέρδος +':'ζημιά ')+p.toFixed(2)+'€ (2€ ανά δελτίο)'):'Βάλε την απόδοση που βρήκες στο πρακτορείο για να δεις κέρδος/ζημιά.';}
  };
  var el=document.getElementById('caldata');
  var D=JSON.parse(el.textContent), box=document.getElementById('cal'), out=document.getElementById('calday');
  var MN=['Ιανουάριος','Φεβρουάριος','Μάρτιος','Απρίλιος','Μάιος','Ιούνιος','Ιούλιος','Αύγουστος','Σεπτέμβριος','Οκτώβριος','Νοέμβριος','Δεκέμβριος'];
  var IC={won:'✅',lost:'❌',void:'↩️',open:'⏳'};
  var flt='all';   // φίλτρο ημέρας: all | won | lost | open
  var keys=Object.keys(D).sort(), last=keys.length?keys[keys.length-1]:null;
  var cur=last?new Date(last+'T12:00:00'):new Date(); cur.setDate(1);
  function esc(s){return String(s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]});}
  function pad(n){return (n<10?'0':'')+n;}
  function iso(y,m,d){return y+'-'+pad(m+1)+'-'+pad(d);}
  function cnt(k){var a=D[k]||[],r={w:0,l:0,o:0,v:0,n:a.length};a.forEach(function(s){if(s.s==='won')r.w++;else if(s.s==='lost')r.l++;else if(s.s==='void')r.v++;else r.o++;});return r;}
  function dayBadge(k){var c=cnt(k);
    return c.n?('<span class="cw">'+(c.w?c.w+'✅':'')+'</span><span class="cl">'+(c.l?c.l+'❌':'')+'</span>'+(c.o?'<span>'+c.o+'⏳</span>':'')):'';}
  function cls(k){var c=cnt(k);return c.w&&!c.l?' w':c.l&&!c.w?' l':(c.w&&c.l)?' m':'';}
  function draw(){
    var y=cur.getFullYear(),m=cur.getMonth(),n=new Date(y,m+1,0).getDate(),off=(new Date(y,m,1).getDay()+6)%7;
    var h='<div class="calh"><button id="cprev">‹</button><b>'+MN[m]+' '+y+'</b><button id="cnext">›</button></div><div class="calg">';
    ['Δ','Τ','Τ','Π','Π','Σ','Κ'].forEach(function(x){h+='<div class="cdw">'+x+'</div>';});
    for(var i=0;i<off;i++)h+='<div></div>';
    for(var d=1;d<=n;d++){var k=iso(y,m,d),has=D[k]?' has'+cls(k):'';h+='<button class="cd'+has+'" data-d="'+k+'"'+(D[k]?'':' disabled')+'><i>'+d+'</i>'+dayBadge(k)+'</button>';}
    var T={n:0,w:0,l:0,o:0,f:0,fw:0,fl:0};
    for(var d2=1;d2<=n;d2++){(D[iso(y,m,d2)]||[]).forEach(function(s){T.n++;if(s.f){T.f++;if(s.s==='won')T.fw++;else if(s.s==='lost')T.fl++;}if(s.s==='won')T.w++;else if(s.s==='lost')T.l++;else if(s.s!=='void')T.o++;});}
    h+='</div>';
    if(T.n)h+='<p class="muted" style="margin:10px 2px 0">Μήνας: <b>'+T.n+' δελτία</b> · '+T.w+' ✅ · '+T.l+' ❌'+(T.o?' · '+T.o+' σε εξέλιξη':'')+'<br>Εκ των οποίων '+(T.n-T.f)+' με απόδοση πρακτορείου και '+T.f+' χωρίς (κόρνερ/κάρτες/παίκτες: '+T.fw+' ✅ '+T.fl+' ❌).</p>';
    box.innerHTML=h;
    document.getElementById('cprev').onclick=function(){cur.setMonth(cur.getMonth()-1);draw();};
    document.getElementById('cnext').onclick=function(){cur.setMonth(cur.getMonth()+1);draw();};
    Array.prototype.forEach.call(box.querySelectorAll('.cd.has'),function(b){b.onclick=function(){show(b.getAttribute('data-d'));};});
  }
  // Ώρα έναρξης (πριν το ματς) και live σκορ/λεπτό (όσο παίζεται) μέσα στο ημερολόγιο· ο browser ρωτά το ESPN ΜΟΝΟ για αγώνες που παίζονται (BetbotLive).
  var DAYN=['Κυριακή','Δευτέρα','Τρίτη','Τετάρτη','Πέμπτη','Παρασκευή','Σάββατο'];
  function athDay(t){return new Date(t).toLocaleDateString('en-CA',{timeZone:'Europe/Athens'});}
  function whenTxt(iso){
    var t=Date.parse(iso); if(isNaN(t)) return '';
    var hh=new Date(t).toLocaleTimeString('el-GR',{timeZone:'Europe/Athens',hour:'2-digit',minute:'2-digit',hour12:false});
    var dk=athDay(t), tk=athDay(Date.now()), tm=athDay(Date.now()+864e5), p=dk.split('-');
    var wd=DAYN[new Date(p[0],p[1]-1,p[2]).getDay()], dm=p[2]+'/'+p[1];
    var lab=dk===tk?'Σήμερα':dk===tm?'Αύριο':wd+' '+dm;
    return (dk===tk||dk===tm?lab+' '+wd+' '+dm:lab)+' · '+hh;
  }
  function legWhen(l){
    var B=window.BetbotLive, st=null;
    if(B&&l.eid&&l.lg){var lg={eid:l.eid,lg:l.lg,sport:l.sp};try{st=B.trackable(lg)?B.cache[B.key(lg)]:null;}catch(e){st=null;}}
    var ko=Date.parse(l.ko), now=Date.now();
    var det=l.act||'';
    if(!det&&st&&st.state!=='pre'&&B&&['OU','TOTAL','CORNERS','CARDS','CORNERS_MORE'].indexOf(l.mk)>=0){
      try{det=B.judge({market:l.mk,sel:l.sel,line:l.ln,res:null,sc:null,ko:l.ko,sport:l.sp},st)[1]||'';}catch(e){det='';}}
    if(st&&st.state==='in')return {ic:'⚽',sc:st.hs+'-'+st.as,t:(st.clock||'παίζεται'),live:true,d:det};
    if(st&&st.state==='post')return {sc:st.hs+'-'+st.as,t:'ΤΕΛΟΣ',d:det};
    if(l.sc)return {sc:l.sc,t:'ΤΕΛΟΣ',d:det};
    if(!isNaN(ko)&&now<ko)return {ic:'⏳',sc:'',t:'🕒 '+whenTxt(l.ko)};
    if(!isNaN(ko)&&now<ko+150*60000)return {ic:'⚽',sc:'',t:'παίζεται · '+whenTxt(l.ko)};
    return {sc:'',t:isNaN(ko)?'':whenTxt(l.ko)};
  }
  var shownKey=null;
  function show(k,keep){
    shownKey=k;
    var a=D[k]||[],c=cnt(k),h='<h4>'+k.split('-').reverse().join('/')+'</h4><p class="muted">'+c.n+(c.n===1?' δελτίο':' δελτία')+' · '+c.w+' ✅ · '+c.l+' ❌'+(c.o?' · '+c.o+' σε εξέλιξη':'')+(c.v?' · '+c.v+' άκυρα':'')+'</p>';
    var FL=[['all','Όλα ('+c.n+')'],['won','✅ Κερδισμένα ('+c.w+')'],['lost','❌ Χαμένα ('+c.l+')'],['open','⏳ Σε εξέλιξη ('+c.o+')']];
    h+='<div class="calflt">'+FL.map(function(x){return '<button type="button" data-f="'+x[0]+'" aria-pressed="'+(flt===x[0])+'">'+x[1]+'</button>';}).join('')+'</div>';
    var shown=a.filter(function(s){return flt==='all'||s.s===flt;});
    if(!shown.length&&a.length)h+='<p class="muted">Κανένα δελτίο αυτής της μέρας με αυτό το φίλτρο.</p>';
    var isM=function(x){return /^morning\|/.test(x.k||'');};
    shown=shown.slice().sort(function(a,b){return (isM(b)?1:0)-(isM(a)?1:0);});
    var grp=null;
    shown.forEach(function(s){
      var g=isM(s)?'m':'r'; if(g!==grp){grp=g; if(shown.some(isM)&&shown.some(function(x){return !isM(x);}))h+='<h4 style="margin:14px 2px 4px">'+(g==='m'?'☀️ Πρωινά δελτία':'Υπόλοιπης ημέρας')+'</h4>';}
      var v={won:'<span class="ok">✅ ΠΕΡΑΣΕ</span>',lost:'<span class="ko">❌ ΔΕΝ ΠΕΡΑΣΕ</span>',void:'↩️ Άκυρο'}[s.s]||'⏳ Σε εξέλιξη';
      h+='<div class="card"><b>'+esc(s.n)+'</b> · '+v+'<div class="muted">'+(s.f?'ελάχιστη απόδοση ':'απόδοση ')+s.o.toFixed(2)+' · εκτιμώμενη πιθανότητα '+(s.p>=0.1?Math.round(s.p*100)+'%':(s.p*100).toFixed(1)+'%')+' (1 στις '+Math.round(1/s.p)+')</div>';
      s.L.forEach(function(l){var w=legWhen(l);h+='<div class="tk"><span class="ic">'+(w.ic||IC[l.r]||'⏳')+'</span><div><b>'+esc(l.h)+' – '+esc(l.a)+'</b> <span class="sc">'+esc(w.sc||l.sc)+'</span>'+(w.t?' <span class="'+(w.live?'live':'muted')+'">'+esc(w.t)+'</span>':'')+'<div class="muted">'+esc(l.lb)+(l.o?' @ '+Number(l.o).toFixed(2):'')+'</div>'+(w.d?'<div class="muted">📊 '+esc(w.d)+'</div>':'')+'</div></div>';});
      var t=s.n+' · '+(s.f?'ελάχιστη απόδοση ':'απόδοση ')+s.o.toFixed(2)+' · πιθανότητα '+(s.p>=0.1?Math.round(s.p*100)+'%':(s.p*100).toFixed(1)+'%')+' (1 στις '+Math.round(1/s.p)+')';
      s.L.forEach(function(l){t+='\\n'+l.h+' – '+l.a+': '+l.lb+(l.o?' @ '+Number(l.o).toFixed(2):'');});
      h+='<button type="button" class="copybtn" data-copy="'+esc(t)+'">Αντιγραφή δελτίου</button>'+(s.f?window.BetbotOdds.row(s):'')+'</div>';});
    out.innerHTML=h||'<p class="muted">Δεν υπάρχουν δελτία αυτή τη μέρα.</p>';
    Array.prototype.forEach.call(out.querySelectorAll('.calflt button'),function(b){b.onclick=function(){flt=b.getAttribute('data-f');show(k,true);};});
    if(!keep)out.scrollIntoView({behavior:'smooth',block:'nearest'});
  }
  draw(); if(last) show(last);
  // Η κύρια σελίδα καλεί αυτή τη συνάρτηση σε κάθε live ενημέρωση ESPN· δεν ξαναζωγραφίζει όσο πληκτρολογείς απόδοση.
  window.__calRefresh=function(){var ae=document.activeElement;if(shownKey&&!(ae&&out.contains(ae)&&ae.tagName==='INPUT'))show(shownKey,true);};
  window.__calLegs=function(){var o=[],since=Date.now()-6*3600000;Object.keys(D).forEach(function(k){D[k].forEach(function(s){s.L.forEach(function(l){
    if(!l.eid||!l.lg||!l.ko||Date.parse(l.ko)<since)return;
    o.push({eid:l.eid,lg:l.lg,sport:l.sp,market:l.mk,sel:l.sel,line:l.ln,ko:l.ko,res:(l.r==='open'?null:l.r),sc:null,fair:false});});});});return o;};
  window.BetbotOdds.pull();
})();
"""


def _calendar_html(st, lgmap=None) -> str:
    """📆 Ημερολόγιο: πατάς μια μέρα και βλέπεις όλα τα δελτία της με ✅/❌ ανά αγώνα."""
    if not st or not st.get("calendar"):
        return ""
    import json
    cal = st["calendar"]
    for sl in (x for day in cal.values() for x in day):          # id αγώνα ESPN + λίγκα για το live σκορ (όπως στα δελτία της κύριας σελίδας)
        for l in sl["L"]:
            mid = l.get("mid") or ""
            l["eid"] = mid[5:] if mid.startswith("espn:") else (mid[11:] if mid.startswith("euroleague:") else None)
            l["lg"] = "EL" if mid.startswith("euroleague:") else (lgmap or {}).get(l.get("lgid"))
    data = json.dumps(cal, ensure_ascii=False).replace("</", "<\\/")
    return ("<div class='card'><h3>📆 Ημερολόγιο: δες οποιαδήποτε μέρα</h3><p class='muted'>Πάτα μια μέρα για να δεις τι είχαμε προτείνει και "
            "τι πέρασε. ✅ = δελτία που πέρασαν, ❌ = που δεν πέρασαν, ⏳ = σε εξέλιξη. Περιλαμβάνει και τα επίπεδα ρίσκου.</p>"
            "<div id='cal'></div></div><div id='calday'></div>"
            f"<script type='application/json' id='caldata'>{data}</script><script>{CAL_JS}</script>")


def _changes_card(ch) -> str:
    """🔔 Αλλαγές των τελευταίων 24 ωρών σε αγώνες που βρίσκονται σε ανοιχτά δελτία (βλ. betbot/changes.py)."""
    if not ch:
        return ("<div class='card'><h3>🔔 Αλλαγές σε αγώνες των δελτίων</h3><p class='muted'>Καμία αλλαγή στον διαιτητή, στις απουσίες ή στις "
                "αποδόσεις των ανοιχτών δελτίων τις τελευταίες 24 ώρες.</p></div>")
    items = []
    for mid, rows in ch.items():
        title = E(rows[0].get("title") or mid)
        items.append(f"<li><b>{title}</b><ul>" + "".join(f"<li>{E(r['detail'])}</li>" for r in rows) + "</ul></li>")
    return ("<div class='card'><h3>🔔 Αλλαγές σε αγώνες των δελτίων (τελευταίες 24 ώρες)</h3><p class='muted'>Ό,τι άλλαξε από την προηγούμενη "
            "εκτέλεση σε αγώνες που έχουν ανοιχτό δελτίο και δεν έχουν ξεκινήσει. Δεν αλλάζει μόνο του το δελτίο· είναι ένδειξη να ξανακοιτάξεις.</p>"
            "<ul>" + "".join(items) + "</ul></div>")


def _fair_card(fe) -> str:
    """🧪 Εκτιμώμενο Κ/Ζ για κόρνερ, κάρτες, παίκτες: δελτία χωρίς τιμή πρακτορείου (βλ. stats.fair_estimate)."""
    if not fe or not fe.get("rows"):
        return ""
    unit = fe["unit"]
    money = lambda v: f"{v:+.2f}€"
    tt = "".join(f"<tr><td>{E(t['cat'])}</td><td class='n'>{t['n']}</td><td class='n'>{t['w']}✅ {t['l']}❌</td>"
                 f"<td class='n'><b class='{'ok' if t['pl'] > 0 else 'ko' if t['pl'] < 0 else ''}'>{money(t['pl'])}</b></td></tr>" for t in fe["tot"])
    by = {}
    for r in fe["rows"]:
        by.setdefault(r["d"], []).append(r)
    det = []
    for d, rs in list(by.items())[:14]:
        inner = "".join(
            f"<h4>{E(r['cat'])}: {RESIC.get(r['s'], '⏳')} · ελάχιστη απόδοση {r['o']:.2f} · εκτίμηση "
            f"{'—' if r['pl'] is None else money(r['pl'])}</h4>"
            + "".join(f"<div class='tk'><span class='ic'>{RESIC.get(l['r'], '⏳')}</span><div><b>{E(l['m'])}</b><div class='muted'>{E(l['lb'])}"
                      f"{' · παίξ’ το ≥ ' + format(float(l['min']), '.2f') if l.get('min') else ''}</div></div></div>" for l in r["L"]) for r in rs)
        pls = [r["pl"] for r in rs if r["pl"] is not None]
        det.append(f"<details><summary><b>{d[8:10]}/{d[5:7]}</b> · εκτίμηση {money(sum(pls)) if pls else '—'}</summary>{inner}</details>")
    return ("<div class='card'><h3>🧪 ΕΚΤΙΜΗΣΗ κέρδους: κόρνερ, κάρτες, παίκτες</h3>"
            "<p class='muted'><b>Δεν είναι πραγματικό κέρδος.</b> Αυτά τα δελτία (🚩 Κόρνερ, 🟨 Κάρτες, 👤 Παίκτες) δεν έχουν τιμή πρακτορείου: "
            f"το bot δίνει μόνο την <b>ελάχιστη απόδοση</b> που αξίζει να βρεις. Η εκτίμηση υποθέτει ότι θα έβρισκες ακριβώς αυτή την απόδοση με {unit:g}€ ανά δελτίο. "
            "Αν το πρακτορείο δίνει λιγότερο, το κέρδος είναι μικρότερο. Δεν μπαίνει στο ROI των πραγματικών δελτίων. "
            f"Τελευταίες {fe['days']} μέρες.</p>"
            "<div class='tbl'><table><thead><tr><th>Κατηγορία</th><th>Δελτία</th><th>✅/❌</th><th>Εκτίμηση Κ/Ζ</th></tr></thead><tbody>" + tt + "</tbody></table></div>"
            + "".join(det) + "</div>")


def _ledger_html(pp) -> str:
    """Paper trading: ταμείο ανά κατηγορία × επίπεδο ρίσκου (βλ. betbot/paper.py)."""
    if not pp:
        return ""
    from .paper import CAT_NAME, CATS, TIER_NAME, TIERS
    R = {(r["cat"], r["tier"]): r for r in pp["rows"]}
    if not any(r["n"] for r in pp["rows"]):
        return ("<div class='card'><h3>📒 Ταμεία (paper trading)</h3><p class='muted'>Κάθε κατηγορία × επίπεδο ρίσκου έχει δικό της "
                f"εικονικό ταμείο {pp['weekly']:.0f}€ την εβδομάδα. Θα γεμίσει από την πρώτη εκτέλεση.</p></div>")
    money = lambda v: f"{v:+.2f}€"
    wk, tot = [], []
    for cat in CATS:
        for tier in TIERS:
            r = R[(cat, tier)]
            if not r["n"] or cat.startswith("fair_"):
                continue
            nm = f"{CAT_NAME[cat]} · {TIER_NAME[tier]}"
            cls = "ok" if r["wk_pl"] > 0 else "ko" if r["wk_pl"] < 0 else ""
            wk.append(f"<tr><td>{E(nm)}</td><td class='n'>{r['wk_bets']}</td><td class='n'>{r['wk_spent']:.0f}€</td>"
                      f"<td class='n {cls}'><b>{money(r['wk_pl'])}</b></td><td class='n'>{r['wk_open']:.0f}€</td>"
                      f"<td class='n'>{r['wk_left']:.0f}€</td>"
                      f"<td class='n'>{r['wk_pass']}✅ {r['wk_fail']}❌ <span class='muted'>(στόχος 5/7)</span></td></tr>")
            roi = "—" if r["roi"] is None else f"{r['roi']:+.0%}"
            ci = "" if not r["ci"] else f" <span class='muted'>({r['ci'][0]:+.0%}…{r['ci'][1]:+.0%})</span>"
            hit = "—" if r["hit"] is None else f"{r['hit']:.0%}"
            c2 = "ok" if r["profit"] > 0 else "ko" if r["profit"] < 0 else ""
            tot.append(f"<tr><td>{E(nm)}</td><td class='n'>{r['n']}</td><td class='n'>{r['won']}/{r['lost']}</td>"
                       f"<td class='n'>{hit}</td><td class='n {c2}'><b>{money(r['profit'])}</b></td><td class='n'>{roi}{ci}</td>"
                       f"<td class='n'>{'—' if r['avg_days'] is None else format(r['avg_days'], '.1f') + '/7'}</td><td>{r['verdict_text']}</td></tr>")
    return ("<div class='card'><h3>📒 Ταμεία: " f"{pp['weekly']:.0f}€ την εβδομάδα ανά κατηγορία και ρίσκο</h3>"
            "<p class='muted'>Εικονικά στοιχήματα (paper trading), δεν παίζεται πραγματικό χρήμα. Κάθε συνδυασμός έχει δικό του ταμείο· "
            "δείχνει πόσα θα είχαμε χάσει ή κερδίσει. Στόχος: να κρατήσουμε μόνο ό,τι αποδεδειγμένα αξίζει.</p>"
            f"<h4>Αυτή την εβδομάδα (από {pp['monday']:%d/%m})</h4><div class='tbl'><table><thead><tr><th>Ταμείο</th><th>Δελτία</th>"
            "<th>Στοιχηματίστηκαν</th><th>Κ/Ζ έως τώρα</th><th>Εκκρεμή</th><th>Υπόλοιπο</th><th>Μέρες που πέρασε</th></tr></thead><tbody>" + "".join(wk) + "</tbody></table></div>"
            "<h4>Συνολικά και κρίση</h4><p class='muted'>Κρίση μόνο μετά από " f"{pp['need']} δελτία που κρίθηκαν. «Αξίζει» = το κάτω όριο του 95% διαστήματος του ROI είναι "
            "πάνω από 0· «να αφαιρεθεί» = το πάνω όριο είναι κάτω από 0.</p>"
            "<div class='tbl'><table><thead><tr><th>Ταμείο</th><th>Δελτία</th><th>✅/❌</th><th>Επιτυχία</th><th>Κ/Ζ</th><th>ROI (95%)</th><th>Μέρες/εβδ.</th><th>Κρίση</th></tr></thead><tbody>"
            + "".join(tot) + "</tbody></table></div></div>")


LIVE_JS = r"""
document.addEventListener('DOMContentLoaded', function(){
const el = document.getElementById('priors'); if (!el) return;
const P = JSON.parse(el.textContent), box = document.getElementById('livebox'), B = window.BetbotLive;
const fact = n => { let r = 1; for (let i = 2; i <= n; i++) r *= i; return r; };
const pois = (k, l) => Math.exp(-l) * Math.pow(l, k) / fact(k);
const S = {};                       // eid -> {state, hs, as, min}
const redOf = st => st && st.stats ? ((st.stats.home && +st.stats.home.red) || 0) + ((st.stats.away && +st.stats.away.red) || 0) : 0;
function minute(st) {
  if (!st || st.state === 'pre') return 0;
  if (st.state === 'post') return 90;
  const d = String(st.clock || ''); if (/half/i.test(d) || /^HT/i.test(d)) return 45;
  const m = d.match(/(\d+)(?:\+(\d+))?/); return m ? Math.min(95, parseInt(m[1], 10) + (m[2] ? parseInt(m[2], 10) : 0)) : 0;
}
function markets(p, st) {
  // Χρόνος: το 44,4% των γκολ πέφτει στο 1ο ημίχρονο (tools/inplay_test.py)· όποιος προηγείται παίζει πιο συντηρητικά (δ=12%, βέλτιστο στο backtest)
  const mn = Math.min(95, minute(st)), g = mn <= 45 ? mn * 0.444 / 45 : 0.444 + (Math.min(mn, 90) - 45) * 0.556 / 45, f = Math.max(0.02, 1 - g);
  const h = st ? st.hs : 0, a = st ? st.as : 0, D = 0.12, N = 9; let lh = p.lh * f, la = p.la * f;
  if (h > a) { lh *= 1 - D; la *= 1 + D; } else if (a > h) { lh *= 1 + D; la *= 1 - D; } let p1 = 0, px = 0, p2 = 0, ov15 = 0, ov25 = 0, ov35 = 0, bt = 0;
  for (let i = 0; i < N; i++) for (let j = 0; j < N; j++) {
    const q = pois(i, lh) * pois(j, la), H = h + i, A = a + j, T = H + A;
    if (H > A) p1 += q; else if (H === A) px += q; else p2 += q;
    if (T >= 2) ov15 += q; if (T >= 3) ov25 += q; if (T >= 4) ov35 += q; if (H > 0 && A > 0) bt += q;
  }
  const t = p1 + px + p2;
  return [['Νίκη ' + p.home, p1 / t], ['Ισοπαλία', px / t], ['Νίκη ' + p.away, p2 / t], ['Over 1.5 γκολ', ov15 / t], ['Over 2.5 γκολ', ov25 / t],
          ['Over 3.5 γκολ', ov35 / t], ['Under 2.5 γκολ', 1 - ov25 / t], ['Και οι δύο σκοράρουν', bt / t]];
}
function render() {
  const now = Date.now(); let n = 0, html = '';
  P.forEach((p, idx) => {
    const ko = Date.parse(p.ko), st = S[p.eid], pre = now < ko, fin = st && st.state === 'post';
    if (fin) return; n++;
    const red = redOf(st), score = st && st.state !== 'pre' ? st.hs + '-' + st.as : '–', when = pre ? 'ξεκινά ' + B.hhmm(p.ko) : (st && st.state === 'in' ? (st.clock || 'παίζεται') : 'παίζεται');
    const rows = markets(p, st).map((m, k) => {
      const pr = m[1], fair = pr > 0.001 ? 1 / pr : 999;
      return '<tr data-i="' + idx + '" data-k="' + k + '"><td>' + B.esc(m[0]) + '</td><td class="n">' + (pr * 100).toFixed(0) + '%</td><td class="n"><b>' + fair.toFixed(2) +
        '</b></td><td class="n"><input class="od" inputmode="decimal" placeholder="απόδοση" value="' + (window.__odds && window.__odds[p.eid + '|' + k] || '') + '"></td><td class="vv"></td></tr>';
    }).join('');
    html += '<div class="card"><div class="slip-top"><div><div class="eyebrow">' + B.esc(p.league) + '</div><b>' + B.esc(p.home) + ' – ' + B.esc(p.away) + '</b>' +
      '<div class="muted">' + B.esc(when) + '</div>' + (red ? '<div class="wr">! Κόκκινη κάρτα: το μοντέλο δεν ισχύει, οι τιμές δεν υπολογίζονται</div>' : '') + '</div><div class="slip-odds"><small>Σκορ</small><b>' + score + '</b></div></div>' +
      '<div class="tbl"><table><thead><tr><th>Αγορά</th><th>Πιθ.</th><th>Δίκαιη απόδ.</th><th>Η απόδοσή σου</th><th></th></tr></thead><tbody>' + rows + '</tbody></table></div></div>';
  });
  if (!n) html = '<div class="card"><p class="muted">Δεν υπάρχουν ποδοσφαιρικοί αγώνες σήμερα με αρκετά δεδομένα αγοράς.</p></div>';
  const keep = {}; box.querySelectorAll('input.od').forEach(i => { const tr = i.closest('tr'); keep[P[tr.dataset.i].eid + '|' + tr.dataset.k] = i.value; });
  window.__odds = Object.assign(window.__odds || {}, keep);
  box.innerHTML = html; box.querySelectorAll('input.od').forEach(i => { i.addEventListener('input', verdicts); }); verdicts();
}
function verdicts() {
  box.querySelectorAll('tr[data-i]').forEach(tr => {
    const p = P[tr.dataset.i], m = markets(p, S[p.eid])[tr.dataset.k], inp = tr.querySelector('input.od'), v = parseFloat(String(inp.value).replace(',', '.')), c = tr.querySelector('.vv');
    window.__odds = window.__odds || {}; window.__odds[p.eid + '|' + tr.dataset.k] = inp.value;
    if (redOf(S[p.eid]) > 0) { c.textContent = '—'; return; }
    if (!(v > 1)) { c.textContent = ''; return; }
    const ev = m[1] * v - 1;
    c.innerHTML = ev >= 0.03 ? '<span class="badge good">αξίζει +' + (ev * 100).toFixed(0) + '%</span>' : '<span class="badge bad">όχι (' + (ev * 100).toFixed(0) + '%)</span>';
  });
}
async function poll() {
  const now = Date.now(); let any = false;
  for (const p of P) {
    const ko = Date.parse(p.ko); if (now < ko - 5 * 60000 || now > ko + 4 * 3600000) continue;
    const old = S[p.eid]; if (old && old.state === 'post') continue; any = true;
    try { const r = await fetch('https://site.api.espn.com/apis/site/v2/sports/soccer/' + p.lg + '/summary?event=' + p.eid); if (r.ok) S[p.eid] = B.parseSummary(await r.json()); } catch (e) {}
  }
  render(); setTimeout(poll, any ? 120000 : 300000);
}
render(); poll();
});
"""


def _live_html(pri) -> str:
    if not pri:
        return "<div class='card'><h3>Live αξία</h3><p class='muted'>Δεν υπάρχουν ποδοσφαιρικοί αγώνες με αρκετά δεδομένα αγοράς αυτή τη στιγμή.</p></div>"
    import json as _j
    data = _j.dumps(pri, ensure_ascii=False).replace('</', '<\\/')
    return ("<div class='card'><h3>Live αξία: τι αξίζει να παίξεις τώρα</h3><p class='muted'>Δίνουμε τη <b>δίκαιη απόδοση</b> κάθε αγοράς για το σκορ και το λεπτό που βλέπεις. "
            "Γράψε την απόδοση που βλέπεις στο πρακτορείο σου και η σελίδα λέει αν αξίζει (πάνω από +3% αξία). Δεν υπάρχουν δωρεάν ζωντανές αποδόσεις, γι' αυτό τις γράφεις εσύ.</p>"
            "<p class='muted'>Προσοχή: υπολογισμός χωρίς δοκιμή στο παρελθόν· αγνοεί κόκκινες κάρτες και τραυματισμούς. Ενημερώνεται κάθε 2 λεπτά μόνο για αγώνες που παίζονται.</p></div>"
            "<div id='livebox'></div>" + f"<script type='application/json' id='priors'>{data}</script><script>{LIVE_JS}</script>")


def _builder_html(rows, summ, cfg) -> str:
    """🧩 Bet Builder: δύο επιλογές του ΙΔΙΟΥ αγώνα με σωστή κοινή πιθανότητα (όχι γινόμενο) + ελάχιστη απόδοση που αξίζει στο πρακτορείο."""
    from zoneinfo import ZoneInfo
    from .util import parse_iso
    intro = ("<div class='card'><h3>🧩 Bet Builder: συνδυασμοί του ίδιου αγώνα</h3><p class='muted'>Όταν παίζεις δύο επιλογές από τον ίδιο αγώνα (π.χ. νίκη + Over 1.5), "
             "δεν είναι ανεξάρτητες: εξαρτώνται από τα ίδια γκολ. Εδώ υπολογίζουμε τη <b>σωστή κοινή πιθανότητα</b> και την <b>ελάχιστη απόδοση</b> που αξίζει να δεις στο "
             "Bet Builder του Stoiximan. Αν σου δίνει <b>περισσότερη</b>, αξίζει· αν δίνει λιγότερη, άσ' το. Δεν παίζονται αυτόματα και δεν μπαίνουν σε δελτία, είναι εργαλείο για να ελέγχεις τιμές.</p>")
    if summ and summ.get("done"):
        intro += (f"<p class='muted'>Πείραμα επαλήθευσης: {summ['done']} κριθέντες συνδυασμοί, πέρασαν {summ['won']} (το bot περίμενε {summ['exp']:.1f}).</p>")
    if not rows:
        return intro + "<p class='muted'>Δεν υπάρχουν αυτή τη στιγμή αγώνες με αρκετά ισχυρές επιλογές για συνδυασμό.</p></div>"
    tz = ZoneInfo(cfg["timezone"])
    out = [intro, "</div>"]
    for g in rows:
        m = g["m"]
        try:
            ko = parse_iso(m["kickoff"]).astimezone(tz).strftime("%H:%M")
        except Exception:
            ko = ""
        items = []
        for r in g["rows"]:
            a, b = r["a"], r["b"]
            has_o = bool(a.get("odds") and b.get("odds"))
            naive = (a["odds"] * b["odds"]) if has_o else None
            gain = (naive / r["fair"] - 1) if has_o else None
            tag = ("<span class='badge'>ανεξάρτητες (υπόθεση: δεν έχουμε κοινό μοντέλο)</span>" if r.get("indep") else "<span class='badge ok'>θετική συσχέτιση: οι δύο επιλογές συνήθως έρχονται μαζί</span>" if r["r"] >= 1.08 else
                   "<span class='badge ko'>αρνητική συσχέτιση: δύσκολο να έρθουν μαζί</span>" if r["r"] <= 0.92 else "<span class='badge'>σχεδόν ανεξάρτητες</span>")
            items.append(
                f"<div class='bbrow'><div class='bbleg'><b>{E(a['label'])}</b> + <b>{E(b['label'])}</b></div>"
                f"<div class='bbnum'><span><b>{r['p']:.0%}</b> κοινή πιθανότητα</span><span>αξίζει από <b>{r['fair']:.2f}</b></span>"
                + (f"<span class='muted'>γινόμενο μονών {naive:.2f} · ανεξάρτητα {r['p_ind']:.0%}</span>" if has_o and not r.get("indep") else "")
                + f"</div>{tag}"
                + (f"<p class='muted' style='margin:4px 0 0'>Αν το πρακτορείο υπολογίζει σαν ανεξάρτητες ({naive:.2f}), η αξία είναι <b class='{'pos' if gain > 0 else 'neg'}'>{gain:+.0%}</b>.</p>" if has_o and not r.get("indep") else "")
                + "</div>")
        tri = g.get("tri")
        if tri:
            L3 = tri["legs"]
            naive3 = L3[0]["odds"] * L3[1]["odds"] * L3[2]["odds"]
            gain3 = naive3 / tri["fair"] - 1
            items.append(
                f"<div class='bbrow'><div class='bbleg'><span class='badge'>3 επιλογές</span> <b>{E(L3[0]['label'])}</b> + <b>{E(L3[1]['label'])}</b> + <b>{E(L3[2]['label'])}</b></div>"
                f"<div class='bbnum'><span><b>{tri['p']:.0%}</b> κοινή πιθανότητα</span><span>αξίζει από <b>{tri['fair']:.2f}</b></span>"
                f"<span class='muted'>γινόμενο μονών {naive3:.2f} · ανεξάρτητα {tri['p_ind']:.0%}</span></div>"
                f"<p class='muted' style='margin:4px 0 0'>Αν το πρακτορείο υπολογίζει σαν ανεξάρτητες ({naive3:.2f}), η αξία είναι <b class='{'pos' if gain3 > 0 else 'neg'}'>{gain3:+.0%}</b>.</p></div>")
        out.append(f"<div class='card bbcard'><div class='bbhd'>{_crest(m['home'])}<b>{E(m['home'])}</b> – {_crest(m['away'])}<b>{E(m['away'])}</b>"
                   f"<span class='muted'> · {E(m.get('league_name') or '')} · {ko}</span></div>{''.join(items)}</div>")
    return "".join(out)


BUDGET_JS = r"""
(function(){
const D = JSON.parse(document.getElementById('budgetdata').textContent);
const $ = id => document.getElementById(id);
const inp = $('bud_amt'), risk = $('bud_risk'), out = $('bud_out');
try { const v = JSON.parse(localStorage.getItem('betbot_budget') || 'null'); if (v) { inp.value = v.a; risk.value = v.r; } } catch (e) {}
const eur = x => x.toFixed(2).replace('.', ',') + '€';
const step = x => Math.max(0, Math.round(x * 2) / 2);
function calc() {
  const B = parseFloat(String(inp.value).replace(',', '.'));
  try { localStorage.setItem('betbot_budget', JSON.stringify({a: inp.value, r: risk.value})); } catch (e) {}
  if (!(B > 0)) { out.innerHTML = '<p class="muted">Γράψε το ποσό που ΜΠΟΡΕΙΣ να χάσεις αυτή την εβδομάδα.</p>'; return; }
  const cap = B * parseFloat(risk.value), k = cap / D.weekly;
  let rows = '', day = 0, warn = false;
  D.items.forEach(it => {
    const st = step(it.stake * k); day += st;
    const small = st < 1; if (small) warn = true;
    rows += '<tr><td>' + it.title + '</td><td>' + it.odds.toFixed(2) + '</td><td><b>' + (st > 0 ? eur(st) : '—') + '</b>' + (small ? ' ⚠️' : '') + '</td><td>' + (st > 0 ? eur(st * it.odds) : '') + '</td></tr>';
  });
  if (!D.items.length) rows = '<tr><td colspan="4" class="muted">Σήμερα δεν υπάρχει δελτίο στο πλάνο: η σωστή απόφαση είναι να μην παίξεις.</td></tr>';
  const lim = cap * D.loss_frac, unit = step(D.unit * k), lot = step(D.lottery * k);
  out.innerHTML = '<table><tr><th>Δελτίο σήμερα</th><th>Απόδοση</th><th>Ποσό</th><th>Αν κερδίσει</th></tr>' + rows + '</table>'
    + '<div class="tiles"><div class="tile"><div class="k">Σήμερα συνολικά</div><div class="v">' + eur(day) + '</div></div>'
    + '<div class="tile"><div class="k">Εβδομαδιαίο ανώτατο</div><div class="v">' + eur(cap) + '</div></div>'
    + '<div class="tile"><div class="k">Σταμάτα αν χάσεις</div><div class="v">' + eur(lim) + '</div></div>'
    + '<div class="tile"><div class="k">Αναμενόμενη ζημιά*</div><div class="v">≈ ' + eur(cap * D.exp_loss) + '</div></div></div>'
    + '<p class="muted">Κανονικό δελτίο: ' + eur(unit) + ' · λαχείο (μόνο Σαβ/Κυρ): ' + eur(lot) + '. Τα ποσά είναι ΑΝΩΤΑΤΑ όρια, όχι υποχρέωση.</p>'
    + (warn ? '<p class="muted">⚠️ Κάτω από 1€: τα περισσότερα πρακτορεία δεν δέχονται τόσο μικρό ποσό. Παράλειψέ το ή ανέβασε το budget.</p>' : '')
    + '<p class="muted">* Με βάση το backtest (περίπου −' + Math.round(D.exp_loss * 100) + '% του ποσού που παίζεται, μακροπρόθεσμα). Είναι εκτίμηση, όχι υπόσχεση: το αναμενόμενο αποτέλεσμα είναι μικρή ζημιά, άρα παίζεις μόνο όσα αντέχεις να χάσεις. '
    + 'Εκπαιδευτικό εργαλείο· δεν αποθηκεύεται τίποτα στον διακομιστή.</p>';
}
inp.addEventListener('input', calc); risk.addEventListener('change', calc); calc();
})();
"""


def _budget_html(plan, cfg) -> str:
    br = cfg["bankroll"]
    weekly = float(br["weekly"])
    items = [{"title": E(i["title"]), "odds": round(float(i["total_odds"]), 3), "stake": float(i["stake"])}
             for i in ((plan or {}).get("items") or [])]
    data = {"weekly": weekly, "unit": float(br["unit"]), "lottery": float(br["lottery_stake"]),
            "loss_frac": (weekly - float(br["stop_at"])) / weekly, "exp_loss": 0.06, "items": items}
    return ("<details class='card' id='budgetcard'><summary><b>💶 Υπολογιστής budget</b> "
            "<span class='muted'>· πόσο να παίξεις με το δικό σου budget</span></summary>"
            "<p class='muted'>Βάλε το εβδομαδιαίο ποσό που μπορείς να χάσεις ΧΩΡΙΣ να σε πειράξει. Οι προτάσεις προσαρμόζονται αναλογικά.</p>"
            "<div style='display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin:8px 0'>"
            "<label>Budget εβδομάδας (€) <input id='bud_amt' type='number' inputmode='decimal' min='1' step='1' value='" + f"{weekly:.0f}" + "' style='width:90px'></label>"
            "<label>Προφίλ <select id='bud_risk'><option value='0.5'>Πολύ προσεκτικό (½)</option><option value='1' selected>Κανονικό</option></select></label></div>"
            "<div id='bud_out'></div>"
            "<script type='application/json' id='budgetdata'>" + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + "</script>"
            "<script>" + BUDGET_JS + "</script></details>")


def _hero_html(plan, cfg, loc, n_matches, n_with, paper) -> str:
    """Η αρχική κάρτα: τι αποφασίζει το bot για σήμερα, σε μία ματιά."""
    br = cfg["bankroll"]
    weekly = float(br["weekly"])
    if not plan:
        head, why, kp = "Σήμερα", "Το πλάνο δεν είναι διαθέσιμο.", []
        rem = settled = total = None
    else:
        ws = plan["week"]
        rem, settled, total = ws["remaining"], ws["settled_loss"], plan["total"]
        n = len(plan["items"])
        if ws["stop"]:
            head, why = "Σταματάμε για αυτή την εβδομάδα", plan["notes"][0] if plan["notes"] else "Έφτασες το όριο ζημιάς."
        elif n:
            head = f"Σήμερα προτείνουμε {n} δελτί{'ο' if n == 1 else 'α'}"
            why = f"{total:.2f}€ συνολικά. Μόνο δελτία, ποτέ μονά."
        else:
            head = "Σήμερα δεν παίζουμε τίποτα"
            why = "Καμία επιλογή δεν πέρασε τους κανόνες. Είναι σωστή απόφαση, όχι σφάλμα."
    used = 0 if rem is None else max(0.0, min(1.0, 1 - rem / weekly))
    kp = ""
    if rem is not None:
        kp = (f"<div class='kpis'><div class='kpi'><div class='k'>Παίζω σήμερα</div><div class='v'>{total:.2f}€</div></div>"
              f"<div class='kpi'><div class='k'>Υπόλοιπο εβδομάδας</div><div class='v'>{rem:.2f}€</div></div>"
              f"<div class='kpi'><div class='k'>Ζημιά / όριο</div><div class='v'>{settled:.0f}/{weekly - float(br['stop_at']):.0f}€</div></div></div>"
              f"<div class='meter' title='Πόσο από το ταμείο της εβδομάδας έχει δεσμευτεί'><i style='width:{used * 100:.0f}%'></i></div>")
    wk = f"{GR_DAYS[loc.weekday()]} {loc:%d/%m/%Y}"
    return (f"<section class='hero'><div class='eyebrow'>{wk} · {n_matches} αγώνες · {n_with} επιλογές</div>"
            f"<div class='big'>{E(head)}</div><div class='why'>{E(why)}</div>{kp}</section>")


def _verdict_badge(v) -> str:
    return {"wait": "wait", "good": "good", "bad": "bad", "mid": "mid"}.get(v, "wait")


ANALYSIS_CSS = """<style>
.calflt{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0 4px}.calflt button{padding:7px 11px;border-radius:999px;border:1px solid var(--border);background:var(--surface);color:var(--ink);font-size:13px;cursor:pointer}
.calflt button[aria-pressed=true]{background:var(--ink);color:var(--plane);border-color:var(--ink)}
.ansnav{display:flex;gap:6px;overflow-x:auto;padding:4px 0 10px;margin:0 -2px;scrollbar-width:none}.ansnav::-webkit-scrollbar{display:none}
.ansnav button{flex:0 0 auto;padding:8px 13px;border-radius:999px;border:1px solid var(--border);background:var(--surface);color:var(--ink);font-size:13.5px;cursor:pointer}
.ansnav button[aria-pressed=true]{background:var(--ink);color:var(--plane);border-color:var(--ink)}
.dslip{border:1px solid var(--border);border-radius:10px;padding:8px 10px;margin:6px 0;background:var(--surface)}.dslip summary{cursor:pointer}.dslip .lgl{padding:3px 0;font-size:13.5px}
</style>"""
ANALYSIS_JS = """<script>(function(){var bar=document.getElementById('ansnav');if(!bar)return;
function set(k){document.querySelectorAll('.ansec').forEach(function(x){x.hidden=(x.dataset.s!==k);});
bar.querySelectorAll('button').forEach(function(b){b.setAttribute('aria-pressed',String(b.dataset.s===k));});try{localStorage.setItem('betbot_an',k);}catch(e){}
try{window.dispatchEvent(new Event('resize'));}catch(e){}}
bar.querySelectorAll('button').forEach(function(b){b.addEventListener('click',function(){set(b.dataset.s);});});
var k0='sum';try{var t=localStorage.getItem('betbot_an');if(t&&bar.querySelector('button[data-s="'+t+'"]'))k0=t;}catch(e){}set(k0);})();</script>"""


def _summary_cards(paper) -> str:
    """📌 Σύνοψη: ένα βλέμμα — συνολικό αποτέλεσμα + φωτεινός σηματοδότης ανά κατηγορία (με βάση n και z, όχι εντυπώσεις)."""
    from .paper import CAT_NAME
    rows = [r for r in (paper or {}).get("rows", []) if r["n"]]
    if not rows:
        return ""
    need = paper.get("need", 30)
    agg = {}
    for r in rows:
        a = agg.setdefault(r["cat"], {"fair": r.get("fair", False), "n": 0, "settled": 0, "won": 0, "open": 0, "exp": 0.0, "var": 0.0, "profit": 0.0, "staked": 0.0})
        a["n"] += r["n"]; a["settled"] += r["settled"]; a["won"] += r["won"]; a["open"] += r["open"]
        a["profit"] += r["profit"]; a["staked"] += r["staked"]
        if r["settled"] and r["avg_p"] is not None:
            a["exp"] += r["avg_p"] * r["settled"]; a["var"] += r["settled"] * r["avg_p"] * (1 - r["avg_p"])
    real = [a for a in agg.values() if not a["fair"]]
    st = sum(a["staked"] for a in real); pl = sum(a["profit"] for a in real)
    sett = sum(a["settled"] for a in real); won = sum(a["won"] for a in real); op = sum(a["open"] for a in real)
    exp = sum(a["exp"] for a in real)
    roi = (pl / st) if st else None
    cls = lambda v: "pos" if v > 0 else "neg" if v < 0 else ""
    tl = lambda k, v, c="": f"<div class='tile'><div class='k'>{k}</div><div class='v {c}'>{v}</div></div>"
    if sett < need:
        head = f"Μαζεύουμε ακόμα δεδομένα: {sett} κριθέντα δελτία με απόδοση πρακτορείου (χρειάζονται ≥{need} για συμπέρασμα)."
    elif roi is not None and roi > 0:
        head = "Θετικό αποτέλεσμα μέχρι τώρα. Προσοχή: χρειάζεται πολύ μεγάλο δείγμα για να είναι απόδειξη και όχι τύχη."
    else:
        head = "Αρνητικό ή μηδενικό αποτέλεσμα μέχρι τώρα, όπως προβλέπει το backtest (περίπου −6%). Δεν υπάρχει ακόμα απόδειξη κέρδους."
    out = ["<div class='card'><h3>📌 Σύνοψη</h3><p class='muted'>" + head + " Τα δελτία με απόδοση πρακτορείου μετρούν σε κέρδος/ζημιά· κόρνερ/κάρτες/παίκτες χωρίς απόδοση μετρούν μόνο επιτυχία.</p>"
           "<div class='tiles'>" + tl("Κριθέντα", sett) + tl("Σε εξέλιξη", op)
           + tl("Επιτυχία / αναμενόταν", f"{won / sett:.0%} / {exp / sett:.0%}" if sett else "—")
           + tl("Κέρδος / ζημιά", f"{pl:+.2f}€", cls(pl)) + tl("ROI", f"{roi:+.0%}" if roi is not None else "—", cls(roi or 0)) + "</div></div>"]
    cards = []
    for cat, a in sorted(agg.items(), key=lambda kv: -kv[1]["settled"]):
        sv = a["settled"]
        if sv < need:
            dot, txt = "⚪", f"Μαζεύουμε δεδομένα ({sv}/{need})"
        else:
            z = (a["won"] - a["exp"]) / math.sqrt(a["var"]) if a["var"] > 0 else 0.0
            dot, txt = (("🟢", f"Πάνω από το αναμενόμενο (z={z:+.1f})") if z >= 1.5 else
                        ("🔴", f"Κάτω από το αναμενόμενο (z={z:+.1f})") if z <= -1.5 else ("🟡", f"Μέσα στα αναμενόμενα (z={z:+.1f})"))
        pct = min(100, round(sv / need * 100))
        money = "" if a["fair"] else (f" · {a['profit']:+.2f}€" + (f" ({a['profit'] / a['staked']:+.0%})" if a["staked"] else ""))
        hit = f"{a['won']}/{sv} ({a['won'] / sv:.0%} έναντι {a['exp'] / sv:.0%})" if sv else "—"
        cards.append(f"<div class='dslip'><b>{dot} {E(CAT_NAME[cat])}</b> <span class='muted'>· {txt}</span><br>"
                     f"<span class='muted'>Πέρασαν {hit}{money} · σε εξέλιξη {a['open']}</span>"
                     f"<div style='height:5px;border-radius:3px;background:var(--grid);margin-top:6px'><div style='height:5px;border-radius:3px;width:{pct}%;background:var(--ink)'></div></div></div>")
    out.append("<div class='card'><h3>Ανά κατηγορία</h3><p class='muted'>⚪ λίγα δεδομένα · 🟢/🔴 μόνο όταν η απόκλιση από το αναμενόμενο είναι στατιστικά σημαντική (|z| ≥ 1,5) · 🟡 κανονική διακύμανση. Η μπάρα δείχνει πόσο κοντά είμαστε στα απαιτούμενα κριθέντα δελτία.</p>"
               + "".join(cards) + "</div>")
    return "".join(out)


def _assemble_analysis(G) -> str:
    """Η Ανάλυση σε 4 ενότητες: Σύνοψη · Ημέρα · Κατηγορίες & μαθήματα · Περισσότερα (λεπτομέρειες)."""
    G = dict(G)
    G["sum"] = list(G.get("sum", [])) + list(G.get("total", []))          # Σύνοψη + «Σύνολο» σε μία καρτέλα
    G["cats"] = list(G.get("lessons", [])) + list(G.get("cats", []))      # Μαθήματα (τι έμαθε το bot) πρώτα, μετά οι κατηγορίες
    tabs = (("sum", "📌 Σύνοψη"), ("day", "📅 Ημέρα"), ("cats", "🗂 Κατηγορίες & μαθήματα"), ("more", "📎 Περισσότερα"))
    nav = "<div class='ansnav' id='ansnav'>" + "".join(f"<button type='button' data-s='{k}' aria-pressed='false'>{lab}</button>" for k, lab in tabs) + "</div>"
    secs = "".join(f"<div class='ansec' data-s='{k}' hidden>{''.join(G[k]) or '<div class=card><p class=muted>Δεν υπάρχουν ακόμα δεδομένα εδώ.</p></div>'}</div>" for k, _ in tabs)
    return ANALYSIS_CSS + nav + secs + ANALYSIS_JS


def _analysis_html(P, cfg, paper, st, goals, clv, extra_html="") -> str:
    """📊 Ανάλυση: συμπεράσματα, scorecards ανά κατηγορία/ρίσκο, γραφήματα, βαθμονόμηση."""
    from .paper import CAT_NAME, CATS, TIER_NAME, TIERS
    out = []
    G = {k: [] for k in ("sum", "day", "total", "funds", "legs", "cats", "lessons", "more")}      # ομάδες καρτελών της Ανάλυσης
    rows = paper["rows"] if paper else []
    R = {(r["cat"], r["tier"]): r for r in rows}
    tot_settled = sum(r["settled"] for r in rows if not r.get("fair"))
    need = paper["need"] if paper else 30
    # ---- dashboard συνόλου (μόνο ταμεία με απόδοση πρακτορείου)
    real = [r for r in rows if not r.get("fair")]
    if real and any(r["n"] for r in real):
        n_all = sum(r["n"] for r in real); n_set = sum(r["settled"] for r in real)
        n_w = sum(r["won"] for r in real); n_l = sum(r["lost"] for r in real); n_o = sum(r["open"] for r in real)
        funded = sum(r.get("funded", 0.0) for r in real); staked = sum(r["staked"] for r in real); pl = sum(r["profit"] for r in real)
        _fr = [r for r in rows if r.get("fair") and r["n"]]
        fn, fw, fl, fo = (sum(r[k] for r in _fr) for k in ("n", "won", "lost", "open"))
        now_b = funded + pl; roi_all = (pl / staked) if staked else None
        tl = lambda k, v, c="": f"<div class='tile'><div class='k'>{k}</div><div class='v {c}'>{v}</div></div>"
        G["more"].append("<div class='card'><h3>Σύνολο μέχρι σήμερα (όλες οι κατηγορίες)</h3><p class='muted'>Όλα τα δελτία μαζί: «Δελτία», «Κερδισμένα», «Χαμένα» και «Επιτυχία» περιλαμβάνουν και όσα δεν έχουν απόδοση πρακτορείου (κόρνερ/κάρτες/παίκτες)· τα ποσά (κεφάλαιο, κέρδος, ROI) αφορούν ΜΟΝΟ όσα έχουν απόδοση. "
                   f"Κάθε ταμείο παίρνει {paper['weekly']:.0f}€ την εβδομάδα· «κεφάλαιο» = όσα έχουν διατεθεί συνολικά από την αρχή. Προσοχή: ένα μόνο κερδισμένο δελτίο με πολύ υψηλή απόδοση (π.χ. 30+) μπορεί να κάνει το σύνολο θετικό· το πραγματικό μέτρο είναι η επιτυχία και τα ταμεία ξεχωριστά, μετά από αρκετά δελτία.</p><div class='tiles'>"
                   + tl("Δελτία που παίξαμε", f"{n_all + fn}") + tl("Κερδισμένα", n_w + fw, "pos") + tl("Χαμένα", n_l + fl, "neg") + tl("Σε εξέλιξη", n_o + fo)
                   + tl("Επιτυχία", f"{(n_w + fw) / (n_set + fw + fl):.0%}" if (n_set + fw + fl) else "—")
                   + tl("Κεφάλαιο που διατέθηκε", f"{funded:.0f}€") + tl("Στοιχηματίστηκαν (κριθέντα)", f"{staked:.0f}€")
                   + tl("Κέρδος / ζημιά", f"{pl:+.2f}€", "pos" if pl > 0 else "neg" if pl < 0 else "")
                   + tl("Υπόλοιπο τώρα", f"{now_b:.2f}€", "pos" if pl > 0 else "neg" if pl < 0 else "")
                   + tl("ROI", f"{roi_all:+.0%}" if roi_all is not None else "—", "pos" if (roi_all or 0) > 0 else "neg" if (roi_all or 0) < 0 else "")
                   + "</div>"
                   + f"<p class='muted' style='margin:10px 2px 0'>Από τα {n_all + fn}: {n_all} με απόδοση πρακτορείου ({n_w} ✅ {n_l} ❌ {n_o} ⏳) και {fn} χωρίς απόδοση ({fw} ✅ {fl} ❌ {fo} ⏳).</p>"
                   + "</div>")
    # ---- ξεχωριστό dashboard: ΜΟΝΟ Προτεινόμενο · Safe · Over (χωρίς λαχεία/συνδυαστικό/πειραματικά)
    core = [r for r in rows if r["cat"] in ("recommended", "safe", "overs") and not r.get("fair") and r["n"]]
    if core:
        c_set = sum(r["settled"] for r in core); c_w = sum(r["won"] for r in core); c_l = sum(r["lost"] for r in core); c_o = sum(r["open"] for r in core)
        c_st = sum(r["staked"] for r in core); c_pl = sum(r["profit"] for r in core)
        c_exp = sum((r["avg_p"] or 0) * r["settled"] for r in core)
        c_roi = (c_pl / c_st) if c_st else None
        tl2 = lambda k, v, c="": f"<div class='tile'><div class='k'>{k}</div><div class='v {c}'>{v}</div></div>"
        trs = "".join(f"<tr><td>{E(CAT_NAME[r['cat']])} · {E(TIER_NAME[r['tier']])}</td><td>{r['n']}</td><td>{r['won']}/{r['lost']}</td>"
                      f"<td>{(r['hit'] * 100):.0f}%</td><td>{r['profit']:+.2f}€</td><td>{(r['roi'] * 100):+.0f}%</td></tr>" if r["hit"] is not None and r["roi"] is not None else
                      f"<tr><td>{E(CAT_NAME[r['cat']])} · {E(TIER_NAME[r['tier']])}</td><td>{r['n']}</td><td>{r['won']}/{r['lost']}</td><td>—</td><td>—</td><td>—</td></tr>" for r in core)
        G["total"].append("<div class='card'><h3>Βασικά δελτία: Προτεινόμενο · Safe · Over</h3><p class='muted'>Μόνο οι σίγουρες κατηγορίες (χωρίς λαχεία/πειραματικά). Εικονικά 2€ ανά δελτίο.</p><div class='tiles'>"
                   + tl2("Κριθέντα", f"{c_set}") + tl2("Πέρασαν", c_w, "pos") + tl2("Δεν πέρασαν", c_l, "neg")
                   + tl2("Επιτυχία", f"{c_w / c_set:.0%}" if c_set else "—") + tl2("Κέρδος / ζημιά", f"{c_pl:+.2f}€", "pos" if c_pl > 0 else "neg" if c_pl < 0 else "")
                   + tl2("ROI", f"{c_roi:+.0%}" if c_roi is not None else "—", "pos" if (c_roi or 0) > 0 else "neg" if (c_roi or 0) < 0 else "")
                   + "</div><div class='tbl'><table><thead><tr><th>Ταμείο</th><th>Δελτία</th><th>Πέρασαν/Έχασαν</th><th>Επιτυχία</th><th>Κέρδος</th><th>ROI</th></tr></thead><tbody>"
                   + trs + "</tbody></table></div></div>")
    me = (paper or {}).get("main_extra")
    if me and (me["main"]["n"] or me["extra"]["n"] or me["extra"]["open"]):
        def _mrow(lab, v):
            opn = (" (+%d σε εξέλιξη)" % v["open"]) if v["open"] else ""
            if not v["n"]:
                return f"<tr><td>{lab}</td><td>0{opn}</td><td>—</td><td>—</td><td>—</td><td>—</td><td>—</td></tr>"
            roi = v["profit"] / v["staked"]
            return (f"<tr><td>{lab}</td><td>{v['n']}{opn}</td><td>{v['won']}</td><td>{v['exp']:.1f}</td><td>{v['won'] / v['n'] * 100:.0f}%</td>"
                    f"<td>{v['profit']:+.2f}€</td><td>{roi * 100:+.0f}%</td></tr>")
        G["more"].append("<div class='card'><h3>Κύρια vs Επιπλέον δελτία</h3><p class='muted'>Προτεινόμενο · Safe · Over, όλα τα επίπεδα, εικονικά 2€ ανά δελτίο. Τα επιπλέον (μόνο με εντελώς διαφορετικούς αγώνες από το κύριο) "
                   "μετρούν ξεχωριστά εδώ για να φαίνεται αν αξίζουν· πήγαν χειρότερα από όσο περιμέναμε, γι' αυτό σταμάτησαν στις 27/12/2026.</p><div class='tbl'><table><thead><tr><th></th><th>Κριθέντα</th>"
                   "<th>Πέρασαν</th><th>Αναμενόταν</th><th>Επιτυχία</th><th>Κέρδος</th><th>ROI</th></tr></thead><tbody>"
                   + _mrow("Κύρια", me["main"]) + _mrow("Επιπλέον", me["extra"]) + "</tbody></table></div></div>")
    try:
        from . import insights as _ins
        _g = _ins.render(P, (st or {}).get("insights"))
        G["day"].append(_g["day"]); G["total"].append(_g["luck"]); G["more"].append(_g["legs"]); G["lessons"].insert(0, _g["lessons"])
    except Exception:           # δεν πρέπει να ρίχνει τη σελίδα
        pass
    # ---- συμπεράσματα
    ins = []
    if not tot_settled:
        ins.append(("i", "Μαζεύουμε στοιχεία", f"Δεν έχει κριθεί ακόμα δελτίο στα εικονικά ταμεία. Η κρίση θα γίνει μετά από {need} δελτία ανά ταμείο."))
    else:
        ins.append(("i", f"{tot_settled} δελτία έχουν κριθεί συνολικά",
                    f"Για αξιόπιστο συμπέρασμα χρειάζονται {need}+ ανά ταμείο· όσα ταμεία έχουν λιγότερα είναι ενδείξεις, όχι αποδείξεις."))
        cand = [r for r in rows if r["settled"] >= 5 and r["roi"] is not None]
        if cand:
            b = max(cand, key=lambda r: r["roi"])
            w = min(cand, key=lambda r: r["roi"])
            ins.append(("★", f"Καλύτερο ταμείο μέχρι τώρα: {CAT_NAME[b['cat']]} · {TIER_NAME[b['tier']]}",
                        f"ROI {b['roi']:+.0%} σε {b['settled']} δελτία, επιτυχία {b['hit']:.0%}. (πρώιμη ένδειξη)"))
            if w is not b:
                ins.append(("!", f"Πιο αδύναμο: {CAT_NAME[w['cat']]} · {TIER_NAME[w['tier']]}",
                            f"ROI {w['roi']:+.0%} σε {w['settled']} δελτία. Αν παραμείνει χαμηλό μετά τα {need} δελτία, αφαιρείται."))
        pe = [(r["avg_p"], r["hit"], r["settled"]) for r in rows if r["settled"] and r["avg_p"] and r["hit"] is not None]  # περιλαμβάνει και τα «χωρίς απόδοση»: ελέγχουν τις πιθανότητες
        if pe:
            n_ = sum(x[2] for x in pe)
            exp_ = sum(x[0] * x[2] for x in pe) / n_
            act_ = sum(x[1] * x[2] for x in pe) / n_
            msg = ("το bot είναι υπερβολικά αισιόδοξο" if act_ < exp_ - 0.08 else
                   "το bot είναι συντηρητικό" if act_ > exp_ + 0.08 else "οι εκτιμήσεις του bot είναι ρεαλιστικές")
            ins.append(("◎", "Αναμενόμενη vs πραγματική επιτυχία", f"Αναμενόταν {exp_:.0%}, βγήκε {act_:.0%}: {msg}."))
        d5 = [r for r in rows if r["avg_days"] is not None and not r.get("fair")]
        if d5:
            b5 = max(d5, key=lambda r: r["avg_days"])
            ins.append(("▦", "Στόχος 5 στις 7 ημέρες",
                        f"Το πιο κοντά: {CAT_NAME[b5['cat']]} · {TIER_NAME[b5['tier']]} με {b5['avg_days']:.1f}/7 ημέρες ανά εβδομάδα. Προσοχή: πολλές νίκες δεν σημαίνουν κέρδος."))
    G["more"].append("<div class='card'><h3>💡 Γενικά συμπεράσματα</h3>" + "".join(
        f"<div class='insight'><div class='ico'>{i}</div><div><b>{E(t)}</b><span>{E(d)}</span></div></div>" for i, t, d in ins) + "</div>")
    # ---- scorecards
    cards = []
    for cat in CATS:
        trs = []
        for tier in TIERS:
            r = R.get((cat, tier))
            if not r or not r["n"]:
                continue
            prog = min(1.0, r["settled"] / need)
            roi = "—" if (r["roi"] is None or r["settled"] < 5) else f"{r['roi']:+.0%}"
            hit = "—" if r["hit"] is None else f"{r['hit']:.0%}"
            pl = f"{r['profit']:+.2f}€"
            gd = "—" if r["green_days"] is None else f"{r['green_days']:.0%}"
            gw = "—" if r["green_weeks"] is None else f"{r['green_weeks']:.0%}"
            if r.get("fair"):
                ap = "—" if not r.get("avg_p") else f"{r['avg_p']:.0%}"
                be = "—" if not r.get("be_odds") else f"{r['be_odds']:.2f}"
                trs.append(f"<div class='trow' data-k='{cat}|{tier}' title='Πάτα για να δεις τα δελτία'><div><div class='nm'>{TIER_NAME[tier]}</div><div class='st'>{r['won']}✅ {r['lost']}❌ · {r['open']}⏳</div></div>"
                           f"<div><div class='st'>επιτυχία <b>{hit}</b> · αναμενόμενη <b>{ap}</b> · κέρδος από απόδοση <b>≥ {be}</b></div>"
                           f"<div class='bar2' title='{r['settled']}/{need} δελτία'><i style='width:{prog * 100:.0f}%'></i></div></div>"
                           f"<span class='badge {_verdict_badge(r['verdict'])}'>{E(r['verdict_text'])}</span></div>")
                continue
            trs.append(f"<div class='trow' data-k='{cat}|{tier}' title='Πάτα για να δεις τα δελτία'><div><div class='nm'>{TIER_NAME[tier]}</div><div class='st'>{E(tier_rule(cfg, tier, cat))}</div><div class='st'>{r['won']}✅ {r['lost']}❌ · {r['open']}⏳</div><div class='st'>πράσινες μέρες {gd} · εβδ. {gw}</div></div>"
                       f"<div><div class='st'>επιτυχία <b>{hit}</b> · ROI <b>{roi}</b> · Κ/Ζ <b class='{'pos' if r['profit'] > 0 else 'neg' if r['profit'] < 0 else ''}'>{pl}</b></div>"
                       f"<div class='bar2' title='{r['settled']}/{need} δελτία για κρίση'><i style='width:{prog * 100:.0f}%'></i></div></div>"
                       f"<span class='badge {_verdict_badge(r['verdict'])}'>{E(r['verdict_text'])}</span></div>")
        if trs:
            cards.append(f"<div class='scorecard'><h4>{E(CAT_NAME[cat])}</h4>{''.join(trs)}</div>")
    if cards:
        G["more"].append("<h4 style='margin:18px 2px 8px'>Ταμεία ανά κατηγορία και ρίσκο</h4><p class='muted' style='margin:0 2px 8px'>Εικονικά στοιχήματα· "
                   "η μπάρα δείχνει πόσο κοντά είμαστε στα δελτία που χρειάζονται για κρίση.</p><div class='sc-grid'>" + "".join(cards) + "</div>")
    # ---- γράφημα σωρευτικού Κ/Ζ
    top = sorted([r for r in rows if len(r["series"]) >= 2], key=lambda r: -len(r["series"]))[:6]
    if top:
        days = sorted({d for r in top for d, _ in r["series"]})
        ds = []
        for i, r in enumerate(top):
            m = dict(r["series"])
            last, data = None, []
            for d in days:
                last = m.get(d, last)
                data.append(last)
            ds.append({"label": f"{CAT_NAME[r['cat']]} · {TIER_NAME[r['tier']]}", "data": data, "borderColor": SERIES[i % len(SERIES)],
                       "backgroundColor": SERIES[i % len(SERIES)], "tension": .25, "pointRadius": 2, "spanGaps": True})
        G["more"].append("<div class='card'><h3>💶 Σωρευτικό κέρδος/ζημιά (€, εικονικά)</h3>" + P.chart(
            {"type": "line", "data": {"labels": [f"{d[8:10]}/{d[5:7]}" for d in days], "datasets": ds},
             "options": {"scales": {"y": {"title": {"display": True, "text": "€"}}}, "plugins": {"legend": {"position": "bottom"}}}}) + "</div>")
    # ---- γραφήματα συνόλου: ημερήσιο και σωρευτικό Κ/Ζ (όλα τα ταμεία με απόδοση πρακτορείου μαζί)
    _real = [r for r in rows if not r.get("fair") and r.get("series")]
    if _real:
        _days = sorted({d for r in _real for d, _ in r["series"]})
        _cum, _last = [], {id(r): 0.0 for r in _real}
        for d in _days:
            for r in _real:
                m = dict(r["series"])
                if d in m:
                    _last[id(r)] = m[d]
            _cum.append(round(sum(_last.values()), 2))
        _daily = [round(_cum[i] - (_cum[i - 1] if i else 0.0), 2) for i in range(len(_cum))]
        if len(_days) >= 2:
            _lab = [f"{d[8:10]}/{d[5:7]}" for d in _days]
            G["total"].insert(1, "<div class='card'><h3>📈 Πώς πάει το ταμείο μας</h3><p class='muted'>Όλα τα εικονικά δελτία μαζί. Η γραμμή είναι το σύνολο κέρδους/ζημιάς, "
                              "οι μπάρες το αποτέλεσμα κάθε ημέρας (πράσινο κέρδος, κόκκινο ζημιά).</p>" + P.chart(
                {"type": "bar", "data": {"labels": _lab, "datasets": [
                    {"type": "line", "label": "Σύνολο €", "data": _cum, "borderColor": "var(--s1)", "backgroundColor": "var(--s1)", "tension": .25, "pointRadius": 2, "order": 1},
                    {"label": "Ημέρα €", "data": _daily, "backgroundColor": ["var(--good)" if x >= 0 else "var(--bad)" for x in _daily], "order": 2}]},
                 "options": {"scales": {"y": {"title": {"display": True, "text": "€"}}}, "plugins": {"legend": {"position": "bottom"}}}}) + "</div>")
    # ---- γράφημα: αναμενόμενη vs πραγματική επιτυχία δελτίων ανά κατηγορία (όλα τα επίπεδα μαζί, κριθέντα)
    _byc = {}
    for r in rows:
        if r["settled"] and r.get("avg_p") and r["hit"] is not None:
            a = _byc.setdefault(r["cat"], [0, 0.0, 0.0])
            a[0] += r["settled"]; a[1] += r["avg_p"] * r["settled"]; a[2] += r["hit"] * r["settled"]
    _byc = {c: a for c, a in _byc.items() if a[0] >= 3}
    if _byc:
        _cs = [c for c in CATS if c in _byc]
        G["total"].insert(2, "<div class='card'><h3>🎯 Κατηγορίες: αναμενόμενη vs πραγματική επιτυχία</h3><p class='muted'>Για κάθε κατηγορία, πόσο έλεγε το bot ότι θα περάσει "
                          "και πόσο πέρασε πραγματικά (μόνο κριθέντα δελτία, όλα τα επίπεδα μαζί). Όταν η δεύτερη μπάρα είναι χαμηλότερη, το bot ήταν πολύ αισιόδοξο.</p>" + P.chart(
            {"type": "bar", "data": {"labels": [f"{CAT_NAME[c]} ({_byc[c][0]})" for c in _cs], "datasets": [
                {"label": "Αναμενόταν %", "data": [round(_byc[c][1] / _byc[c][0] * 100) for c in _cs], "backgroundColor": "var(--s1)"},
                {"label": "Βγήκε %", "data": [round(_byc[c][2] / _byc[c][0] * 100) for c in _cs], "backgroundColor": "var(--s3)"}]},
             "options": {"scales": {"y": {"min": 0, "max": 100}}, "plugins": {"legend": {"position": "bottom"}}}}, small=True) + "</div>")
    # ---- γράφημα: επιτυχία ανά αγορά (σκέλη)
    _bm = [r for r in ((st or {}).get("legs") or {}).get("by_market", []) if r.get("p") is not None and r["n"] >= 5][:8]
    if _bm:
        G["lessons"].append("<div class='card'><h3>🧩 Ποιες αγορές δουλεύουν (σκέλη)</h3><p class='muted'>Για τις πιο συχνές αγορές: τι περίμενε το bot και τι βγήκε. "
                            "Όπου η «Βγήκε» είναι πολύ κάτω από την «Αναμενόταν», το bot τη διορθώνει ή την αποφεύγει.</p>" + P.chart(
            {"type": "bar", "data": {"labels": [f"{r['key']} (n={r['n']})" for r in _bm], "datasets": [
                {"label": "Αναμενόταν %", "data": [round(r["p"] * 100) for r in _bm], "backgroundColor": "var(--s1)"},
                {"label": "Βγήκε %", "data": [round(r["hit"] * 100) for r in _bm], "backgroundColor": "var(--s3)"}]},
             "options": {"indexAxis": "y", "scales": {"x": {"min": 0, "max": 100}}, "plugins": {"legend": {"position": "bottom"}}}}, tall=True) + "</div>")
    # ---- βαθμονόμηση
    lg = (st or {}).get("legs") or {}
    bp = [r for r in lg.get("by_p", []) if r["p"] is not None]
    if bp:
        G["lessons"].append("<div class='card'><h3>🎯 Βαθμονόμηση: ό,τι λέμε, βγαίνει;</h3><p class='muted'>Αν οι μπάρες είναι ίδιες, το bot λέει "
                   "την αλήθεια. Αν το «πραγματικό» είναι χαμηλότερο, είναι υπερβολικά αισιόδοξο.</p>" + P.chart(
            {"type": "bar", "data": {"labels": [f"{r['key']} (n={r['n']})" for r in bp], "datasets": [
                {"label": "Αναμενόταν %", "data": [round(r["p"] * 100) for r in bp], "backgroundColor": "var(--s1)"},
                {"label": "Βγήκε %", "data": [round(r["hit"] * 100) for r in bp], "backgroundColor": "var(--s3)"}]},
             "options": {"scales": {"y": {"min": 0, "max": 100}}, "plugins": {"legend": {"position": "bottom"}}}}, small=True) + "</div>")
    lrn = (st or {}).get("learn")
    if lrn:
        act = [r for r in lrn if abs(r["adj"]) >= 0.5 or r.get("weak")]
        trs = "".join(f"<tr><td>{'⛔ ' if r.get('weak') else ''}{E(r['k'])}: {E(r['v'])}</td><td>{r['w']}/{r['n']}</td><td>{r['e']:.0f}</td><td>{r['z']:+.1f}</td>"
                      f"<td>{r.get('roi', 0):+.0f}%</td><td><b>{('%+.1f' % r['adj']) if abs(r['adj']) >= 0.5 else '—'}</b></td></tr>" for r in (act or lrn)[:12])
        G["lessons"].insert(0, "<div class='card'><h3>🧠 Τι έμαθε το bot από τα αποτελέσματα</h3><p class='muted'>"
                   + ("Αυτές οι διορθώσεις εφαρμόζονται ήδη στις επόμενες πιθανότητες (μονάδες %). ⛔ = αγορά που χάνει συστηματικά ως μονό (ROI αρνητικό, πολύ κάτω από το αναμενόμενο): "
                      "δεν μπαίνει πια στο Προτεινόμενο/Safe."
                      if act else "Καμία διόρθωση ακόμα: οι αποκλίσεις είναι μέσα στην τύχη. Όταν υπάρξει σαφής απόκλιση, θα εφαρμοστεί αυτόματα.")
                   + "</p><div class='tbl'><table><thead><tr><th>Χαρακτηριστικό</th><th>Νίκες/σκέλη</th><th>Αναμ.</th><th>σ</th><th>ROI μονό</th><th>Διόρθωση</th></tr></thead><tbody>"
                   + trs + "</tbody></table></div></div>")
    vs = (st or {}).get("value")
    if vs and vs.get("n"):
        f = lambda x, d=1: "—" if x is None else f"{x * 100:+.{d}f}%"
        trs = "".join(f"<tr><td>{E(str(r['m']))}<div class='muted'>{E(str(r['lb']))} @{r['o']:.2f}</div></td><td>{f(r['e'])}</td><td>{f(r['clv'])}</td>"
                      f"<td>{'✅' if r['st'] == 'won' else '❌' if r['st'] == 'lost' else '⏳'}</td></tr>" for r in vs["rows"])
        G["more"].append("<div class='card'><h3>💎 Αναζήτηση αξίας (πείραμα, δεν παίζεται)</h3><p class='muted'>Μονά στοιχήματα όπου το Stoiximan δίνει ΠΙΟ ΨΗΛΗ τιμή από τη δίκαιη του Pinnacle. "
                         "Εικονικά, 1 μονάδα το καθένα· στόχος να δούμε αν υπάρχει πραγματικό πλεονέκτημα. CLV = η τιμή μας έναντι της δίκαιης τιμής κλεισίματος Pinnacle (θετικό = καλό σημάδι). "
                         "Χρειάζονται 100+ επιλογές για συμπέρασμα.</p><div class='tiles'>"
                         f"<div class='tile'><div class='k'>Επιλογές</div><div class='v'>{vs['n']}</div></div>"
                         f"<div class='tile'><div class='k'>Κριθέντα</div><div class='v'>{vs['won']}/{vs['settled']} ✅</div></div>"
                         f"<div class='tile'><div class='k'>ROI</div><div class='v'>{f(vs['roi'], 0)}</div></div>"
                         f"<div class='tile'><div class='k'>Μέσο edge</div><div class='v'>{f(vs['edge'])}</div></div>"
                         f"<div class='tile'><div class='k'>CLV ({vs['clv_n']})</div><div class='v'>{f(vs['clv'])}</div></div></div>"
                         "<div class='tbl'><table><thead><tr><th>Επιλογή</th><th>Edge</th><th>CLV</th><th></th></tr></thead><tbody>" + trs + "</tbody></table></div></div>")
    ov = (st or {}).get("overall")
    if ov and rows:
        main = {r["cat"]: r for r in rows if r["tier"] == "balanced"}
        oth = defaultdict(int)
        for r in rows:
            if r["tier"] != "balanced":
                oth[r["cat"]] += r["settled"]
        order = [c for c in CATS if c in main and main[c]["n"]]
        trs = ""
        for c in order:
            r = main[c]; fair = r.get("fair")
            pct = min(100, round(100 * r["settled"] / need))
            roi = "—" if fair or r["roi"] is None or not r["settled"] else f"{r['roi'] * 100:+.0f}%"
            pl = "—" if fair else f"{r['profit']:+.1f}€"
            extra_n = f" <span class='muted'>(+{oth[c]} άλλα επίπεδα)</span>" if oth.get(c) else ""
            trs += (f"<tr><td>{E(CAT_NAME[c])}</td><td>{r['n']}</td><td><b>{r['settled']}</b>/{need}{extra_n}<div class='bar2'><i style='width:{pct}%'></i></div></td>"
                    f"<td>{r['won']}✅ {r['lost']}❌ {r['open']}⏳</td><td>{pl}</td><td>{roi}</td></tr>")
        hit = f"{ov['lw'] / ov['legs']:.0%}" if ov["legs"] else "—"
        expd = f"{ov['exp'] / ov['legs']:.0%}" if ov["legs"] else "—"
        tl3 = lambda k, v, c="": f"<div class='tile'><div class='k'>{k}</div><div class='v {c}'>{v}</div></div>"
        sh_txt = (f"Κρυφά (πειραματικά) δελτία που τρέχουν στο παρασκήνιο: <b>{ov['shadow_n']}</b> (κριθέντα {ov['shadow_done']}, από αυτά κερδισμένα {ov['shadow_won']}). "
                  "Δεν εμφανίζονται ως προτάσεις και δεν μετράνε στα νούμερα παραπάνω.") if ov.get("shadow_n") else ""
        G["total"].insert(0, "<div class='card'><h3>📋 Συνολική εικόνα</h3><p class='muted'>Όλα όσα έχουν παιχτεί μέχρι σήμερα, σε όλες τις κατηγορίες (εικονικά). "
                          f"Κάθε κατηγορία χρειάζεται {need} κριθέντα δελτία για να βγει συμπέρασμα.</p><div class='tiles'>"
                          + tl3("Ματς που έχουν παιχτεί", ov["matches"]) + tl3("Σκέλη που κρίθηκαν", ov["legs"])
                          + tl3("Σκέλη ✅", ov["lw"], "pos") + tl3("Σκέλη ❌", ov["ll"], "neg")
                          + tl3("Επιτυχία σκελών", hit) + tl3("Αναμενόταν", expd) + "</div>"
                          "<div class='tbl'><table><thead><tr><th>Κατηγορία</th><th>Εκδόθηκαν</th><th>Κριθέντα / στόχος</th><th>Αποτέλεσμα</th><th>Κέρδος</th><th>ROI</th></tr></thead><tbody>"
                          + trs + "</tbody></table></div>" + (f"<p class='muted' style='margin-top:10px'>{sh_txt}</p>" if sh_txt else "") + "</div>")
    wk = (st or {}).get("weekly")
    if wk and wk.get("legs"):
        from .weekly import text as _wt
        _tr = "".join(f"<tr><td>{E(n)}</td><td>{w}/{k}</td><td>{pl:+.1f}€</td></tr>" for n, k, w, pl in wk["cats"])
        _wl = "".join(f"<li>{E(k)}: {wn}/{n} (αναμ. {e:.0f})</li>" for k, n, wn, e, _ in wk["worst"])
        G["total"].insert(1 if (st or {}).get("overall") else 0,
            f"<div class='card'><h3>📆 Τελευταίες 7 ημέρες</h3><p class='muted'>{wk['from'][8:10]}/{wk['from'][5:7]} – {wk['to'][8:10]}/{wk['to'][5:7]} · {wk['matches']} ματς, {wk['legs']} σκέλη: "
            f"<b>{wk['lw']}</b> ✅ · <b>{wk['legs'] - wk['lw']}</b> ❌ · επιτυχία {wk['lw'] / wk['legs']:.0%} (αναμενόταν {wk['exp'] / wk['legs']:.0%})</p>"
            "<div class='tbl'><table><thead><tr><th>Κύρια δελτία</th><th>Πέρασαν</th><th>Κέρδος (εικονικά)</th></tr></thead><tbody>" + _tr + "</tbody></table></div>"
            + (f"<p class='muted' style='margin:10px 0 2px'>Πιο αδύναμες αγορές της εβδομάδας:</p><ul style='margin:0 0 0 18px'>{_wl}</ul>" if _wl else "") + "</div>")
    G["more"].append(_goals_card(goals))
    G["more"].append(extra_html)
    for _tid in SLIP_TABS:                    # 🗂 Κατηγορίες: τι κάνει η κάθε κατηγορία και πώς πάει ανά επίπεδο (Υψηλή/Μέση/Χαμηλή) + μαθήματα από τα λάθη
        if _tid == "combo" or not (cfg["lists"].get(_tid) or {}).get("enabled", True):
            continue
        _card = _cat_story(_tid, cfg, paper, st)
        if _tid == "nba_pts" and _card.count("δεν έχει εκδοθεί ακόμα") >= 3:
            continue
        G["cats"].append(_card)
    try:
        G["sum"].append(_summary_cards(paper))
    except Exception:
        import logging; logging.getLogger("betbot").exception("σύνοψη ανάλυσης")
    return _assemble_analysis(G)


def render_html(cfg, now, lists, cands, moves, hist_by_list, notes, clv=None, plan=None, goals=None, st=None, cidx=None, paper=None, tier_lists=None, inplay=None, health=None, matches_html=None) -> str:
    from . import crests as _cr
    _CRESTS["t"] = _cr.load(os.path.join(cfg["reports_dir"], "crests.json")) or _cr.load("docs/crests.json")
    _CRESTS["al"] = cfg.get("team_aliases") or {}
    P = Page(cfg)
    P.now = now
    tctx = {"scores": (st or {}).get("scores") or {}, "lgmap": {lg["id"]: lg.get("espn") for lg in cfg["leagues"]}, "now": now,
            "changes": (st or {}).get("changes") or {}, "acts": (st or {}).get("acts") or {}}
    today_slips = (st or {}).get("today_slips") or {}
    today_extra = (st or {}).get("today_extra") or {}

    def view(listname, current, fair=False):
        """Το δελτίο που ΚΑΤΑΓΡΑΦΕΤΑΙ στο ιστορικό σήμερα (κλειδωμένο), με ✅/❌ ανά αγώνα· αλλιώς το τωρινό (μη καταγεγραμμένο)."""
        fz = today_slips.get(listname)
        if fz:
            return {"legs": _enrich(fz["legs"], cidx, fair=fair, tctx=tctx), "total_odds": fz["total_odds"], "p_win": fz["model_prob"],
                    "p_market": None, "fair": fair, "locked": fz["created_at"], "list": listname}
        if current:
            return dict(current, legs=_enrich(current["legs"], cidx, fair=fair, tctx=tctx), fair=fair)
        return None

    def lock_note(sl):
        if sl and sl.get("locked"):
            hh = parse_iso(sl["locked"]).astimezone(ZoneInfo(cfg["timezone"])).strftime("%H:%M")
            return f"<p class='muted'>🔒 Κλειδώθηκε στις {hh} και καταγράφεται στο ιστορικό. Τα ✅/❌ ενημερώνονται καθώς τελειώνουν οι αγώνες.</p>"
        return "<p class='muted'>Δεν καταγράφεται στο ιστορικό (δεν υπήρχε κλειδωμένο δελτίο σήμερα).</p>" if sl else ""
    hist_by_list = {k: v for k, v in hist_by_list.items() if k not in ("single", "safe1") and not k.startswith("shadow_")}   # παλιά μονά: δεν παίζονται πια
    tz = cfg["timezone"]
    loc = now.astimezone(ZoneInfo(tz))
    L = cfg["lists"]
    br = cfg["bankroll"]
    n_with = len(cands["with_odds"])
    n_fair = len(cands["fair"])
    n_matches = len(cands["contexts"])

    def tab_sections(lists, sfx=""):
        sec = {}
        pd = (lambda *a, **k: "") if sfx else _picks_details       # οι πίνακες «όλες οι επιλογές (αναφορά)» μόνο μία φορά (στο κύριο επίπεδο), όχι 3 φορές
        # ⭐ Προτεινόμενο
        rec = lists["recommended"]
        _rec_view = view("recommended" + sfx, rec["slip"])
        single = rec["single"]
        intro = f"""<div class="card"><h3>Τι να περιμένεις (backtest 13 μηνών, 6.100 αγώνες)</h3><ul class="rules">
    <li>Δεν βρήκαμε τρόπο να <b>νικήσουμε την αγορά</b>: το στατιστικό μοντέλο γκολ ήταν χειρότερο από τις αποδόσεις των πρακτορείων, γι' αυτό οι πιθανότητες βγαίνουν πλέον από την αγορά.</li>
    <li>Με τους σημερινούς κανόνες (φαβορί, χωρίς Under 2.5, απόδοση έως 3.0) το ιστορικό ROI ήταν <b>≈ −0.2%</b> στην καλύτερη τιμή και <b>≈ −3%</b> στη μέση τιμή: δηλαδή περίπου «στο μηδέν» μείον την προμήθεια.</li>
    <li>Άρα ό,τι παίζεις είναι <b>ψυχαγωγία με ελεγχόμενο κόστος</b>, όχι εισόδημα. Κράτα το ταμείο και τα όριά σου. Η «Αναμενόμενη» τιμή σε κάθε δελτίο είναι η εκτίμηση κέρδους/ζημιάς ανά 1€.</li>
    <li>Ψάξε <b>την καλύτερη τιμή</b> ανάμεσα στα πρακτορεία: αξίζει ~3 μονάδες ROI. Οι τιμές εδώ είναι της αγοράς, όχι απαραίτητα του δικού σου πρακτορείου.</li></ul></div>
    <div class="card"><h3>Πλάνο εβδομάδας</h3><ul class="rules">
    <li>Ταμείο εβδομάδας: <b>{br['weekly']:.0f}€</b> · μονάδα <b>{br['unit']:.2f}€</b> · έως <b>{br['max_bets_per_day']}</b> στοιχήματα τη μέρα</li>
    <li>Stop: αν το ταμείο πέσει στα <b>{br['stop_at']:.0f}€</b>, σταματάμε για την εβδομάδα</li>
    <li>Λαχεία (30+ / 100+): <b>{br['lottery_stake']:.2f}€</b>, μία φορά τη βδομάδα</li>
    <li>Ποτέ διπλασιασμός για να «πάρουμε πίσω» τη χθεσινή μέρα</li></ul></div>""" if not sfx else ""
        sec["recommended"] = f"""
    {P.slip_block(_rec_view, '⭐ Το δελτίο που προτείνω να παίξεις', br['unit'],
                  "<p class='muted'>2–3 επιλογές, μόνο όσες περνούν όλους τους κανόνες (φόρμα, απουσίες, κινήσεις αποδόσεων, το πολύ 1 μπάσκετ).</p>" + lock_note(_rec_view))}
    <details class="card"><summary><b>Τι να περιμένεις</b> <span class="muted">· backtest, πλάνο εβδομάδας</span></summary>{intro}</details>
    """ if not sfx else f"""
    {P.slip_block(_rec_view, '⭐ Το δελτίο που προτείνω να παίξεις', br['unit'], lock_note(_rec_view))}
    """

        _mo = view("morning" + sfx, (lists.get("morning") or {}).get("slip"))
        sec["morning"] = (P.slip_block(_mo, "☀️ Πρωινό δελτίο", br["unit"],
                                       "<p class='muted'>Μόνο αγώνες που ξεκινούν 10:00–17:00 (ώρα Ελλάδας), με τουλάχιστον 3 πολύ σίγουρα σκέλη (≥75%, επιβεβαιωμένα από Pinnacle). "
                                       "Αν δεν υπάρχουν αρκετά τέτοια σκέλη, δεν βγαίνει δελτίο. Για όποιον θέλει να παίξει νωρίς.</p>" + lock_note(_mo))
                          if _mo else "<div class='card'><h3>☀️ Πρωινό δελτίο</h3><p class='muted'>Σήμερα δεν υπάρχουν αρκετά πολύ σίγουρα σκέλη στους αγώνες 10:00–17:00· δεν δίνουμε δελτίο.</p></div>")
        sl_safe = view("safe" + sfx, lists["safe"].get("slip"))
        sec["safe"] = (P.slip_block(sl_safe, "Safe δελτίο", br["unit"],
                                    "<p class='muted'>Οι πιο πιθανές επιλογές της ημέρας σε ΕΝΑ δελτίο (χαμηλές αποδόσεις, υψηλή πιθανότητα ανά επιλογή).</p>" + lock_note(sl_safe))
                       + pd(P, lists["safe"]["picks"], "Όλες οι σίγουρες επιλογές (αναφορά)"))
        _v = view("x10" + sfx, lists["x10"]["slip"])
        sec["x10"] = P.slip_block(_v, f"🎯 Δελτίο {L['x10']['min_total']:.0f}+", br["lottery_stake"], _lot_note(lists["x10"]["slip"]) + lock_note(_v))
        _v = view("x30" + sfx, lists["x30"]["slip"])
        sec["x30"] = P.slip_block(_v, f"🔥 Δελτίο {L['x30']['min_total']:.0f}+", br["lottery_stake"], _lot_note(lists["x30"]["slip"]) + lock_note(_v))
        _v = view("top2" + sfx, lists["top2"]["slip"])
        sec["top2"] = P.slip_block(_v, "🎯 Top2 (2 πιο δυνατά παιχνίδια)", br["unit"], lock_note(_v))
        _v = view("best" + sfx, lists["best"]["slip"])
        _bs = _v
        _bn = (f"<p class='muted'>Πιθανότητα να βγει ολόκληρο το δελτίο: ~{_bs['p_win'] * 100:.0f}% ({len(_bs['legs'])} σκέλη). "
               f"Σκέλη με τιμή ≥ δίκαιη Pinnacle: {sum(1 for l in _bs['legs'] if l.get('pin_ok'))}/{len(_bs['legs'])}. Κάθε σκέλος μετριέται και ως μονό στο παρασκήνιο.</p>") if _bs else ""
        sec["best"] = P.slip_block(_v, "💪 Τα πιο δυνατά (όλα τα δυνατά σκέλη της ημέρας)", br["lottery_stake"], _bn + lock_note(_v))
        _v = view("duo" + sfx, lists["duo"]["slip"])
        sec["duo"] = P.slip_block(_v, "🎲 Δίδυμο 5–10 (2 αγώνες)", br["lottery_stake"], _lot_note(lists["duo"]["slip"]) + lock_note(_v))
        _v = view("x100" + sfx, lists["x100"]["slip"])
        sec["x100"] = P.slip_block(_v, f"🎰 Λαχείο {L['x100']['min_total']:.0f}+", br["lottery_stake"], _lot_note(lists["x100"]["slip"]) + lock_note(_v))
        ov = lists["overs"]
        _ov = view("overs" + sfx, ov["slip"])
        sec["overs"] = (P.slip_block(_ov, "Over δελτίο (γκολ)", br["unit"], lock_note(_ov))
                        + pd(P, ov["picks"], "Όλες οι επιλογές γκολ (αναφορά)"))
        bt = lists.get("btts") or {"slip": None, "picks": []}
        _bt = view("btts" + sfx, bt["slip"])
        sec["btts"] = (P.slip_block(_bt, "BTTS δελτίο (και οι δύο σκοράρουν)", br["unit"],
                                    "<p class='muted'>Επιλογές «και οι δύο ομάδες σκοράρουν» (ή όχι), με πιθανότητα από την αγορά (Pinnacle όπου υπάρχει). "
                                    "Νέα κατηγορία χωρίς backtest· παρακολουθείται ως εικονικό ταμείο.</p>" + lock_note(_bt))
                       + pd(P, bt["picks"], "Όλες οι επιλογές BTTS (αναφορά)"))
        npt = lists.get("nba_pts") or {"slip": None, "picks": []}
        _np = view("nba_pts" + sfx, npt["slip"])
        sec["nba_pts"] = (P.slip_block(_np, "🏀 Πόντοι παικτών NBA", br["unit"],
                                       "<p class='muted'>⚠️ ΠΕΙΡΑΜΑΤΙΚΟ — μόνο εικονικά χρήματα. Πιθανότητα από το Pinnacle (κύρια γραμμή) και προσέγγιση για τις υπόλοιπες γραμμές· "
                                       "τα props έχουν μεγάλο περιθώριο και δεν υπάρχει backtest. Μην παίξεις πραγματικά χρήματα πριν κριθούν 30 δελτία.</p>" + lock_note(_np))
                         + pd(P, npt["picks"], "Όλες οι επιλογές πόντων (αναφορά)"))
        for lid, title, what in (("corners", "🚩 Κόρνερ", "κόρνερ"), ("cards", "🟨 Κάρτες", "κάρτες"),
                                 ("throw_ins", "↔️ Πλάγια", "πλάγια"), ("players", "👤 Παίκτες", "παίκτες")):
            x = lists[lid]
            note = ("<p class='muted'>Όπου γράφει «παίξ' το αν ≥», δεν βρήκαμε απόδοση: είναι η ελάχιστη απόδοση που "
                    "κάνει την επιλογή να αξίζει. Αν το πρακτορείο σου δίνει λιγότερα, την αφήνεις.</p>")
            if lid == "players":
                note += "<p class='muted'>⚠️ Παίκτες: παίζεις ΜΟΝΟ αφού βγει η ενδεκάδα (~1 ώρα πριν).</p>"
            if lid == "throw_ins":
                note += "<p class='muted'>Τα πλάγια έρχονται μόνο από το Sofascore. Αν σήμερα δεν απάντησε, η λίστα μένει άδεια (δες ⚙️ Πηγές).</p>"
            cur = x.get("slip")
            fz_name = (("fair_" + lid) if (today_slips.get("fair_" + lid + sfx) or (cur and cur.get("fair"))) else lid) + sfx
            sl = view(fz_name, cur, fair=fz_name.startswith("fair_"))
            if sl and sl.get("fair"):
                slip_html = P.slip_block(sl, f"{title}: δελτίο", None,
                                         "<p class='muted'>Δεν βρέθηκε απόδοση πρακτορείου: η «Συνολική απόδοση» είναι η ΕΛΑΧΙΣΤΗ για να αξίζει. "
                                         "Παίζεις μόνο αν το πρακτορείο σου δίνει τουλάχιστον τόση.</p>" + lock_note(sl))
            elif sl:
                slip_html = P.slip_block(sl, f"{title}: δελτίο", br["unit"], lock_note(sl))
            else:
                slip_html = ("<div class='card'><h3>" + E(title) + ": δελτίο</h3><p class='muted'>Σήμερα δεν υπάρχουν αρκετές "
                             "επιλογές για δελτίο σε αυτή την κατηγορία.</p></div>")
            body = slip_html + f"<div class='card'><h3>{title}: οδηγίες</h3>{note}</div>" + pd(P, x["picks"], f"Όλες οι επιλογές {what} (αναφορά)")
            sec[lid] = body
        # «Επιπλέον δελτίο»: βγήκε αργότερα μέσα στην ημέρα, με άλλους αγώνες, και περνά όλα τα όρια της κατηγορίας
        for tid in ("recommended", "top2", "best", "safe", "x10", "x30", "x100", "duo", "overs", "btts", "nba_pts"):
            for k, fz in enumerate(today_extra.get(tid + sfx, []), 2):
                st_ = br["lottery_stake"] if tid in ("x10", "x30", "x100", "duo", "best") else br["unit"]
                ex = {"legs": _enrich(fz["legs"], cidx, fair=False, tctx=tctx), "total_odds": fz["total_odds"], "p_win": fz["model_prob"],
                      "p_market": None, "fair": False, "locked": fz["created_at"], "list": f"{tid}{sfx}+{k}"}
                hh = parse_iso(fz["created_at"]).astimezone(ZoneInfo(cfg["timezone"])).strftime("%H:%M")
                _carried = str(fz["slip_id"]).split("#")[0] != str((st or {}).get("today"))
                sec[tid] = sec[tid] + P.slip_block(ex, (f"📅 Δελτίο που εκδόθηκε {str(fz['slip_id']).split('#')[0][8:10]}/{str(fz['slip_id']).split('#')[0][5:7]} ({hh}) και παίζεται σήμερα" if _carried else f"➕ Επιπλέον δελτίο ({hh})"), st_,
                                                    "<p class='muted'>Βγήκε αργότερα μέσα στην ημέρα, με άλλους αγώνες από το κύριο δελτίο, και περνά όλα τα όρια της κατηγορίας. "
                                                    "Δεν είναι μέρος του πλάνου των 3€ — παίξ' το μόνο αν θες.</p>")

        return sec

    sec = tab_sections(lists)
    sec["check"] = _check_html()
    sec_t = {t: tab_sections(tier_lists[t], suf) for t, suf in (('strong', '~s'), ('bold', '~b')) if tier_lists and t in tier_lists}

    # 📉 Κινήσεις
    drops, rises = moves

    def mv_rows(rows):
        if not rows:
            return "<p class='muted'>Καμία σημαντική κίνηση ακόμα. Χρειάζονται τουλάχιστον 2 λήψεις αποδόσεων (το bot τρέχει πρωί και απόγευμα).</p>"
        from .selector import label as lab
        trs = "".join(
            f"<tr><td class='n'>{_when(r['match']['kickoff'], tz)}</td><td>{E(r['match']['home'])} – {E(r['match']['away'])}"
            f"<br><span class='muted'>{E(r['league_name'])}</span></td>"
            f"<td>{E(lab(r['market'], r['selection'], r['line'], r['match']['home'], r['match']['away']))}</td>"
            f"<td class='n'>{r['open']:.2f} → <b>{r['now']:.2f}</b></td>"
            f"<td class='n'><span class='mv {'dn' if r['pct'] < 0 else 'up'}'>{'▼' if r['pct'] < 0 else '▲'}{abs(r['pct']) * 100:.0f}%</span></td></tr>"
            for r in rows)
        return ("<div class='tbl'><table><thead><tr><th>Ώρα</th><th>Αγώνας</th><th>Επιλογή</th><th>Απόδοση</th><th>Κίνηση</th>"
                f"</tr></thead><tbody>{trs}</tbody></table></div>")
    top = (drops[:8] + rises[:8])
    mv_chart = P.chart({
        "type": "bar",
        "data": {"labels": [f"{r['match']['home'][:10]}–{r['match']['away'][:10]} {r['selection']}" for r in top],
                 "datasets": [{"label": "Μεταβολή απόδοσης %", "data": [round(r["pct"] * 100, 1) for r in top],
                               "backgroundColor": ["var(--s1)" if r["pct"] < 0 else "var(--s2)" for r in top]}]},
        "options": {"indexAxis": "y", "plugins": {"legend": {"display": False}},
                    "scales": {"x": {"title": {"display": True, "text": "% από την αρχική απόδοση (αρνητικό = πέφτει)"}}}},
    }) if top else ""
    sec["moves"] = _changes_card((st or {}).get("changes")) + f"""<div class="card"><h3>📉 Τι σημαίνουν οι κινήσεις</h3>
<p class="muted">Απόδοση που <b>πέφτει</b> = μπαίνουν λεφτά ή η αγορά έμαθε κάτι (ενδεκάδα, τραυματισμός). Συχνά είναι «έξυπνα» λεφτά.
Απόδοση που <b>ανεβαίνει</b> = η αγορά πάει κόντρα. Το bot βγάζει αυτόματα από το Προτεινόμενο ό,τι ανεβαίνει πάνω από
{cfg['rules']['max_drift_against'] * 100:.0f}%.</p>{mv_chart}</div>
<div class="card"><h3>▼ Πέφτουν (μπαίνουν λεφτά)</h3>{mv_rows(drops)}</div>
<div class="card"><h3>▲ Ανεβαίνουν (η αγορά πάει κόντρα)</h3>{mv_rows(rises)}</div>"""

    # 📊 Ιστορικό ανά λίστα
    rows, curves = [], []
    for lid, h in sorted(hist_by_list.items(), key=lambda kv: list(LIST_NAMES).index(kv[0]) if kv[0] in LIST_NAMES else 99):
        if not h["n"] and not h["open"]:
            continue
        rows.append(f"<tr><td>{E(LIST_NAMES.get(lid, lid))}</td><td class='n'>{h['n']}</td><td class='n'>{h['won']}</td>"
                    f"<td class='n'>{_pct(h['won'] / h['n']) if h['n'] else '—'}</td>"
                    f"<td class='n'>{_pct(h['leg_hit']) if h['leg_hit'] is not None else '—'}</td>"
                    f"<td class='n {'pos' if h['pl'] >= 0 else 'neg'}'>{h['pl']:+.2f}</td>"
                    f"<td class='n {'pos' if h['roi'] >= 0 else 'neg'}'>{h['roi'] * 100:+.0f}%</td><td class='n'>{h['open']}</td></tr>")
        if h["curve"] and lid in ("recommended", "top2", "best", "single", "x10", "x30", "x100", "duo", "overs", "btts", "safe1"):
            curves.append((lid, h["curve"]))
    hist_chart = ""
    if curves:
        labels = sorted({p["x"] for _, c in curves for p in c})
        ds = []
        for i, (lid, c) in enumerate(curves[:8]):
            m = {p["x"]: p["y"] for p in c}
            last, data = 0.0, []
            for x in labels:
                last = m.get(x, last)
                data.append(last)
            ds.append({"label": LIST_NAMES.get(lid, lid), "data": data, "borderColor": SERIES[i], "backgroundColor": SERIES[i],
                       "borderWidth": 2, "pointRadius": 0, "tension": 0})
        hist_chart = "<div class='card'><h3>Σωρευτικό κέρδος/ζημιά ανά λίστα (μονάδες)</h3>" + P.chart(
            {"type": "line", "data": {"labels": labels, "datasets": ds},
             "options": {"scales": {"y": {"title": {"display": True, "text": "μονάδες"}}}}}) + "</div>"
    daysum_html = _day_summary_html(today_slips, cidx, tctx)
    _early = (not cfg.get("_demo")) and 6 <= now.astimezone(ZoneInfo(cfg["timezone"])).hour < int((cfg.get("slip") or {}).get("main_from_hour", 9))
    _banner = ("<div class='card'><p>⏳ <b>Πρωινή φάση:</b> τώρα βγαίνουν μόνο τα ☀️ πρωινά δελτία. Τα υπόλοιπα της ημέρας (Προτεινόμενο, Safe, Over κ.λπ.) βγαίνουν "
               f"από τις {int((cfg.get('slip') or {}).get('main_from_hour', 9)):02d}:00, με πιο φρέσκες αποδόσεις.</p></div>") if _early else ""
    _dash = _today_dashboard(today_slips, cidx, tctx, loc, n_matches, cfg)
    try:
        from . import matchpage as _mp
        sec["matches"] = (matches_html or "<div class='card'><p class='muted'>Η ανάλυση αγώνων δεν είναι διαθέσιμη αυτή τη στιγμή.</p></div>") + f"<script>{_mp.JS}</script>"
    except Exception:
        sec["matches"] = "<div class='card'><p class='muted'>Η ανάλυση αγώνων δεν είναι διαθέσιμη αυτή τη στιγμή.</p></div>"
    sec["today"] = (_banner + _hero_html(plan, cfg, loc, n_matches, n_with, paper) + _plan_html(P, plan, cfg, tz, cidx, tctx) + _budget_html(plan, cfg) + _dash + daysum_html + '<div class="livestat" id="livestat"></div>' + _alternatives_html(P, lists, plan, cfg, cidx, tctx, view)
                    + _lottery_html(P, lists, cfg, cidx, tctx, view))
    from .stats import TAB_LIST
    ydays = {tid: _yesterday_card(st, lname) for tid, lname in TAB_LIST.items() if tid in sec}
    _details = ("<details class='card'><summary><b>🔎 Αναλυτικοί πίνακες</b> <span class='muted'>· όλα τα νούμερα αναλυτικά</span></summary>"
                + _ledger_html(paper) + _fair_card((st or {}).get("fair_est")) + _history_stats_html(st) + "<div class='card'><h3>📊 Κ/Ζ ανά λίστα (σε μονάδες)</h3><p class='muted'>Όλες οι λίστες καταγράφονται «στα χαρτιά» "
                      "με 1 μονάδα, για να βλέπουμε ποια δουλεύει. Χρειάζονται 4–6 εβδομάδες για σοβαρό συμπέρασμα. "
                      "«Επιτυχία επιλογών» = πόσες μεμονωμένες επιλογές βγήκαν.</p>"
                      + ("<div class='tbl'><table><thead><tr><th>Λίστα</th><th>Κλεισμένα</th><th>Κέρδισαν</th><th>%</th>"
                         "<th>Επιτυχία επιλογών</th><th>Κ/Ζ</th><th>ROI</th><th>Ανοιχτά</th></tr></thead><tbody>"
                         + "".join(rows) + "</tbody></table></div>" if rows else "<p class='muted'>Δεν υπάρχει ακόμα ιστορικό.</p>")
                      + "</div>" + hist_chart + _clv_card(clv) + "</details>")
    sec["analysis"] = _analysis_html(P, cfg, paper, st, goals, clv, _details)
    sec["live"] = _live_html(inplay)
    sec["builder"] = _builder_html((st or {}).get("builder"), (st or {}).get("builder_sum"), cfg)
    sec["calendar"] = _calendar_html(st, tctx["lgmap"]) or "<div class='card'><p class='muted'>Το ημερολόγιο θα γεμίσει με τα πρώτα δελτία.</p></div>"

    # ⚙️ Πηγές + κανόνες
    rr = cfg["rules"]
    sec["sources"] = (_health_card(health) + "<div class='card'><h3>Κατάσταση πηγών (σημερινή εκτέλεση)</h3><div class='tbl'><table><tbody>"
                      + "".join(f"<tr><td>{'✅' if ok else '⚠️'} {E(n)}</td><td class='muted'>{E(msg)}</td></tr>" for n, ok, msg in notes)
                      + "</tbody></table></div></div>"
                      + f"""<div class="card"><h3>Κανόνες που εφαρμόζονται (από τα λάθη μας)</h3><ul class="rules">
<li>Όχι «νίκη» σε ομάδα με λιγότερους από {rr['min_ppg_for_win']} β/ματς στα 5 τελευταία (Atalanta, 05/11)</li>
<li>Όχι Over/GG όταν μια ομάδα έχει ≥{rr['max_absences']} απουσίες ή ≥{rr['max_attack_absences']} στην επίθεση (Leverkusen, 05/11)</li>
<li>Μπάσκετ: το πολύ 1 σκέλος στο Προτεινόμενο· όχι γηπεδούχος κάτω από {rr['basket_min_ml_odds_safe']} ως «safe» (Efes/Hapoel/ASVEL, 05/11)</li>
<li>Παίκτες μόνο με επίσημη ενδεκάδα (Pavlidis πάγκος, 05/11)</li>
<li>Έξω από Προτεινόμενο/Safe ό,τι η απόδοσή του ανεβαίνει ≥{rr['max_drift_against'] * 100:.0f}%</li>
<li>Κάθε αγώνας το πολύ μία φορά σε κάθε δελτίο · το πολύ {cfg['selection']['max_legs_per_league']} επιλογές από την ίδια διοργάνωση</li>
</ul></div>""")

    TIER_META = [("strong", "Υψηλή πιθανότητα", "πιο σίγουρο"), ("balanced", "Μέση πιθανότητα", "η προεπιλογή"),
                 ("bold", "Χαμηλή πιθανότητα", "τολμηρό")]
    if sec_t:
        for tid in SLIP_TABS:
            if tid not in sec:
                continue
            panes = [("balanced", sec[tid])] + [(t, sec_t[t][tid]) for t in ("strong", "bold") if t in sec_t and tid in sec_t[t]]
            # 1/12/2026 (αίτημα χρήστη): ξανά επιλογέας επιπέδου (Υψηλή/Μέση/Χαμηλή) όπως πριν, με πιο όμορφο σχεδιασμό: κάθε κουμπί δείχνει κανόνα, δελτία σήμερα και ιστορικό
            dflt = (cfg.get("ui") or {}).get("default_tier", "strong")
            if dflt not in dict(panes):
                dflt = "balanced"
            from .stats import TAB_LIST
            _cat = TAB_LIST.get(tid, tid)
            _rows = {r["tier"]: r for r in (paper or {}).get("rows", []) if r["cat"] == _cat}
            pm = dict(panes)

            def _short_rule(t):
                parts = [x for x in (tier_rule(cfg, t, tid) or "").split(" · ") if not x.startswith("ποντάρισμα")]
                return " · ".join(x.replace("σκέλη ", "").replace("απόδοση ", "") for x in parts)

            def _btn(t, n, d):
                nslip = pm[t].count('class="card slip"')
                today = (f"<b class='tc'>{nslip}</b> σήμερα" if nslip else "<span class='tc0'>—</span> σήμερα")
                r = _rows.get(t)
                rec = f"<span class='rw'>✅{r['won']}</span> <span class='rl'>❌{r['lost']}</span>" if r and (r["won"] or r["lost"]) else "<span class='muted'>χωρίς ιστορικό</span>"
                first, _, rest = n.partition(" ")
                return (f"<button data-tier='{t}' aria-pressed='{str(t == dflt).lower()}'><i class='dot d-{t}'></i>"
                        f"<strong>{E(first)}</strong><small>{E(rest)}</small><span class='rule'>{E(_short_rule(t) or d)}</span>"
                        f"<em>{today}</em><em class='rec'>{rec}</em></button>")
            _desc = CAT_DESC.get(tid, "")
            from .paper import CAT_NAME as _CN
            head = (f"<div class='cathead'><b>{E(_CN.get(_cat, tid))}</b><span>{E(_desc)}</span></div>") if _desc else ""
            bar = head + ("<div class='tiersel' role='group' aria-label='Επίπεδο ρίσκου'>" + "".join(_btn(t, n, d) for t, n, d in TIER_META if t in pm) + "</div>")
            sec[tid] = bar + "".join(f"<div class='tierpane' data-tier='{t}'{'' if t == dflt else ' hidden'}>{h}</div>" for t, h in panes)
    for tid, h in ydays.items():       # «Χθες» κάτω από το σημερινό δελτίο, εκτός των επιπέδων ρίσκου
        sec[tid] = sec[tid] + h
    LAZY = ("analysis", "check")       # βαριές καρτέλες: το περιεχόμενό τους μπαίνει σε <template> και «χτίζεται» μόλις τις ανοίξεις (πιο γρήγορο άνοιγμα της σελίδας)
    body = "".join((f"<section class='tab' id='t-{tid}' role='tabpanel' data-lazy='1'><template>{sec.get(tid, '')}</template></section>" if (tid in LAZY and i != 0)
                    else f"<section class='tab{' on' if i == 0 else ''}' id='t-{tid}' role='tabpanel'>{sec.get(tid, '')}</section>")
                   for i, (tid, _) in enumerate(TABS))
    names = dict(TABS)
    bar_html = "".join(
        f"<button data-g='{gid}' aria-selected='{str(i == 0).lower()}'><svg viewBox='0 0 24 24'><path d='{ico}'/></svg>{lab}</button>"
        for i, (gid, lab, ico, _t) in enumerate(GROUPS))
    _off = {t for t in SLIP_TABS if not ((cfg.get("lists") or {}).get(t) or {}).get("enabled", True)}      # κλειστές λίστες: χωρίς καρτέλα
    chips_html = "".join(
        f"<div class='chipnav' id='cn-{gid}' hidden>" + "".join(f"<button data-t='{t}' aria-selected='false'>{E(plain(names[t]))}</button>" for t in tabs if t not in _off) + "</div>"
        for gid, _l, _i, tabs in GROUPS if len([t for t in tabs if t not in _off]) > 1)
    tabs_html = ""
    js = json.dumps([[cid, c] for cid, c in P.charts], ensure_ascii=False)
    return calm(f"""<!doctype html><html lang="el"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>BetBot Δελτίο</title>
<link rel="manifest" href="manifest.webmanifest"><link rel="apple-touch-icon" href="icon-192.png"><meta name="theme-color" content="#0f172a">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="BetBot">
<meta name="generated" content="{iso(now)}"><style>{CSS}{EXTRA_CSS}{_help.CSS}</style></head><body><main>
<header class="appbar"><div class="logo">B</div><div class="t"><b>BetBot</b><span>{GR_DAYS[loc.weekday()]} {loc:%d/%m} · ενημέρωση {loc:%H:%M}</span></div>
<button type="button" id="helpbtn" class="helpbtn" aria-label="Βοήθεια: τι σημαίνει κάθε όρος;" title="Τι σημαίνει κάθε όρος;">?</button><a class="pill live" href="live.html"><i></i>Live</a></header>
<div id="stale" class="banner" hidden></div>{('<div class="banner warn">' + E((st or {}).get("quota_warn")) + '</div>') if (st or {}).get("quota_warn") else ""}
{"<div class='warn' style='border-left-color:var(--bad);margin-bottom:8px'><b>DEMO</b> – φανταστικές ομάδες και παίκτες, μόνο για να δεις πώς δουλεύει η σελίδα. Δεν είναι πραγματικό δελτίο.</div>" if cfg.get("_demo") else ""}
{chips_html}{body}
<div class="livestat" id="espnchk"></div>
<p class="disclaimer">Στατιστική εκτίμηση, όχι εγγύηση. Ακόμα και οι «σίγουρες» επιλογές χάνουν περίπου 1 στις 3–4 φορές. Εικονικά στοιχήματα (paper trading) μέχρι να αποδειχθεί ότι υπάρχει πλεονέκτημα.</p></main>
<nav class="bar" role="tablist">{bar_html}</nav>
{_help.help_html()}
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
<script>
(function(){{
 const CH = {js};
 const cs = getComputedStyle(document.documentElement);
 const v = s => (typeof s==='string' && s.startsWith('var(')) ? cs.getPropertyValue(s.slice(4,-1)).trim() : s;
 const fix = o => {{ if(Array.isArray(o)) return o.map(fix); if(o && typeof o==='object'){{ for(const k in o) o[k]=fix(o[k]); return o; }} return v(o); }};
 const drawn = {{}};
 function drawIn(root){{
   if(!window.Chart){{ document.querySelectorAll('.chart').forEach(e => e.style.display='none'); return; }}
   Chart.defaults.color = v('var(--ink2)'); Chart.defaults.borderColor = v('var(--grid)');
   Chart.defaults.font.family = 'system-ui,-apple-system,"Segoe UI",sans-serif';
   Chart.defaults.maintainAspectRatio = false;
   Chart.defaults.elements.bar.borderRadius = 4; Chart.defaults.elements.bar.borderSkipped = 'start';
   Chart.defaults.elements.line.borderWidth = 2; Chart.defaults.elements.point.radius = 3; Chart.defaults.elements.point.borderColor = v('var(--surface)');
   Chart.defaults.elements.bar.borderColor = v('var(--surface)'); Chart.defaults.elements.bar.borderWidth = 2;
   Chart.defaults.plugins.legend.labels.usePointStyle = true; Chart.defaults.plugins.legend.labels.boxWidth = 8;
   Chart.defaults.interaction = {{mode: 'index', intersect: false}};
   Chart.defaults.plugins.tooltip.backgroundColor = v('var(--ink)'); Chart.defaults.plugins.tooltip.titleColor = v('var(--plane)'); Chart.defaults.plugins.tooltip.bodyColor = v('var(--plane)');
   Chart.defaults.scale.grid.drawTicks = false;
   for (const [id, cfg] of CH) {{
     const el = document.getElementById(id);
     if(!el || drawn[id] || !root.contains(el)) continue;
     const det = el.closest('details');
     if (det && !det.open) {{ det.addEventListener('toggle', () => {{ if(det.open && !drawn[id]){{ drawn[id]=new Chart(el, fix(cfg)); }} }}, {{once:false}}); continue; }}
     drawn[id] = new Chart(el, fix(cfg));
   }}
 }}
 const GR = {json.dumps({gid: list(tabs) for gid, _l, _i, tabs in GROUPS})};
 const grpOf = t => Object.keys(GR).find(g => GR[g].indexOf(t) >= 0);
 const barBtns = document.querySelectorAll('.bar button'), chipBtns = document.querySelectorAll('.chipnav button');
 let lastIn = {{}};
 function mat(s){{                    // υλοποίηση «τεμπέλικης» καρτέλας: αντιγραφή από το <template> + επανεκκίνηση των inline scripts
   if(!s || !s.dataset.lazy) return;
   delete s.dataset.lazy;
   const tpl = s.querySelector(':scope > template'); if(!tpl) return;
   const frag = tpl.content.cloneNode(true);
   frag.querySelectorAll('script').forEach(o => {{ if(o.type && o.type !== 'text/javascript') return; const n = document.createElement('script'); n.textContent = o.textContent; o.replaceWith(n); }});
   tpl.remove(); s.appendChild(frag);
 }}
 function show(t){{
   const g = grpOf(t); lastIn[g] = t;
   barBtns.forEach(b => b.setAttribute('aria-selected', String(b.dataset.g===g)));
   document.querySelectorAll('.chipnav').forEach(c => c.hidden = (c.id !== 'cn-'+g));
   chipBtns.forEach(b => b.setAttribute('aria-selected', String(b.dataset.t===t)));
   document.querySelectorAll('.tab').forEach(s => s.classList.toggle('on', s.id==='t-'+t));
   const s = document.getElementById('t-'+t); mat(s); if(s) drawIn(s);
   window.scrollTo({{top:0}});
   try {{ localStorage.setItem('betbot_tab', new Date().toDateString() + '|' + t); }} catch(e) {{}}
 }}
 function setTier(t){{
   document.querySelectorAll('.tierpane').forEach(p => p.hidden = (p.dataset.tier !== t));
   document.querySelectorAll('.tiersel button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.tier === t)));
   try {{ localStorage.setItem('betbot_tier2', t); }} catch(e) {{}}
 }}
 document.querySelectorAll('.tiersel button').forEach(b => b.addEventListener('click', () => setTier(b.dataset.tier)));
 try {{ const t = localStorage.getItem('betbot_tier2'); if (t && document.querySelector('.tierpane[data-tier="'+t+'"]')) setTier(t); }} catch(e) {{}}
 const firstWithSlip = g => (GR[g] || []).find(t => document.querySelector('#t-' + t + ' .card.slip')) || GR[g][0];     // στα Δελτία ανοίγει η πρώτη κατηγορία που ΕΧΕΙ δελτίο
 barBtns.forEach(b => b.addEventListener('click', () => show(lastIn[b.dataset.g] || (b.dataset.g === 'slips' ? firstWithSlip('slips') : GR[b.dataset.g][0]))));
 chipBtns.forEach(b => b.addEventListener('click', () => show(b.dataset.t)));
 let start = 'today';      // κάθε νέα μέρα ανοίγει στο πλάνο· η μνήμη καρτέλας ισχύει μόνο μέσα στην ίδια μέρα
 try {{ const v = (localStorage.getItem('betbot_tab') || '').split('|'); if (v[0] === new Date().toDateString() && document.getElementById('t-'+v[1])) start = v[1]; }} catch(e) {{}}
 show(start);
}})();
</script>
<script>{CORE_JS}</script>
<script>{INDEX_JS}</script></body></html>""")


# ---------------------------------------------------------------- ΙΣΤΟΡΙΚΟ
def history_by_list(slips):
    by = defaultdict(list)
    for s in slips:
        by[s.get("list_name") or "recommended"].append(s)
    out = {}
    for lid, ss in by.items():
        settled = [s for s in ss if s["status"] in ("won", "lost")]
        staked = sum(s["stake"] for s in settled)
        ret = sum(s["payout"] for s in settled)
        cum, curve = 0.0, []
        for s in settled:
            cum += s["payout"] - s["stake"]
            curve.append({"x": s["created_at"][:10], "y": round(cum, 2)})
        legs = [l for s in ss for l in s["legs"] if l.get("result") in ("won", "lost")]
        out[lid] = {"n": len(settled), "won": sum(1 for s in settled if s["status"] == "won"),
                    "pl": ret - staked, "roi": (ret - staked) / staked if staked else 0.0,
                    "leg_hit": sum(1 for l in legs if l["result"] == "won") / len(legs) if legs else None,
                    "curve": curve, "open": sum(1 for s in ss if s["status"] == "open")}
    return out


# ---------------------------------------------------------------- EMAIL
def slip_png(sl) -> bytes:
    labels = [f"{l['home'][:12]}–{l['away'][:12]}\n{l['label'][:30]}" for l in sl["legs"]]
    fig, ax = plt.subplots(figsize=(7.5, 0.75 * len(labels) + 1.2), dpi=130)
    y = range(len(labels))
    ax.barh([i - 0.2 for i in y], [l["p_model"] * 100 for l in sl["legs"]], height=0.36, color=BLUE, label="Μοντέλο")
    ax.barh([i + 0.2 for i in y], [(l["p_market"] or 0) * 100 for l in sl["legs"]], height=0.36, color=ORANGE, label="Αγορά")
    ax.set_yticks(list(y)); ax.set_yticklabels(labels, fontsize=8); ax.invert_yaxis()
    ax.set_xlim(0, 100); ax.set_xlabel("Πιθανότητα %", color="#52514e")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="x", color="#e1e0d9", lw=0.8); ax.set_axisbelow(True)
    ax.legend(loc="lower right", frameon=False, fontsize=8)
    fig.tight_layout()
    buf = io.BytesIO(); fig.savefig(buf, format="png"); plt.close(fig)
    return buf.getvalue()


def render_email(cfg, now, lists, page_url=None):
    tz = cfg["timezone"]
    imgs, blocks = {}, []

    def table(legs):
        return ("<table cellpadding='6' style='border-collapse:collapse;font-size:14px'>"
                "<tr style='color:#52514e'><th align='left'>Ώρα</th><th align='left'>Αγώνας</th><th align='left'>Επιλογή</th>"
                "<th>Απόδ.</th><th>p</th></tr>" + "".join(
                    f"<tr><td>{_when(l['kickoff'], tz)}</td><td>{E(l['home'])} – {E(l['away'])}</td>"
                    f"<td>{E(l['label'])}</td><td align='right'><b>{l['odds']:.2f}</b></td><td align='right'>{_pct(l['p'])}</td></tr>"
                    for l in legs) + "</table>")
    for lid, title in (("recommended", "⭐ Προτεινόμενο"), ("x10", "🎯 10+"), ("x30", "🔥 30+"), ("x100", "🎰 100+")):
        sl = lists[lid]["slip"]
        if not sl:
            continue
        cid = f"img_{lid}"
        if lid == "recommended":
            imgs[cid] = slip_png(sl)
        blocks.append(f"<h3 style='margin:18px 0 6px'>{title} · απόδοση {sl['total_odds']:.2f} · "
                      f"εκτ. πιθανότητα {sl['p_win'] * 100:.1f}%</h3>" + table(sl["legs"])
                      + (f"<img src='cid:{cid}' style='max-width:100%'>" if cid in imgs else ""))
    single = lists["recommended"]["single"]
    if single:
        blocks.insert(1, "<h3 style='margin:18px 0 6px'>⭐ Μονό της ημέρας</h3>" + table([single]))
    link = f"<p><a href='{E(page_url)}'>Όλες οι λίστες (κόρνερ, κάρτες, πλάγια, παίκτες, κινήσεις αποδόσεων)</a></p>" if page_url else ""
    body = (f"<div style='font-family:system-ui,Segoe UI,sans-serif;color:#0b0b0b'>"
            f"<h2>BetBot · {now.astimezone(ZoneInfo(tz)):%d/%m/%Y}</h2>"
            + ("".join(blocks) if blocks else "<p>Σήμερα δεν βγήκε δελτίο που να περνάει τους κανόνες.</p>")
            + link + "<p style='color:#898781;font-size:12px'>Στατιστική εκτίμηση, όχι εγγύηση. Παίζε μόνο το ποσό της εβδομάδας.</p></div>")
    return body, imgs


def write_page(reports_dir, now, html_text):
    os.makedirs(os.path.join(reports_dir, "archive"), exist_ok=True)
    with open(os.path.join(reports_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(html_text)
    path = os.path.join(reports_dir, "archive", f"{now:%Y-%m-%d}.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html_text)
    return path
