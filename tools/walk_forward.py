"""Έλεγχος «προς τα εμπρός» (walk-forward) της μάθησης (10/12/2026).
Εκπαιδεύει τον πίνακα διορθώσεων του `betbot/learn.py` στο πρώτο μέρος των κριθέντων σκελών (κατά ώρα έναρξης) και μετρά το log-loss
στο υπόλοιπο, με και χωρίς τη μάθηση. Αν η μάθηση δεν χαμηλώνει το log-loss, δεν προσθέτει τίποτα.
Χρήση:  python tools/walk_forward.py [data/betbot.sqlite] [κλάσματα εκπαίδευσης, π.χ. 0.5 0.7]
Δουλεύει σε ΑΝΤΙΓΡΑΦΟ: το DB() μπορεί να τροποποιήσει το αρχείο, γι' αυτό αντιγράφεται σε προσωρινό φάκελο."""
import math
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import yaml

from betbot import learn
from betbot.db import DB

src = sys.argv[1] if len(sys.argv) > 1 else "data/betbot.sqlite"
fracs = [float(x) for x in sys.argv[2:]] or [0.5, 0.7]
cfg = yaml.safe_load(open(Path(__file__).resolve().parent.parent / "config.yaml", encoding="utf-8"))
tmp = Path(tempfile.mkdtemp()) / "copy.sqlite"
shutil.copy(src, tmp)
legs = sorted(learn.settled_legs(DB(str(tmp))), key=lambda l: l["kickoff"])
print(f"Κριθέντα μοναδικά σκέλη: {len(legs)}")


class _Legs:
    def __init__(self, ls): self.ls = ls
    def slips(self): return [{"slip_id": "wf", "list_name": "wf", "legs": self.ls}]


for fr in fracs:
    cut = int(len(legs) * fr)
    tr, te = legs[:cut], legs[cut:]
    if not te:
        continue
    table = learn.build_table(_Legs(tr), cfg)
    l0 = l1 = 0.0
    for l in te:
        p0 = l.get("p_base") or l["p"]
        a, _ = learn.adjustment(l, table, cfg)
        p1 = min(0.97, max(0.01, p0 + a))
        y = l["result"] == "won"
        l0 -= math.log(p0 if y else 1 - p0)
        l1 -= math.log(p1 if y else 1 - p1)
    n = len(te)
    l0, l1 = l0 / n, l1 / n
    verdict = "βοηθά" if l1 < l0 - 0.001 else "χειρότερη" if l1 > l0 + 0.001 else "ουδέτερη (εντός θορύβου)"
    print(f"εκπαίδευση {fr:.0%} ({cut}) → δοκιμή {n}: log-loss χωρίς μάθηση {l0:.4f} · με μάθηση {l1:.4f} · {verdict}")
