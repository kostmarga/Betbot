"""Ειδοποιήσεις push όταν βγαίνει ΝΕΟ δελτίο (22/11/2026) — μέσω ntfy.sh (δωρεάν, χωρίς λογαριασμό, εφαρμογή iOS/Android).
Ρύθμιση (μία φορά): (1) εγκατάσταση της εφαρμογής «ntfy», (2) εγγραφή σε ένα ΙΔΙΩΤΙΚΟ όνομα θέματος (π.χ. betbot-xxxxxxxx), (3) το ίδιο όνομα ως GitHub secret `NTFY_TOPIC`.
Χωρίς secret δεν στέλνεται τίποτα. Το θέμα λειτουργεί σαν κωδικός: όποιος το ξέρει βλέπει τις ειδοποιήσεις, γι' αυτό είναι τυχαίο.
Στέλνεται ΜΙΑ ειδοποίηση ανά εκτέλεση με όλα τα νέα δελτία των κατηγοριών που ορίζονται στο config (`notify:`)· κάθε δελτίο ειδοποιείται μία φορά.
"""
from __future__ import annotations

import os

import requests

from .paper import CAT_NAME, TIER_NAME, split_list_name
from .util import iso, log, slip_day, sport_day

NS = "notified"
DEFAULT_URL = "https://olatalive2.github.io/Betbot/"


def _fmt_slip(s, tz) -> str:
    tier, cat = split_list_name(s["list_name"])
    extra = "+" in str(s["slip_id"]).split("#")[-1]
    name = CAT_NAME.get(cat, cat) + ("" if tier == "balanced" else f" · {TIER_NAME[tier]}") + (" · ➕ επιπλέον" if extra else "")
    lines = [f"{name} — απόδοση {s['total_odds']:.2f} · πιθανότητα {s['model_prob'] * 100:.0f}%"]
    for l in s["legs"]:
        ko = str(l.get("kickoff") or "")
        hhmm = ""
        try:
            from .util import parse_iso
            hhmm = parse_iso(ko).astimezone(tz).strftime("%d/%m %H:%M")
        except Exception:
            pass
        odd = f" @{l['odds']:.2f}" if l.get("odds") else ""
        lines.append(f"  • {hhmm} {l.get('home', '')}–{l.get('away', '')}: {str(l.get('label') or '')}{odd}")
    return "\n".join(lines)


def new_slips(db, cfg, now) -> int:
    """Στέλνει ειδοποίηση για δελτία της σημερινής ημέρας που δεν έχουν ειδοποιηθεί ακόμα. Επιστρέφει πόσα ειδοποιήθηκαν."""
    nc = cfg.get("notify") or {}
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if not nc.get("enabled", False) or not topic:
        return 0
    from zoneinfo import ZoneInfo
    tz = ZoneInfo(cfg["timezone"])
    today = sport_day(now, tz)
    cats = set(nc.get("categories") or ["recommended", "safe", "overs"])
    tiers = set(nc.get("tiers") or ["strong", "balanced", "bold"])
    todays = [s for s in db.slips() if slip_day(s, tz) == today and not str(s.get("list_name") or "").startswith(("shadow_", "fair_"))]
    first = db.ext_id("notify", "init") is None
    fresh = []
    for s in todays:
        already = db.ext_id(NS, s["slip_id"]) is not None
        if first:                          # πρώτη ενεργοποίηση: τα υπάρχοντα δεν στέλνονται (μόνο δοκιμαστικό μήνυμα)
            db.set_ext_id(NS, s["slip_id"], "1")
            continue
        if already:
            continue
        tier, cat = split_list_name(s["list_name"])
        db.set_ext_id(NS, s["slip_id"], "1")
        if cat in cats and tier in tiers and s["status"] == "open":
            fresh.append(s)
    url = os.environ.get("PAGE_URL") or DEFAULT_URL
    try:
        if first:
            r = requests.post(os.environ.get("NTFY_URL","https://ntfy.sh/"), json={"topic": topic, "title": "BetBot: ενεργές οι ειδοποιήσεις ✓", "message": "Θα έρχεται ειδοποίηση όταν βγαίνει νέο δελτίο.",
                                                         "click": url, "tags": ["white_check_mark"]}, timeout=20)
            ok = r.status_code < 300
            if ok:
                db.set_ext_id("notify", "init", iso(now))
            log.info("Ειδοποιήσεις: δοκιμαστικό μήνυμα %s", "εστάλη" if ok else f"απέτυχε ({r.status_code})")
            return 0
        if not fresh:
            return 0
        fresh.sort(key=lambda s: (0 if split_list_name(s["list_name"])[1] == "safe" else 1, s["created_at"]))
        shown = fresh[:6]
        body = "\n\n".join(_fmt_slip(s, tz) for s in shown) + (f"\n\n+{len(fresh) - len(shown)} ακόμα στη σελίδα" if len(fresh) > len(shown) else "")
        title = "BetBot: 1 νέο δελτίο" if len(fresh) == 1 else f"BetBot: {len(fresh)} νέα δελτία"
        r = requests.post(os.environ.get("NTFY_URL","https://ntfy.sh/"), json={"topic": topic, "title": title, "message": body[:3800], "click": url, "tags": ["ticket"], "priority": 3}, timeout=20)
        log.info("Ειδοποιήσεις: %d νέα δελτία -> %s", len(fresh), r.status_code)
        return len(fresh) if r.status_code < 300 else 0
    except Exception as e:                  # οι ειδοποιήσεις ΠΟΤΕ δεν ρίχνουν το τρέξιμο
        log.warning("Ειδοποιήσεις: %s", e)
        return 0


# ======================================================================================================================
# Επιπλέον ειδοποιήσεις (1/12/2026): ευκαιρίες αξίας κοντά στην έναρξη, «ΜΗΝ το παίξεις» για εκδομένα δελτία, εβδομαδιαία αναφορά
# ======================================================================================================================
def _topic_enabled(cfg, key):
    nc = cfg.get("notify") or {}
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    return topic if (topic and nc.get("enabled", False) and nc.get(key, True)) else ""


def _post(topic, title, body, tags, priority=3):
    r = requests.post(os.environ.get("NTFY_URL", "https://ntfy.sh/"), json={"topic": topic, "title": title, "message": body[:3800],
                      "click": os.environ.get("PAGE_URL") or DEFAULT_URL, "tags": tags, "priority": priority}, timeout=20)
    return r.status_code < 300


def value_alerts(db, cfg, now, cands) -> int:
    """💎 Όταν η τιμή του Stoiximan είναι ΨΗΛΟΤΕΡΗ από την αναμενόμενη (Pinnacle) κατά ≥ `value_scan.alert_min_edge` σε αγώνα που ξεκινά σε ≤ `notify.value_window_h` ώρες."""
    topic = _topic_enabled(cfg, "value")
    if not topic:
        return 0
    vc, nc = cfg.get("value_scan") or {}, cfg.get("notify") or {}
    me, win = float(vc.get("alert_min_edge", 0.03)), float(nc.get("value_window_h", 3))
    lo, hi, mo = float(vc.get("min_p", 0.2)), float(vc.get("max_p", 0.9)), float(vc.get("max_odds", 6.0))
    from zoneinfo import ZoneInfo
    from .util import parse_iso
    tz = ZoneInfo(cfg["timezone"])
    found = []
    for c in cands.get("with_odds", []):
        pm = c.get("p_market")
        if not (c.get("q_sharp") and c.get("best_source") == "stoiximan" and c.get("odds") and pm) or c["market"] not in ("1X2", "OU", "BTTS", "ML", "SPREAD", "TOTAL"):
            continue
        edge = pm * c["odds"] - 1
        mins = (parse_iso(c["kickoff"]) - now).total_seconds() / 60
        if edge < me or not (20 <= mins <= win * 60) or not (lo <= pm <= hi) or c["odds"] > mo:
            continue
        key = f"{c['match_id']}|{c['market']}|{c['selection']}|{c.get('line')}"
        if db.ext_id("valert", key) is None:
            found.append((edge, c, key))
    if not found:
        return 0
    found.sort(key=lambda x: -x[0])
    lines = [f"• {parse_iso(c['kickoff']).astimezone(tz).strftime('%H:%M')} {c['home']}–{c['away']}: {c['label']} @{c['odds']:.2f} (+{e * 100:.0f}% πάνω από την αγορά)" for e, c, _ in found[:5]]
    try:
        ok = _post(topic, f"BetBot: 💎 {len(found)} ευκαιρία τιμής", "Η τιμή του Stoiximan είναι ψηλότερη από κανονικά (πείραμα, μονά):\n" + "\n".join(lines), ["gem"])
    except Exception as e:
        log.warning("Ειδοποιήσεις αξίας: %s", e)
        return 0
    if ok:
        for _, _, key in found:
            db.set_ext_id("valert", key, iso(now))
    return len(found) if ok else 0


def veto_alerts(db, cfg, now, cands) -> int:
    """⚠️ Εκδομένο δελτίο της ημέρας που ΔΕΝ περνά πια τους κανόνες (π.χ. βασικός παίκτης εκτός, κίνηση τιμής): «ΜΗΝ το παίξεις όπως είναι»."""
    topic = _topic_enabled(cfg, "veto")
    if not topic:
        return 0
    from zoneinfo import ZoneInfo
    from .util import parse_iso
    tz = ZoneInfo(cfg["timezone"])
    today = sport_day(now, tz)
    idx = {(c["match_id"], c["market"], c["selection"], c.get("line")): c for k in ("with_odds", "fair") for c in cands.get(k, [])}
    out = []
    for s in db.slips():
        ln = str(s.get("list_name") or "")
        if ln.startswith("shadow_") or s["status"] != "open" or slip_day(s, tz) != today:
            continue
        tier, cat = split_list_name(ln)
        for l in s["legs"]:
            if l.get("result") not in (None, "open") or parse_iso(str(l.get("kickoff"))) <= now:
                continue
            c = idx.get((l["match_id"], l["market"], l["selection"], l.get("line")))
            if c and "slips" in (c.get("blocked") or ()):
                key = f"{s['slip_id']}|{l['match_id']}|{l['market']}|{l['selection']}"
                if db.ext_id("vetoalert", key) is None:
                    out.append((CAT_NAME.get(cat, cat) + ("" if tier == "balanced" else f" · {TIER_NAME[tier]}"), l, "; ".join(c.get("warnings") or [])[:120] or "δεν περνά πια τους κανόνες", key))
    if not out:
        return 0
    body = "\n".join(f"• {n}: {l.get('home', '')}–{l.get('away', '')} — {str(l.get('label') or '')} ({why})" for n, l, why, _ in out[:6])
    try:
        ok = _post(topic, "BetBot: ⚠️ ΜΗΝ το παίξεις όπως είναι", body, ["warning"], 4)
    except Exception as e:
        log.warning("Ειδοποιήσεις veto: %s", e)
        return 0
    if ok:
        for *_, key in out:
            db.set_ext_id("vetoalert", key, iso(now))
    return len(out) if ok else 0


def weekly_push(db, cfg, now, w) -> int:
    """📆 Εβδομαδιαία αναφορά: Κυριακή μετά τις 20:00 (ώρα Ελλάδας), μία φορά ανά εβδομάδα."""
    topic = _topic_enabled(cfg, "weekly")
    if not topic or not w or not w.get("slips"):
        return 0
    from zoneinfo import ZoneInfo
    loc = now.astimezone(ZoneInfo(cfg["timezone"]))
    if loc.weekday() != 6 or loc.hour < 20:
        return 0
    key = loc.strftime("%G-W%V")
    if db.ext_id("weekly", key) is not None:
        return 0
    from .weekly import text as weekly_text
    try:
        ok = _post(topic, "BetBot: 📆 Η εβδομάδα που πέρασε", weekly_text(w), ["calendar"])
    except Exception as e:
        log.warning("Εβδομαδιαία αναφορά: %s", e)
        return 0
    if ok:
        db.set_ext_id("weekly", key, iso(now))
    return 1 if ok else 0
