"""🔔 Ανίχνευση αλλαγών σε αγώνες των ανοιχτών δελτίων: διαιτητής, απουσίες/τραυματισμοί, απόδοση.

Κάθε εκτέλεση συγκρίνει την τωρινή εικόνα κάθε αγώνα που βρίσκεται σε ΑΝΟΙΧΤΟ δελτίο με την εικόνα της προηγούμενης εκτέλεσης
(πίνακας snap). Ό,τι άλλαξε γράφεται στον πίνακα changes και εμφανίζεται ως 🔔 στο σκέλος και στην καρτέλα «Κινήσεις».
Δεν αλλάζει ποτέ μόνο του δελτίο· είναι σήμα για να ξανακοιτάξεις (και τροφή για την ανάλυση του πρωινού).
Πρώτη φορά που βλέπουμε έναν αγώνα: μόνο αποθηκεύεται η εικόνα, χωρίς «αλλαγή».
"""
from __future__ import annotations

from datetime import datetime, timedelta

SCHEMA = """
CREATE TABLE IF NOT EXISTS snap (match_id TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL, seen_at TEXT NOT NULL, PRIMARY KEY (match_id, key));
CREATE TABLE IF NOT EXISTS changes (at TEXT NOT NULL, match_id TEXT NOT NULL, kind TEXT NOT NULL, detail TEXT NOT NULL, title TEXT, kickoff TEXT);
"""
PX_MIN_MOVE = 0.06            # σχετική αλλαγή απόδοσης που θεωρείται αλλαγή (6%)
OUT_STATUS = ("missing", "doubtful")


def _open_matches(db, now):
    """{match_id: {"title":…, "kickoff":…, "legs":[(market, selection, line, label)]}} για αγώνες ανοιχτών δελτίων που δεν έχουν ξεκινήσει."""
    out = {}
    for s in db.slips():
        if s.get("status") not in (None, "open", "pending"):
            continue
        for l in s["legs"]:
            if l.get("result") not in (None, "open"):
                continue
            try:
                ko = datetime.fromisoformat(str(l.get("kickoff")).replace("Z", "+00:00"))
            except Exception:
                continue
            if ko.tzinfo is None:
                ko = ko.replace(tzinfo=now.tzinfo)
            if ko <= now or ko > now + timedelta(hours=72):
                continue
            m = out.setdefault(l["match_id"], {"title": f"{l.get('home')} – {l.get('away')}", "kickoff": l.get("kickoff"), "legs": {}})
            m["legs"][(l.get("market"), l.get("selection"), l.get("line"))] = str(l.get("label") or "")
    return out


def _avg_price(db, mid, mk, sel, line):
    vals = [r["price"] for r in db.odds_for(mid)
            if r["market"] == mk and r["selection"] == sel and r["line"] == line and r["price"] and not str(r["source"]).endswith("_max")]
    return sum(vals) / len(vals) if vals else None


def _snapshot(db, mid, info):
    s = {"ref": db.referee_for(mid) or ""}
    out = sorted(f"{r['team']}:{r['player']}" for r in db.lineups_for(mid) if r["status"] in OUT_STATUS)
    s["out"] = "|".join(out)
    for (mk, sel, line), _lb in info["legs"].items():
        p = _avg_price(db, mid, mk, sel, line)
        if p:
            s[f"px:{mk}|{sel}|{line}"] = f"{p:.4f}"
    return s


def detect(db, now) -> list[dict]:
    """Συγκρίνει με την προηγούμενη εικόνα, γράφει τις αλλαγές και ανανεώνει τις εικόνες. Επιστρέφει τις νέες αλλαγές."""
    db.conn.executescript(SCHEMA)
    at = now.isoformat()
    found = []
    for mid, info in _open_matches(db, now).items():
        cur = _snapshot(db, mid, info)
        prev = {r["key"]: r["value"] for r in db.conn.execute("SELECT key, value FROM snap WHERE match_id=?", (mid,))}
        ch = []
        if prev:
            if cur["ref"] and prev.get("ref") and cur["ref"] != prev["ref"]:
                ch.append(("referee", f"Νέος διαιτητής: {prev['ref']} → {cur['ref']}"))
            a, b = set(filter(None, prev.get("out", "").split("|"))), set(filter(None, cur["out"].split("|")))
            for kind, names, txt in (("absence", sorted(b - a), "Νέα απουσία/αμφίβολος"), ("return", sorted(a - b), "Δεν λείπει πια")):
                by_team = {}
                for x in names:
                    team, _, who = x.partition(":")
                    by_team.setdefault(team, []).append(who)
                for team, ws in by_team.items():       # ομαδοποίηση: μία ειδοποίηση ανά ομάδα (όχι 5 για την ίδια ομάδα του NFL)
                    shown = ", ".join(ws[:3]) + (f" και άλλοι {len(ws) - 3}" if len(ws) > 3 else "")
                    ch.append((kind, f"{txt}: {shown} ({team})"))
            for (mk, sel, line), lb in info["legs"].items():
                k = f"px:{mk}|{sel}|{line}"
                if k in prev and k in cur:
                    p0, p1 = float(prev[k]), float(cur[k])
                    if p0 > 0 and abs(p1 - p0) / p0 >= PX_MIN_MOVE:
                        ch.append(("odds", f"Απόδοση «{lb}»: {p0:.2f} → {p1:.2f} ({(p1 - p0) / p0:+.0%})"))
        for key, val in cur.items():
            db.conn.execute("INSERT OR REPLACE INTO snap VALUES(?,?,?,?)", (mid, key, val, at))
        for kind, detail in ch:
            db.conn.execute("INSERT INTO changes VALUES(?,?,?,?,?,?)", (at, mid, kind, detail, info["title"], info["kickoff"]))
            found.append({"match_id": mid, "kind": kind, "detail": detail, "title": info["title"], "kickoff": info["kickoff"]})
    db.conn.execute("DELETE FROM snap WHERE seen_at < ?", ((now - timedelta(days=5)).isoformat(),))
    db.conn.execute("DELETE FROM changes WHERE at < ?", ((now - timedelta(days=14)).isoformat(),))
    db.conn.commit()
    return found


def recent(db, now, hours=24) -> dict:
    """{match_id: [{kind, detail, at, title, kickoff}]} για αλλαγές των τελευταίων ωρών, μόνο για αγώνες που δεν έχουν ξεκινήσει."""
    db.conn.executescript(SCHEMA)
    since = (now - timedelta(hours=hours)).isoformat()
    out = {}
    for r in db.conn.execute("SELECT * FROM changes WHERE at >= ? ORDER BY at DESC", (since,)):
        out.setdefault(r["match_id"], []).append(dict(r))
    return out
