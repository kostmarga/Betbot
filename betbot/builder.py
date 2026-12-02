"""Bet Builder: κοινή πιθανότητα δύο επιλογών ΤΟΥ ΙΔΙΟΥ αγώνα (π.χ. «1» + «Over 1.5», «BTTS Ναι» + «Over 2.5»).

Τα πρακτορεία τιμολογούν συχνά τέτοιους συνδυασμούς σαν ανεξάρτητους (γινόμενο αποδόσεων) ή με δική τους, χοντρική συσχέτιση.
Στην πραγματικότητα οι επιλογές ενός αγώνα εξαρτώνται από τα ίδια γκολ: άλλες είναι θετικά συσχετισμένες (1 + Over 1.5: κοινή πιθανότητα
ΜΕΓΑΛΥΤΕΡΗ από το γινόμενο) και άλλες αρνητικά (BTTS Ναι + Under 2.5: ΜΙΚΡΟΤΕΡΗ).

Μέθοδος (αγορά πρώτα): παίρνουμε από τον πίνακα σκορ του μοντέλου τον ΛΟΓΟ συσχέτισης r = P(Α∧Β) / (P(Α)·P(Β)) και τον εφαρμόζουμε στις
πιθανότητες που ήδη χρησιμοποιεί το bot για κάθε σκέλος (Pinnacle + διορθώσεις): P(Α∧Β) ≈ P(Α)·P(Β)·r, με όρια Fréchet
max(0, PΑ+PΒ−1) ≤ P ≤ min(PΑ, PΒ). Δίνουμε την ΕΛΑΧΙΣΤΗ απόδοση που αξίζει να δεις στο Bet Builder του πρακτορείου (1/P)."""
from __future__ import annotations

import numpy as np

FAMILY = {"1X2": "res", "DC": "res", "OU": "ou", "BTTS": "btts"}
COUNT = {"CORNERS": "corners", "CARDS": "cards"}        # κόρνερ/κάρτες: ξεχωριστά μοντέλα· με τα υπόλοιπα (και μεταξύ τους) υποθέτουμε ανεξαρτησία
REDUNDANT = 0.985          # κοινή ≥ 98,5% της μικρότερης = η μία επιλογή περιέχει την άλλη
FAMILY_B = {"ML": "res", "SPREAD": "res", "TOTAL": "ou"}          # μπάσκετ: αποτέλεσμα/χάντικαπ + σύνολο πόντων


def _mask(shape, market, sel, line):
    n, m = shape
    h, a = np.indices((n, m))
    if market == "1X2":
        return {"1": h > a, "X": h == a, "2": h < a}[sel]
    if market == "DC":
        return {"1X": h >= a, "X2": h <= a, "12": h != a}[sel]
    if market == "OU":
        return ((h + a) > line) if sel == "OVER" else ((h + a) < line)
    if market == "BTTS":
        return ((h > 0) & (a > 0)) if sel == "YES" else ~((h > 0) & (a > 0))
    raise KeyError(market)


def joint(matrix, A, B):
    """(P(Α∧Β), P(Α), P(Β)) από τον πίνακα σκορ· A,B = (αγορά, επιλογή, γραμμή)."""
    ma, mb = _mask(matrix.shape, *A), _mask(matrix.shape, *B)
    return float(matrix[ma & mb].sum()), float(matrix[ma].sum()), float(matrix[mb].sum())


def combine(matrix, ca, cb):
    """Κοινή πιθανότητα δύο υποψήφιων σκελών του ίδιου αγώνα ή None αν δεν ταιριάζουν.
    Επιστρέφει dict: p (κοινή), p_ind (γινόμενο), r (λόγος συσχέτισης), fair (1/p)."""
    if ca["market"] in COUNT or cb["market"] in COUNT:
        fa, fb = FAMILY.get(ca["market"]) or COUNT.get(ca["market"]), FAMILY.get(cb["market"]) or COUNT.get(cb["market"])
        if not fa or not fb or fa == fb:
            return None
        xa, xb = ca["p"], cb["p"]            # δεν έχουμε κοινό μοντέλο με γκολ/αποτέλεσμα: υπόθεση ανεξαρτησίας (η συσχέτιση κόρνερ/κάρτες με γκολ είναι μικρή)
        return {"p": float(xa * xb), "p_ind": float(xa * xb), "r": 1.0, "fair": float(1 / (xa * xb)), "indep": True}
    A, B = (ca["market"], ca["selection"], ca.get("line")), (cb["market"], cb["selection"], cb.get("line"))
    if ca["market"] not in FAMILY or cb["market"] not in FAMILY or FAMILY[ca["market"]] == FAMILY[cb["market"]]:
        return None
    pab, pa, pb = joint(matrix, A, B)
    if pa < 1e-6 or pb < 1e-6 or pab < 1e-6:
        return None                                # αντιφατικές (ή σχεδόν αδύνατες) επιλογές
    if pab >= REDUNDANT * min(pa, pb):
        return None                                # η μία επιλογή συνεπάγεται την άλλη (π.χ. Goal-Goal ⇒ Over 1.5): περιττός συνδυασμός, τα πρακτορεία τον αποκλείουν
    r = pab / (pa * pb)
    xa, xb = ca["p"], cb["p"]
    p = min(min(xa, xb), max(max(0.0, xa + xb - 1), xa * xb * r))
    return {"p": p, "p_ind": xa * xb, "r": r, "fair": 1 / p}


def _bb_event(pred, market, sel, line):
    """Γεγονός μπάσκετ ως (s, t, kind): s·z < t για την τυποποιημένη διαφορά (kind='m') ή το σύνολο (kind='t')."""
    from scipy.stats import norm
    if market in ("ML", "SPREAD"):
        L = 0.0 if market == "ML" else float(line)
        home = sel == "HOME"
        a = (-L - pred.margin) / pred.sd_margin                  # η διαφορά M > −L ⇔ z > a
        return (-1, -a, "m") if home else (1, a, "m")
    a = (float(line) - pred.total) / pred.sd_total               # σύνολο > γραμμή ⇔ z > a
    return (-1, -a, "t") if sel == "OVER" else (1, a, "t")


def combine_bb(pred, rho, ca, cb):
    """Κοινή πιθανότητα για μπάσκετ (διαφορά και σύνολο ~ δισδιάστατη κανονική με συσχέτιση ρ από τα σφάλματα του ιστορικού).
    Ένα γεγονός «αποτέλεσμα/χάντικαπ» και ένα «σύνολο». Επιστρέφει dict ή None."""
    from scipy.stats import multivariate_normal, norm
    fa, fb = FAMILY_B.get(ca["market"]), FAMILY_B.get(cb["market"])
    if not fa or not fb or fa == fb:
        return None
    if fa == "ou":
        ca, cb = cb, ca
    s1, t1, _ = _bb_event(pred, ca["market"], ca["selection"], ca.get("line"))
    s2, t2, _ = _bb_event(pred, cb["market"], cb["selection"], cb.get("line"))
    pa, pb = float(norm.cdf(t1)), float(norm.cdf(t2))
    if pa < 1e-6 or pb < 1e-6:
        return None
    r_ = s1 * s2 * rho
    pj = float(multivariate_normal(mean=[0, 0], cov=[[1, r_], [r_, 1]]).cdf([t1, t2]))
    if pj < 1e-6:
        return None
    r = pj / (pa * pb)
    xa, xb = ca["p"], cb["p"]
    p = min(min(xa, xb), max(max(0.0, xa + xb - 1), xa * xb * r))
    return {"p": float(p), "p_ind": float(xa * xb), "r": float(r), "fair": float(1 / p)}


def combine_n(matrix, cs):
    """Όπως η combine αλλά για 3+ σκέλη (ένα ανά οικογένεια αγοράς). Επιστρέφει dict ή None."""
    fams = [FAMILY.get(c["market"]) for c in cs]
    if None in fams or len(set(fams)) != len(cs):
        return None
    masks = [_mask(matrix.shape, c["market"], c["selection"], c.get("line")) for c in cs]
    allm = masks[0].copy()
    for mk in masks[1:]:
        allm &= mk
    pj = float(matrix[allm].sum())
    for i in range(len(masks)):                  # περιττό σκέλος: οι υπόλοιπες το συνεπάγονται ήδη
        rest = None
        for k, mk in enumerate(masks):
            if k != i:
                rest = mk.copy() if rest is None else (rest & mk)
        if pj >= REDUNDANT * float(matrix[rest].sum()):
            return None
    pm = [float(matrix[mk].sum()) for mk in masks]
    if min(pm) < 1e-6 or pj < 1e-6:
        return None
    ind_m = float(np.prod(pm))
    r = pj / ind_m
    xs = [c["p"] for c in cs]
    ind = float(np.prod(xs))
    p = min(min(xs), max(max(0.0, sum(xs) - (len(xs) - 1)), ind * r))
    return {"p": p, "p_ind": ind, "r": r, "fair": 1 / p}


def top_combos(cands, cfg) -> list:
    """Οι καλύτερες δυάδες ανά ποδοσφαιρικό αγώνα, με φθίνουσα κοινή πιθανότητα."""
    b = (cfg or {}).get("builder") or {}
    if not b.get("enabled", True):
        return []
    lo, mj, per, top = float(b.get("min_leg_prob", 0.62)), float(b.get("min_joint", 0.50)), int(b.get("per_match", 2)), int(b.get("max_matches", 12))
    by = {}
    for c in list(cands.get("with_odds", [])) + [x for x in cands.get("fair", []) if x.get("market") in COUNT]:
        if c.get("sport") == "football" and c["market"] in COUNT and b.get("counts", True) and c["p"] >= lo and (c.get("odds") or c.get("fair_odds")):
            by.setdefault(c["match_id"], []).append(c)
            continue
        if ((c.get("sport") == "football" and c["market"] in FAMILY) or (c.get("sport") == "basketball" and c["market"] in FAMILY_B and b.get("basketball", True))) \
                and c["p"] >= lo and c.get("odds"):
            by.setdefault(c["match_id"], []).append(c)
    out = []
    for mid, cs in by.items():
        cx = (cands.get("contexts") or {}).get(mid)
        bball = cs[0].get("sport") == "basketball"
        mat = getattr(cx, "bpred" if bball else "mat", None)
        if mat is None and not any(c["market"] in COUNT for c in cs):
            continue
        rows, seen = [], set()
        for i, a in enumerate(cs):
            for bb in cs[i + 1:]:
                if mat is None and not (a["market"] in COUNT or bb["market"] in COUNT):
                    continue
                j = combine_bb(mat, getattr(cx, "brho", 0.0), a, bb) if bball else combine(mat, a, bb)
                if not j or j["p"] < mj:
                    continue
                key = frozenset(((a["market"], a["selection"], a.get("line")), (bb["market"], bb["selection"], bb.get("line"))))
                if key in seen:
                    continue
                seen.add(key)
                rows.append({**j, "a": a, "b": bb})
        rows.sort(key=lambda r: -r["p"])
        used, picked = set(), []
        for r in rows:                              # όχι δύο φορές το ίδιο σκέλος στον ίδιο αγώνα
            ids = {(r["a"]["market"], r["a"]["selection"], r["a"].get("line")), (r["b"]["market"], r["b"]["selection"], r["b"].get("line"))}
            if ids & used:
                continue
            used |= ids
            picked.append(r)
            if len(picked) >= per:
                break
        tri = None
        if b.get("triples", True) and not bball and mat is not None:
            res = [c for c in cs if FAMILY.get(c["market"]) == "res"]
            ous = [c for c in cs if FAMILY.get(c["market"]) == "ou"]
            bts = [c for c in cs if FAMILY.get(c["market"]) == "btts"]
            best = None
            for x in res:
                for y in ous:
                    for z in bts:
                        j = combine_n(mat, [x, y, z])
                        if j and j["p"] >= float(b.get("min_joint_3", 0.40)) and (best is None or j["p"] > best["p"]):
                            best = {**j, "legs": [x, y, z]}
            tri = best
        if picked or tri:
            out.append({"match_id": mid, "m": cs[0], "rows": picked, "tri": tri})
    out.sort(key=lambda x: -max([x["rows"][0]["p"]] if x["rows"] else [0]))
    return out[:top]
