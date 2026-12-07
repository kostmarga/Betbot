"""Σήματα ομάδων (crests) από το ESPN. Μία φορά την εβδομάδα κατεβάζουμε τη λίστα ομάδων κάθε λίγκας και κρατάμε {όνομα → διεύθυνση εικόνας}
στο docs/crests.json. Η σελίδα φορτώνει την εικόνα απευθείας από το ESPN· αν λείπει ή δεν φορτώσει, μένει το μονόγραμμα."""
from __future__ import annotations

import json
import logging
import os
import time

from .util import http_get, norm_team

log = logging.getLogger("betbot.crests")
SPORT = {"football": "soccer", "basketball": "basketball", "nfl": "football"}
MAX_AGE = 7 * 86400


def _names(team: dict) -> list:
    return [x for x in {team.get("displayName"), team.get("shortDisplayName"), team.get("name"), team.get("nickname"),
                        f"{team.get('location', '')} {team.get('name', '')}".strip()} if x]


def refresh(cfg, path: str, force: bool = False) -> int:
    """Ενημερώνει το αρχείο αν είναι παλιότερο από 7 ημέρες. Επιστρέφει πόσες ομάδες έχουν σήμα. Δεν ρίχνει ποτέ το τρέξιμο."""
    try:
        if not force and os.path.exists(path) and time.time() - os.path.getmtime(path) < MAX_AGE:
            return -1
        al = cfg.get("team_aliases") or {}
        out = {}
        try:
            out = json.load(open(path, encoding="utf-8"))
        except Exception:
            out = {}
        for lg in cfg["leagues"]:
            code, sp = lg.get("espn"), SPORT.get(lg.get("sport"))
            if not code or not sp:
                continue
            try:
                data, _ = http_get(f"https://site.api.espn.com/apis/site/v2/sports/{sp}/{code}/teams", params={"limit": 200}, timeout=15, retries=2)
                teams = [t["team"] for t in data["sports"][0]["leagues"][0]["teams"]]
            except Exception as e:
                log.warning("crests %s: %s", code, e)
                continue
            for t in teams:
                logos = t.get("logos") or []
                url = next((x["href"] for x in logos if "default" in (x.get("rel") or [])), None) or (logos[0]["href"] if logos else None)
                if not url:
                    continue
                url = url.replace("http://", "https://")
                for n in _names(t):
                    out[norm_team(n, al)] = url
        if out:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            json.dump(out, open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        return len(out)
    except Exception as e:
        log.warning("crests: %s", e)
        return 0


def load(path: str) -> dict:
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return {}


def find(table: dict, name: str, aliases: dict | None = None):
    """Διεύθυνση εικόνας για μια ομάδα (μόνο ακριβές όνομα, με τα alias του config)· None αν δεν βρεθεί."""
    if not table or not name:
        return None
    k = norm_team(str(name), aliases)
    if k in table:
        return table[k]
    return None          # μόνο ακριβές όνομα: ένα λάθος σήμα είναι χειρότερο από το μονόγραμμα
