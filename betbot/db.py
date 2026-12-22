"""SQLite αποθήκη: αγώνες, αποδόσεις (+ιστορικό κινήσεων), στατιστικά ομάδων/παικτών,
ενδεκάδες/απουσίες, δελτία.

Όλοι οι collectors γράφουν εδώ στην ίδια μορφή, ώστε τα μοντέλα να μη χρειάζεται
να ξέρουν από ποια πηγή ήρθε κάθε δεδομένο.

Αν αλλάξεις το SCHEMA: οι νέοι πίνακες δημιουργούνται αυτόματα (CREATE IF NOT EXISTS).
Για νέες ΣΤΗΛΕΣ σε υπάρχοντα πίνακα, πρόσθεσέ τες στο MIGRATIONS παρακάτω.
"""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, asdict, field
from typing import Iterable, Optional

NULL_LINE = -999.0   # το PRIMARY KEY δεν δουλεύει σωστά με NULL -> βάζουμε -999

SCHEMA = """
CREATE TABLE IF NOT EXISTS matches (
    match_id   TEXT PRIMARY KEY,       -- '<πηγή>:<id πηγής>'
    sport      TEXT NOT NULL,          -- football | basketball
    league     TEXT NOT NULL,          -- id από config (EPL, NBA, ...)
    kickoff    TEXT NOT NULL,          -- ISO UTC
    home       TEXT NOT NULL,
    away       TEXT NOT NULL,
    home_score INTEGER,
    away_score INTEGER,
    status     TEXT NOT NULL,          -- scheduled | live | finished | postponed
    source     TEXT NOT NULL,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_matches_league_date ON matches(league, kickoff);

-- Τρέχουσα απόδοση ανά (αγώνας, αγορά, επιλογή, γραμμή, πηγή) + η πρώτη που είδαμε (open_price)
CREATE TABLE IF NOT EXISTS odds (
    match_id   TEXT NOT NULL,
    market     TEXT NOT NULL,          -- 1X2 DC OU BTTS | CORNERS CARDS THROWINS | ML TOTAL SPREAD | PLAYER
    selection  TEXT NOT NULL,          -- 1 X 2 1X X2 12 OVER UNDER YES NO HOME AWAY
    line       REAL NOT NULL,          -- 2.5, 9.5, 221.5, -4.5 ... ή -999 όταν δεν υπάρχει
    price      REAL NOT NULL,          -- δεκαδική απόδοση
    open_price REAL,                   -- αρχική απόδοση (από την πηγή ή η πρώτη που είδαμε)
    n_books    INTEGER DEFAULT 1,
    source     TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    first_seen TEXT,
    PRIMARY KEY (match_id, market, selection, line, source)
);

-- Κάθε λήψη αποδόσεων γράφεται εδώ -> βλέπουμε την πορεία (κινήσεις αγοράς)
CREATE TABLE IF NOT EXISTS odds_history (
    match_id   TEXT NOT NULL,
    market     TEXT NOT NULL,
    selection  TEXT NOT NULL,
    line       REAL NOT NULL,
    price      REAL NOT NULL,
    source     TEXT NOT NULL,
    fetched_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_oh_match ON odds_history(match_id);

-- Πρόβολες πρακτορείων για παίκτες (NBA: πόντοι)· μία γραμμή ανά (αγώνας, παίκτης, στατιστικό, γραμμή, πρακτορείο)
CREATE TABLE IF NOT EXISTS props (
    match_id   TEXT NOT NULL,
    player     TEXT NOT NULL,          -- κανονικοποιημένο όνομα «Όνομα Επώνυμο»
    stat       TEXT NOT NULL,          -- PTS
    line       REAL NOT NULL,
    over_price REAL NOT NULL,
    under_price REAL NOT NULL,
    active     INTEGER,                -- 1 = το πρακτορείο δηλώνει ενεργή τιμή
    source     TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (match_id, player, stat, line, source)
);

-- Boxscore NBA ανά παίκτη (για την κρίση των δελτίων «Πόντοι NBA»)
CREATE TABLE IF NOT EXISTS nba_box (
    match_id TEXT NOT NULL,
    team     TEXT NOT NULL,
    player   TEXT NOT NULL,
    minutes  REAL,
    points   INTEGER,
    PRIMARY KEY (match_id, team, player)
);

-- Στατιστικά ομάδας ανά αγώνα (κόρνερ, κάρτες, πλάγια, σουτ, φάουλ)
CREATE TABLE IF NOT EXISTS team_stats (
    event_key  TEXT NOT NULL,          -- '<πηγή>:<id αγώνα στην πηγή>'
    match_id   TEXT,                   -- αντιστοίχιση στο matches (αν βρέθηκε)
    league     TEXT NOT NULL,
    kickoff    TEXT NOT NULL,
    team       TEXT NOT NULL,          -- όνομα όπως το δίνει η πηγή
    opponent   TEXT NOT NULL,
    is_home    INTEGER NOT NULL,
    goals      INTEGER,
    corners    INTEGER,
    yellow     INTEGER,
    red        INTEGER,
    fouls      INTEGER,
    shots      INTEGER,
    sot        INTEGER,                -- σουτ στην εστία
    throw_ins  INTEGER,                -- πλάγια άουτ
    possession REAL,
    referee    TEXT,
    source     TEXT NOT NULL,
    PRIMARY KEY (event_key, is_home)
);
CREATE INDEX IF NOT EXISTS ix_ts_team ON team_stats(team, kickoff);

-- Γκολ ανά ημίχρονο (ESPN summary header.linescores)· NULL = δεν υπάρχει στην πηγή (δεν ξαναρωτάμε)
CREATE TABLE IF NOT EXISTS half_stats (
    match_id TEXT PRIMARY KEY,
    league   TEXT NOT NULL,
    kickoff  TEXT NOT NULL,
    home_h1  INTEGER, away_h1 INTEGER, home_h2 INTEGER, away_h2 INTEGER
);

-- Στατιστικά παίκτη ανά αγώνα
CREATE TABLE IF NOT EXISTS player_stats (
    event_key  TEXT NOT NULL,
    kickoff    TEXT NOT NULL,
    league     TEXT NOT NULL,
    team       TEXT NOT NULL,
    player     TEXT NOT NULL,
    starter    INTEGER,
    minutes    INTEGER,
    shots      INTEGER,
    sot        INTEGER,
    fouls      INTEGER,
    yellow     INTEGER,
    goals      INTEGER,
    source     TEXT NOT NULL,
    PRIMARY KEY (event_key, team, player)
);
CREATE INDEX IF NOT EXISTS ix_ps_player ON player_stats(player, kickoff);

-- Ενδεκάδες & απουσίες για επερχόμενους αγώνες
CREATE TABLE IF NOT EXISTS lineups (
    match_id   TEXT NOT NULL,
    team       TEXT NOT NULL,
    player     TEXT NOT NULL,
    status     TEXT NOT NULL,          -- starter | sub | missing | doubtful
    position   TEXT,                   -- G D M F
    reason     TEXT,                   -- τραυματισμός, τιμωρία ...
    confirmed  INTEGER DEFAULT 0,      -- 1 = επίσημη ενδεκάδα
    source     TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (match_id, team, player)
);

-- Διαιτητής επερχόμενου αγώνα
CREATE TABLE IF NOT EXISTS referees (
    match_id   TEXT PRIMARY KEY,
    referee    TEXT NOT NULL,
    source     TEXT NOT NULL
);

-- Βαθμολογία διοργάνωσης (ESPN): μία γραμμή ανά ομάδα, ανανεώνεται σε κάθε εκτέλεση
CREATE TABLE IF NOT EXISTS standings (
    league  TEXT NOT NULL,
    team    TEXT NOT NULL,
    rank    INTEGER,
    played  INTEGER,
    points  REAL,
    wins    INTEGER,
    draws   INTEGER,
    losses  INTEGER,
    gf      INTEGER,
    ga      INTEGER,
    updated TEXT,
    extra   TEXT,
    PRIMARY KEY (league, team)
);

-- Ειδήσεις (ESPN) που αφορούν τραυματισμούς/αποκλεισμούς, ανά διοργάνωση
CREATE TABLE IF NOT EXISTS team_news (
    league    TEXT NOT NULL,
    url       TEXT NOT NULL,
    published TEXT,
    headline  TEXT,
    summary   TEXT,
    fetched   TEXT,
    PRIMARY KEY (league, url)
);

-- Αντιστοίχιση αγώνα με id σε άλλες πηγές (π.χ. sofascore)
CREATE TABLE IF NOT EXISTS ext_ids (
    match_id   TEXT NOT NULL,
    source     TEXT NOT NULL,
    ext_id     TEXT NOT NULL,
    PRIMARY KEY (match_id, source)
);

-- Τι έχει ήδη κατέβει (για να μην ξανακατεβάζουμε ίδια στατιστικά)
CREATE TABLE IF NOT EXISTS fetch_cache (
    key        TEXT PRIMARY KEY,
    fetched_at TEXT NOT NULL,
    ok         INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS slips (
    slip_id     TEXT PRIMARY KEY,      -- YYYY-MM-DD#<λίστα>
    created_at  TEXT NOT NULL,
    list_name   TEXT,                  -- recommended | safe | x10 | x30 | x100 | overs | ...
    total_odds  REAL NOT NULL,
    model_prob  REAL NOT NULL,
    stake       REAL NOT NULL,
    status      TEXT NOT NULL,         -- open | won | lost | void
    payout      REAL DEFAULT 0,
    legs_json   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    run_at   TEXT NOT NULL,
    step     TEXT NOT NULL,
    ok       INTEGER NOT NULL,
    message  TEXT
);
"""

# (πίνακας, στήλη, τύπος) – για βάσεις που φτιάχτηκαν με παλιότερη έκδοση
MIGRATIONS = [
    ("odds", "open_price", "REAL"),
    ("odds", "first_seen", "TEXT"),
    ("slips", "list_name", "TEXT"),
    ("standings", "extra", "TEXT"),
]


@dataclass
class Match:
    match_id: str
    sport: str
    league: str
    kickoff: str
    home: str
    away: str
    home_score: Optional[int]
    away_score: Optional[int]
    status: str
    source: str


@dataclass
class OddsRow:
    match_id: str
    market: str
    selection: str
    line: Optional[float]
    price: float
    n_books: int
    source: str
    fetched_at: str
    open_price: Optional[float] = None


@dataclass
class TeamStat:
    event_key: str
    match_id: Optional[str]
    league: str
    kickoff: str
    team: str
    opponent: str
    is_home: int
    goals: Optional[int] = None
    corners: Optional[int] = None
    yellow: Optional[int] = None
    red: Optional[int] = None
    fouls: Optional[int] = None
    shots: Optional[int] = None
    sot: Optional[int] = None
    throw_ins: Optional[int] = None
    possession: Optional[float] = None
    referee: Optional[str] = None
    source: str = ""


@dataclass
class PlayerStat:
    event_key: str
    kickoff: str
    league: str
    team: str
    player: str
    starter: Optional[int] = None
    minutes: Optional[int] = None
    shots: Optional[int] = None
    sot: Optional[int] = None
    fouls: Optional[int] = None
    yellow: Optional[int] = None
    goals: Optional[int] = None
    source: str = ""


@dataclass
class LineupRow:
    match_id: str
    team: str
    player: str
    status: str
    position: Optional[str] = None
    reason: Optional[str] = None
    confirmed: int = 0
    source: str = ""
    fetched_at: str = ""


class DB:
    def __init__(self, path: str):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.path = path
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self._migrate()

    def _migrate(self):
        for table, col, typ in MIGRATIONS:
            cols = {r["name"] for r in self.conn.execute(f"PRAGMA table_info({table})")}
            if col not in cols:
                self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
        self.conn.commit()

    @contextmanager
    def tx(self):
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    # ---------- matches ----------
    def upsert_matches(self, matches: Iterable[Match]) -> int:
        rows = [asdict(m) for m in matches]
        if not rows:
            return 0
        with self.tx() as c:
            c.executemany(
                """INSERT INTO matches(match_id,sport,league,kickoff,home,away,home_score,away_score,status,source)
                   VALUES(:match_id,:sport,:league,:kickoff,:home,:away,:home_score,:away_score,:status,:source)
                   ON CONFLICT(match_id) DO UPDATE SET
                     home=CASE WHEN matches.home='TBD' AND excluded.home!='TBD' THEN excluded.home ELSE matches.home END,
                     away=CASE WHEN matches.away='TBD' AND excluded.away!='TBD' THEN excluded.away ELSE matches.away END,
                     kickoff=excluded.kickoff, home_score=excluded.home_score,
                     away_score=excluded.away_score, status=excluded.status,
                     updated_at=CURRENT_TIMESTAMP""",
                rows,
            )
        return len(rows)

    def matches(self, sport=None, league=None, status=None, since=None, until=None):
        q, p = "SELECT * FROM matches WHERE 1=1", []
        for col, val, op in (("sport", sport, "="), ("league", league, "="), ("status", status, "="),
                             ("kickoff", since, ">="), ("kickoff", until, "<")):
            if val is not None:
                q += f" AND {col} {op} ?"
                p.append(val)
        return [dict(r) for r in self.conn.execute(q + " ORDER BY kickoff", p)]

    def get_match(self, match_id: str):
        r = self.conn.execute("SELECT * FROM matches WHERE match_id=?", (match_id,)).fetchone()
        return dict(r) if r else None

    # ---------- odds ----------
    def upsert_odds(self, rows: Iterable[OddsRow]) -> int:
        rows = [asdict(r) for r in rows]
        if not rows:
            return 0
        for r in rows:
            if r["line"] is None:
                r["line"] = NULL_LINE
            r["first_seen"] = r["fetched_at"]
        with self.tx() as c:
            # open_price: κρατάμε την πρώτη (ή αυτή που δίνει η πηγή), δεν την αντικαθιστούμε
            c.executemany(
                """INSERT INTO odds(match_id,market,selection,line,price,open_price,n_books,source,fetched_at,first_seen)
                   VALUES(:match_id,:market,:selection,:line,:price,COALESCE(:open_price,:price),:n_books,:source,:fetched_at,:first_seen)
                   ON CONFLICT(match_id,market,selection,line,source) DO UPDATE SET
                     price=excluded.price, n_books=excluded.n_books, fetched_at=excluded.fetched_at,
                     open_price=COALESCE(odds.open_price, excluded.open_price)""",
                rows,
            )
            c.executemany(
                """INSERT INTO odds_history(match_id,market,selection,line,price,source,fetched_at)
                   VALUES(:match_id,:market,:selection,:line,:price,:source,:fetched_at)""",
                rows,
            )
        return len(rows)

    def odds_for(self, match_id: str):
        out = []
        for r in self.conn.execute("SELECT * FROM odds WHERE match_id=?", (match_id,)):
            d = dict(r)
            if d["line"] == NULL_LINE:
                d["line"] = None
            out.append(d)
        return out

    def odds_history_for(self, match_id: str):
        out = []
        for r in self.conn.execute("SELECT * FROM odds_history WHERE match_id=? ORDER BY fetched_at", (match_id,)):
            d = dict(r)
            if d["line"] == NULL_LINE:
                d["line"] = None
            out.append(d)
        return out

    # ---------- stats ----------
    def upsert_team_stats(self, rows: Iterable[TeamStat]) -> int:
        rows = [asdict(r) for r in rows]
        if not rows:
            return 0
        cols = list(rows[0].keys())
        with self.tx() as c:
            c.executemany(
                f"INSERT OR REPLACE INTO team_stats({','.join(cols)}) VALUES({','.join(':' + k for k in cols)})", rows)
        return len(rows)

    def upsert_player_stats(self, rows: Iterable[PlayerStat]) -> int:
        rows = [asdict(r) for r in rows]
        if not rows:
            return 0
        cols = list(rows[0].keys())
        with self.tx() as c:
            c.executemany(
                f"INSERT OR REPLACE INTO player_stats({','.join(cols)}) VALUES({','.join(':' + k for k in cols)})", rows)
        return len(rows)

    def upsert_props(self, rows) -> int:
        rows = list(rows)
        if not rows:
            return 0
        with self.tx() as c:
            c.executemany("""INSERT INTO props(match_id,player,stat,line,over_price,under_price,active,source,fetched_at)
                VALUES(:match_id,:player,:stat,:line,:over_price,:under_price,:active,:source,:fetched_at)
                ON CONFLICT(match_id,player,stat,line,source) DO UPDATE SET over_price=excluded.over_price,
                  under_price=excluded.under_price, active=excluded.active, fetched_at=excluded.fetched_at""", rows)
        return len(rows)

    def props_for(self, match_id):
        return [dict(r) for r in self.conn.execute("SELECT * FROM props WHERE match_id=?", (match_id,))]

    def upsert_box(self, rows) -> int:
        rows = list(rows)
        if not rows:
            return 0
        with self.tx() as c:
            c.executemany("INSERT OR REPLACE INTO nba_box(match_id,team,player,minutes,points) VALUES(:match_id,:team,:player,:minutes,:points)", rows)
        return len(rows)

    def box_for(self, match_id):
        return [dict(r) for r in self.conn.execute("SELECT * FROM nba_box WHERE match_id=?", (match_id,))]

    def team_stats(self, since=None, league=None):
        q, p = "SELECT * FROM team_stats WHERE 1=1", []
        if since:
            q += " AND kickoff >= ?"; p.append(since)
        if league:
            q += " AND league = ?"; p.append(league)
        return [dict(r) for r in self.conn.execute(q + " ORDER BY kickoff", p)]

    def sanitize_espn_corners(self) -> int:
        """Καθαρίζει «ψεύτικα μηδενικά» του ESPN (κενό δεδομένο, όχι πραγματικό 0). Επιστρέφει πόσες γραμμές άλλαξαν.
        1) Κόρνερ: κάποια ομάδα με ≥6 σουτ και 0 κόρνερ, ή 0 κόρνερ και στις δύο → NULL κόρνερ.
        2) Ολόκληρο στατιστικό αγώνα: κάποια ομάδα με 0 σουτ ή 0 φάουλ (στην αξιόπιστη πηγή fdco το ποσοστό είναι 0,0%) → NULL
           κόρνερ/σουτ/εστία/φάουλ στις ομάδες ΚΑΙ σουτ/εστία/φάουλ στους παίκτες του αγώνα (ήταν όλα 0)."""
        n = 0
        with self.tx() as c:
            bad = [r[0] for r in c.execute("""SELECT match_id FROM team_stats WHERE source = 'espn' GROUP BY match_id
                HAVING SUM(COALESCE(shots, 1) = 0 OR COALESCE(fouls, 1) = 0) >= 1""")]
            for i in range(0, len(bad), 400):
                ch = bad[i:i + 400]
                q = ",".join("?" * len(ch))
                n += c.execute(f"UPDATE team_stats SET corners = NULL, shots = NULL, sot = NULL, fouls = NULL WHERE source = 'espn' AND match_id IN ({q}) "
                               "AND (corners IS NOT NULL OR shots IS NOT NULL OR sot IS NOT NULL OR fouls IS NOT NULL)", ch).rowcount
                n += c.execute(f"UPDATE player_stats SET shots = NULL, sot = NULL, fouls = NULL WHERE source = 'espn' AND event_key IN ({q}) "
                               "AND (shots IS NOT NULL OR sot IS NOT NULL OR fouls IS NOT NULL)", ch).rowcount
            n += c.execute("""UPDATE team_stats SET corners = NULL WHERE source = 'espn' AND corners IS NOT NULL AND match_id IN (
                SELECT match_id FROM team_stats WHERE source = 'espn' AND corners IS NOT NULL GROUP BY match_id
                HAVING SUM(corners = 0 AND COALESCE(shots, 0) >= 6) >= 1 OR (COUNT(*) = 2 AND SUM(corners) = 0))""").rowcount
        return n

    def has_half(self, match_id) -> bool:
        return self.conn.execute("SELECT 1 FROM half_stats WHERE match_id=?", (match_id,)).fetchone() is not None

    def upsert_half(self, match_id, league, kickoff, h1h, h1a, h2h, h2a):
        with self.tx() as c:
            c.execute("INSERT OR REPLACE INTO half_stats(match_id,league,kickoff,home_h1,away_h1,home_h2,away_h2) VALUES(?,?,?,?,?,?,?)",
                      (match_id, league, kickoff, h1h, h1a, h2h, h2a))

    def half_share(self, league=None):
        """(μερίδιο γκολ 1ου ημιχρόνου, αριθμός αγώνων) για λίγκα (ή όλες αν league=None)· μόνο αγώνες με πλήρη γκολ και τα δύο ημίχρονα."""
        q = "SELECT COALESCE(SUM(home_h1+away_h1),0), COALESCE(SUM(home_h1+away_h1+home_h2+away_h2),0), COUNT(*) FROM half_stats WHERE home_h1 IS NOT NULL AND home_h2 IS NOT NULL"
        p = []
        if league:
            q += " AND league=?"; p.append(league)
        g1, gt, n = self.conn.execute(q, p).fetchone()
        return ((g1 / gt) if gt else None), int(n)

    def team_stats_for_match(self, match_id):
        return [dict(r) for r in self.conn.execute("SELECT * FROM team_stats WHERE match_id=?", (match_id,))]

    def player_stats(self, since=None):
        q, p = "SELECT * FROM player_stats", []
        if since:
            q += " WHERE kickoff >= ?"; p.append(since)
        return [dict(r) for r in self.conn.execute(q + " ORDER BY kickoff", p)]

    def player_stats_for_event(self, match_id):
        """Στατιστικά παικτών για αγώνα του matches (μέσω team_stats.event_key)."""
        keys = [r["event_key"] for r in self.conn.execute(
            "SELECT DISTINCT event_key FROM team_stats WHERE match_id=?", (match_id,))]
        if not keys:
            return []
        q = f"SELECT * FROM player_stats WHERE event_key IN ({','.join('?' * len(keys))})"
        return [dict(r) for r in self.conn.execute(q, keys)]

    # ---------- lineups / referees / ext ids ----------
    def upsert_lineups(self, rows: Iterable[LineupRow]) -> int:
        rows = [asdict(r) for r in rows]
        if not rows:
            return 0
        with self.tx() as c:
            # αν ήρθε νέα πληροφορία για τον αγώνα, σβήνουμε την παλιά της ίδιας πηγής
            for mid in {r["match_id"] for r in rows}:
                c.execute("DELETE FROM lineups WHERE match_id=? AND source=?", (mid, rows[0]["source"]))
            cols = list(rows[0].keys())
            c.executemany(
                f"INSERT OR REPLACE INTO lineups({','.join(cols)}) VALUES({','.join(':' + k for k in cols)})", rows)
        return len(rows)

    def lineups_for(self, match_id):
        return [dict(r) for r in self.conn.execute("SELECT * FROM lineups WHERE match_id=?", (match_id,))]

    def upsert_standings(self, rows):
        rows = list(rows)
        with self.tx() as c:
            c.executemany("INSERT OR REPLACE INTO standings(league,team,rank,played,points,wins,draws,losses,gf,ga,updated,extra) VALUES(:league,:team,:rank,:played,:points,:wins,:draws,:losses,:gf,:ga,:updated,:extra)", [dict(r, extra=r.get("extra")) for r in rows])
        return len(rows)

    def standing_for(self, league, team):
        r = self.conn.execute("SELECT * FROM standings WHERE league=? AND team=?", (league, team)).fetchone()
        return dict(r) if r else None

    def upsert_news(self, rows):
        rows = list(rows)
        with self.tx() as c:
            c.executemany("INSERT OR REPLACE INTO team_news(league,url,published,headline,summary,fetched) VALUES(:league,:url,:published,:headline,:summary,:fetched)", rows)
        return len(rows)

    def news_since(self, league, since_iso):
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM team_news WHERE league=? AND published>=? ORDER BY published DESC", (league, since_iso))]

    def set_referee(self, match_id, referee, source):
        with self.tx() as c:
            c.execute("INSERT OR REPLACE INTO referees VALUES(?,?,?)", (match_id, referee, source))

    def referee_for(self, match_id):
        r = self.conn.execute("SELECT referee FROM referees WHERE match_id=?", (match_id,)).fetchone()
        return r["referee"] if r else None

    def set_ext_id(self, match_id, source, ext_id):
        with self.tx() as c:
            c.execute("INSERT OR REPLACE INTO ext_ids VALUES(?,?,?)", (match_id, source, str(ext_id)))

    def ext_id(self, match_id, source):
        r = self.conn.execute("SELECT ext_id FROM ext_ids WHERE match_id=? AND source=?", (match_id, source)).fetchone()
        return r["ext_id"] if r else None

    # ---------- cache ----------
    def cached(self, key) -> bool:
        r = self.conn.execute("SELECT ok FROM fetch_cache WHERE key=?", (key,)).fetchone()
        return bool(r and r["ok"])

    def mark_cached(self, key, at, ok=True):
        with self.tx() as c:
            c.execute("INSERT OR REPLACE INTO fetch_cache VALUES(?,?,?)", (key, at, int(ok)))

    # ---------- slips ----------
    def save_slip(self, slip_id, created_at, list_name, total_odds, model_prob, stake, legs, keep_first=False, fresh_after=None):
        """keep_first=True: αν υπάρχει ήδη δελτίο με αυτό το id (π.χ. από την πρωινή εκτέλεση), ΔΕΝ αντικαθίσταται –
        ώστε αυτό που πρότεινε το bot το πρωί να μένει το ίδιο όλη μέρα.
        fresh_after: αν το υπάρχον δελτίο φτιάχτηκε ΠΡΙΝ από αυτή τη στιγμή (ISO UTC), π.χ. από νυχτερινή εκτέλεση πριν τις 06:00,
        θεωρείται ξεπερασμένο και αντικαθίσταται."""
        if keep_first:
            row = self.conn.execute("SELECT created_at FROM slips WHERE slip_id=?", (slip_id,)).fetchone()
            if row and (fresh_after is None or row["created_at"] >= fresh_after):
                return
            keep_first = False
        with self.tx() as c:
            c.execute(
                f"""INSERT OR {'IGNORE' if keep_first else 'REPLACE'} INTO slips(slip_id,created_at,list_name,total_odds,model_prob,stake,status,payout,legs_json)
                   VALUES(?,?,?,?,?,?,'open',0,?)""",
                (slip_id, created_at, list_name, total_odds, model_prob, stake, json.dumps(legs, ensure_ascii=False)),
            )

    def slips(self, status=None):
        q = "SELECT * FROM slips" + (" WHERE status=?" if status else "") + " ORDER BY created_at"
        rows = self.conn.execute(q, (status,) if status else ())
        return [dict(r) | {"legs": json.loads(r["legs_json"])} for r in rows]

    def update_slip(self, slip_id, status, payout, legs):
        with self.tx() as c:
            c.execute("UPDATE slips SET status=?, payout=?, legs_json=? WHERE slip_id=?",
                      (status, payout, json.dumps(legs, ensure_ascii=False), slip_id))

    # ---------- συντήρηση ----------
    def prune(self, odds_history_days=45, runs_days=90):
        """Σβήνει παλιό ιστορικό αποδόσεων/logs για να μη μεγαλώνει η βάση (το repo έχει όριο 100MB/αρχείο)."""
        from datetime import datetime, timedelta, timezone
        cut = (datetime.now(timezone.utc) - timedelta(days=odds_history_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        cut2 = (datetime.now(timezone.utc) - timedelta(days=runs_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self.tx() as c:
            c.execute("DELETE FROM odds_history WHERE fetched_at < ?", (cut,))
            c.execute("DELETE FROM runs WHERE run_at < ?", (cut2,))
            c.execute("DELETE FROM lineups WHERE fetched_at < ?", (cut,))
            c.execute("DELETE FROM props WHERE fetched_at < ?", ((datetime.now(timezone.utc) - timedelta(days=400)).strftime("%Y-%m-%dT%H:%M:%SZ"),))      # κρατιούνται για backtest (tools/closing_backtest.py)
        self.conn.execute("VACUUM")

    # ---------- log ----------
    def log(self, run_at, step, ok, message=""):
        with self.tx() as c:
            c.execute("INSERT INTO runs VALUES(?,?,?,?)", (run_at, step, int(ok), message[:2000]))
