"""Délais moyens de fabrication Balea, sur un an glissant (date d'expédition).
Usage : python3 scripts/delais.py expedie.json > delais.json
expedie.json : valeurs brutes de l'onglet « Expédié le » du Tableau de Production
               (get_values 'Expédié le'!A1:E2000), soit la liste de lignes, soit {"values": [...]}.
Une affaire = 2 lignes : ligne 1 = « Nx libellé » + col B ; ligne 2 = client + AR + col B.
- Transfo manut (TPG / TPE / CPG) : réception chariot (ligne 2, col B) -> expédition (ligne 1, col B).
- Trolleys (S212 / S216) : date de l'AR (mois du n° AR, pris au 15) -> expédition (ligne 2, col B).
Compteur = moyenne, par typologie, de la moyenne par chariot ; puis moyenne des typologies.
FW Cenon a son propre compteur (exclu de « Transfo manut »).
"""
import json, re, sys, datetime as dt

# Exclusions décidées par Benoît (clients qui imposent leur date de livraison) — à compléter à sa demande
EXCLU_TROLLEYS = ["FM ESPAGNE", "FM CREPY", "OREAL ISRAEL"]  # dates de livraison imposées
EXCLU_MANUT = []

TODAY = dt.date.today()
START = TODAY - dt.timedelta(days=365)
DATE = re.compile(r'(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})')

def dates(s):
    out = []
    for d, m, y in DATE.findall(s or ""):
        y = int(y); y = y + 2000 if y < 100 else y
        try: out.append(dt.date(y, int(m), int(d)))
        except ValueError: pass
    return out

def cell(r, i): return (r[i] if len(r) > i else "") or ""

def main(path):
    raw = json.load(open(path)); rows = raw.get("values", raw) if isinstance(raw, dict) else raw
    items = []  # dict(fam, typo, client, qty, weeks, exp)
    exclues = []  # idem + motif (mot-clé d'exclusion)
    i = 0
    while i < len(rows) - 1:
        lab = cell(rows[i], 0); m = re.match(r'\s*(\d+)\s*[xX]\s', lab)
        if not m: i += 1; continue
        cli = cell(rows[i + 1], 0); qty = int(m.group(1)); up = lab.upper(); cu = cli.upper()
        b = re.search(r'BATCH\s*\d*\s*X\s*(\d+)', up)
        if b: qty = int(b.group(1))
        t = re.search(r'\b(TPG|TPE|CPG)\b', up); tr = re.search(r'\b(S212|S216)\b', up)
        if t:
            ex = dates(cell(rows[i], 1)); rc = dates(cell(rows[i + 1], 1))
            if ex and rc:
                fam = "cenon" if "CENON" in cu else "manut"
                k = next((k for k in EXCLU_MANUT if k in cu), None)
                parts = [(d, 1) for d in rc] if len(rc) == qty and qty > 1 else [(rc[0], qty)]
                for d, q in parts:
                    x = dict(fam=fam, typo=t.group(1), client=cli.split(" - AR")[0].strip(), qty=q,
                             weeks=round((ex[0] - d).days / 7, 1), exp=ex[0].isoformat())
                    (exclues if k else items).append(dict(x, motif=k) if k else x)
        elif tr and "LOC" not in up.split():
            ex = dates(cell(rows[i + 1], 1)); ar = re.search(r'AR(\d{2})(\d{2})\d{3,}', cu)
            if ex and ar:
                d = dt.date(2000 + int(ar.group(1)), int(ar.group(2)), 15)
                k = next((k for k in EXCLU_TROLLEYS if k in cu), None)
                x = dict(fam="trolley", typo=tr.group(1), client=cli.split(" - AR")[0].strip(), qty=qty,
                         weeks=round((ex[-1] - d).days / 7, 1), exp=ex[-1].isoformat())
                (exclues if k else items).append(dict(x, motif=k) if k else x)
        i += 2
    dans = lambda x: START <= dt.date.fromisoformat(x["exp"]) <= TODAY
    items = [x for x in items if dans(x)]; exclues = [x for x in exclues if dans(x)]
    res = {}
    for fam in ("trolley", "manut", "cenon"):
        v = [x for x in items if x["fam"] == fam]; typos = {}
        for ty in sorted({x["typo"] for x in v}):
            w = [x for x in v if x["typo"] == ty]; n = sum(x["qty"] for x in w)
            typos[ty] = dict(moy=round(sum(x["weeks"] * x["qty"] for x in w) / n, 1), chariots=n, affaires=len(w))
        val = round(sum(t["moy"] for t in typos.values()) / len(typos), 1) if typos else None
        res[fam] = dict(valeur=val, typos=typos, affaires=sorted(v, key=lambda x: x["exp"], reverse=True),
                        exclues=sorted([x for x in exclues if x["fam"] == fam], key=lambda x: x["exp"], reverse=True))
    res.update(date=TODAY.isoformat(), debut=START.isoformat(),
               params=dict(exclu_trolleys=EXCLU_TROLLEYS, exclu_manut=EXCLU_MANUT, gmax=20, vert=8, orange=12))
    print(json.dumps(res, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main(sys.argv[1])
