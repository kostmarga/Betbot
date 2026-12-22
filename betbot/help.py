"""Βοήθεια μέσα στη σελίδα: κουμπί «?» στην κορυφή (πλήρες γλωσσάρι με αναζήτηση) και μικρά «?» δίπλα σε όρους που ίσως μπερδεύουν.
Το πάτημα ανοίγει ένα παράθυρο με απλή εξήγηση. Τα «?» μπαίνουν αυτόματα (και σε καρτέλες που φορτώνουν αργότερα) από το κείμενο των ετικετών."""
from __future__ import annotations

import json

# (κλειδί, τίτλος, εξήγηση, regex που ταιριάζει σε σύντομες ετικέτες ώστε να μπει «?» ή None)
TERMS = [
    ("p", "Πιθανότητα", "Πόσο πιθανό θεωρεί το bot να βγει η επιλογή, π.χ. 78% = περίπου 78 στις 100 φορές. Βγαίνει κυρίως από τις τιμές των μεγάλων πρακτορείων (Pinnacle) αφού αφαιρεθεί το περιθώριο κέρδους τους, και διορθώνεται από όσα έχουμε μάθει από τα δικά μας αποτελέσματα.", r"^(πιθανότητα|π\.?)$"),
    ("odds", "Απόδοση", "Πόσα παίρνεις για κάθε 1€ αν βγει. Απόδοση 1.50 → στοιχηματίζεις 10€, παίρνεις 15€ (κέρδος 5€). Η συνολική απόδοση ενός δελτίου είναι το γινόμενο των αποδόσεων όλων των επιλογών.", r"^(συνολική )?απόδοση$"),
    ("minplay", "Αξίζει από…", "Η χαμηλότερη απόδοση στην οποία αξίζει να παίξεις την επιλογή. Αν το πρακτορείο δίνει λιγότερο, το παιχνίδι δεν συμφέρει μακροπρόθεσμα, ακόμα κι αν η επιλογή είναι πιθανή.", r"αξίζει από"),
    ("edge", "Edge (πλεονέκτημα)", "Η διαφορά ανάμεσα στην πιθανότητα που εκτιμάμε και σε αυτήν που «λέει» η απόδοση. Θετικό edge = το πρακτορείο δίνει περισσότερα από όσα αξίζει η επιλογή. Στην πράξη τα μεγάλα edge είναι σπάνια και συχνά λάθος εκτίμηση.", r"^(edge|μέσο edge)$"),
    ("roi", "ROI", "Απόδοση της επένδυσης: κέρδος διά το σύνολο των ποσών που στοιχηματίστηκαν. +10% = για κάθε 100€ που παίχτηκαν, κέρδος 10€. Αρνητικό = ζημιά. Με λίγα δελτία είναι πολύ τυχαίο νούμερο.", r"^roi( μονό)?$"),
    ("clv", "CLV", "Η τιμή που πήραμε σε σχέση με την τιμή λίγο πριν ξεκινήσει ο αγώνας. Αν παίρνουμε συστηματικά καλύτερη τιμή από το κλείσιμο, είναι ένδειξη ότι βλέπουμε κάτι πριν την αγορά. Είναι πιο αξιόπιστο μέτρο από τα λίγα αποτελέσματα.", r"^clv"),
    ("tier", "Υψηλή / Μέση / Χαμηλή πιθανότητα", "Τρία επίπεδα ρίσκου για κάθε κατηγορία. Υψηλή: πιο σίγουρα σκέλη, μικρότερη απόδοση. Χαμηλή: μεγαλύτερη απόδοση, πιο χαλαρά όρια. Κάθε επίπεδο έχει ΔΙΑΦΟΡΕΤΙΚΑ ματς, ώστε να μην πέφτουν όλα μαζί.", r"^(υψηλή|μέση|χαμηλή)( πιθανότητα)?$"),
    ("morning", "Πρωινό δελτίο", "Βγαίνει μετά τις 10 το πρωί, με απόδοση πάνω από 2, μόνο από τα πιο δυνατά ματς της ημέρας. Αν δεν υπάρχει κάτι καλό, δεν δίνεται καθόλου.", r"^πρωινό$"),
    ("safe", "Safe / Προτεινόμενο", "Τα «πιο σίγουρα» δελτία: λίγα σκέλη με πολύ υψηλή πιθανότητα. Δεν σημαίνει ότι δεν χάνουν. Ακόμα και οι σίγουρες επιλογές χάνουν περίπου 1 στις 4 φορές.", r"^(safe|προτεινόμενο)$"),
    ("lottery", "10+ / 30+ / 100+", "«Λαχεία» με μεγάλη απόδοση (10, 30, 100 φορές τα χρήματα). Έχουν χαμηλή πιθανότητα και παίζονται με πολύ μικρό ποσό. Το bot διαλέγει σκέλη με όσο το δυνατόν μεγαλύτερη πιθανότητα για την απόδοση που ζητά.", r"^(10\+|30\+|100\+)$"),
    ("paper", "Εικονικά στοιχήματα (paper trading)", "Δεν παίζονται πραγματικά χρήματα. Το bot καταγράφει τι θα είχε κερδίσει ή χάσει αν είχε στοιχηματίσει 2€ ανά δελτίο, για να δούμε αν αξίζει πριν ρισκάρουμε λεφτά.", r"^ταμε[ίι]ο|κεφάλαιο που διατέθηκε"),
    ("hit", "Επιτυχία", "Το ποσοστό των δελτίων (ή σκελών) που πέρασαν από όσα κρίθηκαν.", r"^επιτυχία( σκελών)?$"),
    ("exp", "Αναμενόταν vs Βγήκε", "«Αναμενόταν» = όσο έλεγε το bot ότι θα πετύχουν οι επιλογές. «Βγήκε» = όσο πέτυχαν πραγματικά. Αν είναι κοντά, το bot λέει την αλήθεια. Αν η «Βγήκε» είναι χαμηλότερη, είναι υπερβολικά αισιόδοξο.", r"^(αναμενόταν|αναμ\.?|βγήκε)"),
    ("sigma", "σ (απόκλιση)", "Πόσο έξω από την τύχη είναι ένα αποτέλεσμα. Μέχρι ±1 είναι φυσιολογικό, κάτω από −2 σημαίνει ότι κάτι δεν πάει καλά (π.χ. μια αγορά χάνει πολύ περισσότερο από όσο περιμέναμε).", r"^σ$"),
    ("learn", "Διόρθωση / Τι έμαθε το bot", "Όταν μια αγορά ή λίγκα αποδίδει συστηματικά χειρότερα από την εκτίμηση, το bot μειώνει την πιθανότητα που δίνει στην επόμενη φορά, και όταν είναι πολύ αδύναμη την αποφεύγει στα πιο σίγουρα δελτία. Εφαρμόζεται μόνο με αρκετά δεδομένα, ώστε η τύχη να μην μας κοροϊδεύει.", r"^διόρθωση$"),
    ("value", "Αναζήτηση αξίας", "Πείραμα: μονά στοιχήματα όπου το Stoiximan δίνει ψηλότερη τιμή από τη δίκαιη τιμή της αγοράς. Δεν παίζεται, καταγράφεται για να δούμε αν υπάρχει πραγματικό πλεονέκτημα (χρειάζονται 100+ επιλογές).", r"αναζήτηση αξίας"),
    ("shadow", "Κρυφά (πειραματικά) δελτία", "Δελτία που τρέχουν στο παρασκήνιο μόνο για μέτρηση, δεν εμφανίζονται ως προτάσεις και δεν μετράνε στα νούμερα.", None),
    ("corr", "Συσχέτιση σκελών", "Τα σκέλη ενός δελτίου δεν είναι εντελώς ανεξάρτητα (π.χ. ίδια λίγκα). Η πιθανότητα του δελτίου υπολογίζεται λαμβάνοντας υπόψη αυτό.", None),
    ("legs", "Σκέλος", "Μία επιλογή μέσα σε δελτίο (π.χ. «Over 2.5 γκολ» σε έναν αγώνα). Το δελτίο περνάει μόνο αν περάσουν ΟΛΑ τα σκέλη του.", r"^σκέλη"),
    ("h2h", "Γιατί αυτή η επιλογή;", "Σύντομη εξήγηση του bot: από πού βγήκε η πιθανότητα, αν επιβεβαιώνεται από Pinnacle, και τυχόν προειδοποιήσεις (τραυματισμοί, ύποπτη κίνηση τιμών).", None),
    ("xg", "Αναμενόμενα γκολ (xG)", "Ο μέσος αριθμός γκολ που περιμένει το μοντέλο μας για κάθε ομάδα, π.χ. 1,6 – 1,1. Δεν είναι πρόβλεψη σκορ· από αυτά βγαίνουν τα ποσοστά 1Χ2, Over και BTTS.", None),
    ("x12", "1Χ2 (νίκη / ισοπαλία / ήττα)", "Οι πιθανότητες του μοντέλου για νίκη γηπεδούχου, ισοπαλία και νίκη φιλοξενούμενου. Αθροίζουν 100%. Ένα 60% χάνει 4 στις 10 φορές.", None),
    ("ou", "Over / BTTS", "Over 2,5 = 3 γκολ ή περισσότερα στον αγώνα. BTTS (Goal-Goal) = σκοράρουν και οι δύο ομάδες. Τα ποσοστά είναι εκτιμήσεις, όχι εγγυήσεις.", None),
    ("shots", "Σουτ και σουτ στην εστία", "Αναμενόμενος αριθμός σουτ ανά ομάδα από το πρόσφατο ιστορικό τους και τον αντίπαλο. «Over 24,5» = 25 σουτ ή περισσότερα συνολικά. Λίγες λίγκες έχουν αρκετά δεδομένα· τότε γράφει «λίγα δεδομένα».", None),
    ("cc", "Κόρνερ και κάρτες", "Αναμενόμενα κόρνερ/κάρτες ανά ομάδα και σύνολο. Για τις κάρτες μετράει και ο διαιτητής (μέσος όρος κρατήσεων σε όσους αγώνες έχουμε). Δεν υπάρχει απόδοση πρακτορείου, δείχνουμε μόνο την εκτίμηση.", None),
    ("pl", "Πιθανοί σκόρερ / σουτ / κάρτα παικτών", "Οι 3 πιο πιθανοί παίκτες κάθε ομάδας να σκοράρουν, να σουτάρουν στην εστία (1+) ή να δουν κάρτα. «(πιθανός)» σημαίνει ότι η επίσημη ενδεκάδα δεν έχει ανακοινωθεί και χρησιμοποιούμε τους συνήθεις βασικούς.", None),
    ("badge", "Σήμανση ✅ / «Πληροφορία μόνο»", "✅ = υπάρχει επιλογή που περνά τους αυστηρούς κανόνες μας για δελτίο (πιθανότητα ≥65%, απόδοση 1,15–1,9). «Πληροφορία μόνο» = καμία επιλογή δεν τους περνά. Δεν αλλάζει ποια δελτία βγαίνουν.", None),
    ("form", "Φόρμα (Ν / Ι / Η)", "Τα τελευταία αποτελέσματα της ομάδας: Ν νίκη, Ι ισοπαλία, Η ήττα, με το πιο πρόσφατο τελευταίο.", None),
    ("h2h2", "Μεταξύ τους / Βαθμολογία", "Οι τελευταίες συναντήσεις των δύο ομάδων από το ιστορικό μας και η θέση τους στον πίνακα. Έχουν μικρή προγνωστική αξία, είναι για πληροφόρηση.", None),
    ("goal", "Ημέρα στοιχημάτων", "Η «ημέρα» ξεκινά στις 06:00 ώρα Ελλάδας. Αγώνες μετά τα μεσάνυχτα ανήκουν στην προηγούμενη ημέρα.", None),
]


def help_html() -> str:
    data = [{"k": k, "t": t, "d": d, "m": m} for k, t, d, m in TERMS]
    js = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return ("<div id='hsheet' class='hsheet' hidden><div class='hbk' data-close='1'></div><div class='hbox' role='dialog' aria-modal='true' aria-labelledby='htitle'>"
            "<div class='hgrip'></div><div class='hhd'><b id='htitle'>Βοήθεια</b><button type='button' class='hx' data-close='1' aria-label='Κλείσιμο'>✕</button></div>"
            "<input id='hq' class='hq' type='search' placeholder='Ψάξε έναν όρο… (π.χ. ROI, edge, Safe)' hidden><div id='hbody' class='hbody'></div></div></div>"
            "<script>(function(){const T=" + js + ";"
            + r"""
const sh=document.getElementById('hsheet'),body=document.getElementById('hbody'),ttl=document.getElementById('htitle'),q=document.getElementById('hq');
if(!sh)return;
const esc=s=>String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
let lastFocus=null;
function openSheet(){lastFocus=document.activeElement;sh.hidden=false;document.body.classList.add('hlock');setTimeout(()=>{(q.hidden?sh.querySelector('.hx'):q).focus();},30);}
function closeSheet(){sh.hidden=true;document.body.classList.remove('hlock');if(lastFocus&&lastFocus.focus)try{lastFocus.focus();}catch(e){}}
function one(k){const t=T.find(x=>x.k===k);if(!t)return;ttl.textContent=t.t;q.hidden=true;body.innerHTML='<p>'+esc(t.d)+'</p><button type="button" class="hall" data-all="1">📖 Όλο το γλωσσάρι</button>';openSheet();}
function render(f){f=(f||'').toLowerCase();
 body.innerHTML=T.filter(t=>!f||(t.t+' '+t.d).toLowerCase().includes(f)).map(t=>'<details><summary>'+esc(t.t)+'</summary><p>'+esc(t.d)+'</p></details>').join('')||'<p class="muted">Δεν βρέθηκε όρος.</p>';}
function all(f){ttl.textContent='Τι σημαίνει κάθε όρος;';q.hidden=false;render(f);openSheet();}
document.addEventListener('click',e=>{
 const c=e.target.closest('[data-help],[data-close],[data-all],#helpbtn');if(!c)return;
 if(c.dataset.close){closeSheet();return;}
 if(c.dataset.all||c.id==='helpbtn'){e.preventDefault();q.value='';all('');return;}
 e.preventDefault();e.stopPropagation();one(c.dataset.help);},true);
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!sh.hidden)closeSheet();});
q.addEventListener('input',()=>{if(!sh.hidden)render(q.value);});
// αυτόματα «?» δίπλα σε σύντομες ετικέτες
const R=T.filter(t=>t.m).map(t=>({k:t.k,re:new RegExp(t.m,'i')}));
const SEL='.tile .k,.dtile .k,th,.k,.tiersel b';
function decorate(root){(root||document).querySelectorAll(SEL).forEach(el=>{
  if(el.dataset.hd||el.closest('button.hlp')||el.tagName==='BUTTON')return;
  const tx=el.textContent.replace(/\s+/g,' ').trim().replace(/[:：?]+$/,'').replace(/^[^\wΑ-Ωα-ωά-ώ+]+/,'');
  if(!tx||tx.length>34)return;const m=R.find(r=>r.re.test(tx));el.dataset.hd='1';if(!m)return;
  const b=document.createElement('span');b.className='hlp';b.dataset.help=m.k;b.setAttribute('role','button');b.tabIndex=0;b.setAttribute('aria-label','Τι σημαίνει «'+tx+'»;');b.textContent='?';
  b.addEventListener('keydown',ev=>{if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();ev.stopPropagation();one(m.k);}});
  el.appendChild(b);});}
let tm=null;new MutationObserver(()=>{clearTimeout(tm);tm=setTimeout(()=>decorate(document),150);}).observe(document.body,{childList:true,subtree:true});
decorate(document);
})();</script>""")


CSS = """
.hlp{display:inline-flex;align-items:center;justify-content:center;width:16px;height:16px;margin-left:5px;border-radius:50%;background:var(--chip);color:var(--ink2);font:600 11px/1 system-ui;cursor:pointer;vertical-align:middle;border:1px solid var(--border);text-transform:none;letter-spacing:0}
.hlp:hover,.hlp:focus-visible{background:var(--accent);color:var(--plane)}
.helpbtn{margin-left:8px;min-width:40px;min-height:36px;border-radius:999px;border:1px solid var(--border);background:var(--surface);color:var(--ink);font:700 15px system-ui;cursor:pointer}
.hsheet{position:fixed;inset:0;z-index:100;display:flex;align-items:flex-end;justify-content:center}
.hsheet[hidden]{display:none}
.hbk{position:absolute;inset:0;background:rgba(10,14,20,.55);animation:hfade .18s ease-out}
.hbox{position:relative;width:100%;max-width:560px;max-height:82vh;display:flex;flex-direction:column;background:var(--surface);color:var(--ink);border-radius:var(--r-lg) var(--r-lg) 0 0;padding:8px 16px calc(18px + env(safe-area-inset-bottom));box-shadow:var(--sh2);animation:hup .22s ease-out}
.hgrip{width:38px;height:4px;border-radius:2px;background:var(--border);margin:2px auto 10px}
.hhd{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:8px}.hhd b{font-size:17px}
.hx{min-width:40px;min-height:40px;border:0;background:var(--chip);color:var(--ink);border-radius:50%;font-size:15px;cursor:pointer}
.hq{width:100%;box-sizing:border-box;padding:10px 12px;margin:0 0 8px;border:1px solid var(--border);border-radius:var(--r-sm);background:var(--plane);color:var(--ink);font-size:15px}
.hbody{overflow-y:auto;font-size:15px;line-height:1.5}.hbody p{margin:4px 0 10px}
.hbody details{border-top:1px solid var(--border);padding:10px 0}.hbody summary{cursor:pointer;font-weight:600;min-height:24px}
.hall{margin-top:4px;min-height:44px;width:100%;border:1px solid var(--border);border-radius:var(--r-sm);background:var(--chip);color:var(--ink);font-size:14.5px;cursor:pointer}
body.hlock{overflow:hidden}
@keyframes hup{from{transform:translateY(30px);opacity:0}to{transform:none;opacity:1}}@keyframes hfade{from{opacity:0}to{opacity:1}}
"""
