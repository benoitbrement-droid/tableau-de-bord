"""Construit data.enc.json pour le tableau de bord.
Usage : python3 scripts/build.py MOT_DE_PASSE mails.json deals.json   (lit aussi delais.json s'il est présent, cf. scripts/delais.py)
mails.json : [{"thread","msg","who","org","subject","q","kind":"sent|wait|recv","deal":int|null}]
  - detail : 1 à 2 lignes concrètes sur la demande (quantité, type de chariot / matériel, montage ou options, réf. dossier)
  - q : requête Gmail qui retrouve le fil (ex. "subject:(mots du sujet réel) nomdefamille") — sert au lien « Ouvrir le mail »
  - kind=sent : dernier message du fil envoyé par Benoît à un externe, sans réponse
  - kind=recv : dernier message reçu (adressé à Benoît ou en copie) qui demande une action de Benoît
  - kind=wait : Benoît attend un retour de l'autre (ex. collègue qui doit revenir vers lui) → colonne « En attente »
deals.json : sortie brute de Pipedrive getDeals (data), affaires ouvertes de Benoît,
             avec last_incoming_mail_time / last_outgoing_mail_time.
Variables d'environnement optionnelles : SYNC_URL et SYNC_TOKEN (synchro des coches via Apps Script),
GMAIL_BASE (préfixe des liens Gmail).
"""
import json, sys, os, base64, datetime as dt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

pw, mails_f, deals_f = sys.argv[1], sys.argv[2], sys.argv[3]
NOW = dt.datetime.now(dt.timezone.utc)
G = os.environ.get("GMAIL_BASE", "https://mail.google.com/mail/u/0/#search/")
from urllib.parse import quote
P = "https://balea.pipedrive.com/deal/"
STAGES = {1:"Contact",2:"Besoin",3:"Réflexion",4:"Devis",5:"Négociation",14:"Budget/Planning",15:"Cde incomplète",21:"Go/No Go"}
def gid(h): return dt.datetime.fromtimestamp((int(h,16)>>20)/1000, dt.timezone.utc)
def days(d): return (NOW-d).days
def p(s): return dt.datetime.fromisoformat(s.replace('Z','+00:00')) if s else None

mails=[]
for m in json.load(open(mails_f)):
    d=gid(m["msg"]); deal=m.get("deal")
    mails.append(dict(key=f"m:{m['thread']}:{m['msg']}",kind=m["kind"],detail=m.get("detail"),who=m["who"],org=m.get("org",""),subject=m["subject"],
        date=d.strftime('%Y-%m-%d'),days=days(d),url=G+quote((m.get("q") or m["subject"])+" newer_than:60d",safe=""),deal=deal,dealUrl=(P+str(deal)) if deal else None))

raw=json.load(open(deals_f)); raw=raw.get("data",raw) if isinstance(raw,dict) else raw
deals=[]
for x in raw:
    if x.get("status","open")!="open": continue
    inc,out=p(x.get("last_incoming_mail_time")),p(x.get("last_outgoing_mail_time"))
    stage=STAGES.get(x.get("stage_id"),str(x.get("stage_id")))
    last=max([t for t in (inc,out) if t],default=None)
    st='encours'
    if inc and (not out or inc>out) and days(inc)<=14: st='repondre'
    elif out and (not inc or out>inc) and days(out)>=5: st='relancer'
    if last is None or days(last)>30:
        st='dort' if stage in ('Devis','Négociation','Budget/Planning','Réflexion','Cde incomplète') else 'froid'
    deals.append(dict(key=f"d:{x['id']}:{last.strftime('%Y-%m-%d') if last else ''}",id=x["id"],title=x["title"],stage=stage,value=x.get("value") or 0,
        lastMail=last.strftime('%Y-%m-%d') if last else None,days=days(last) if last else None,
        lastDir=('out' if (out and (not inc or out>=inc)) else 'in') if last else None,status=st,url=P+str(x["id"])))

# Conserver les sections licences et taches (tâches manuelles) (maintenue à la main par Claude) depuis le fichier chiffré précédent
lic=None; taches=None; old_delais=None
try:
    old=json.load(open('data.enc.json')); k=PBKDF2HMAC(algorithm=hashes.SHA256(),length=32,salt=base64.b64decode(old['salt']),iterations=old['iter']).derive(pw.encode())
    old_data=json.loads(AESGCM(k).decrypt(base64.b64decode(old['iv']),base64.b64decode(old["ct"]),None))
    lic, taches = old_data.get('licences'), old_data.get('taches'); old_delais = old_data.get('delais')
except Exception as e: print('licences non reprises :',e)
# Délais de fabrication (compteurs du bandeau) : delais.json produit par scripts/delais.py ; sinon on garde le précédent.
# Historique : une valeur par jour, gardée 400 jours, pour suivre l'évolution dans le temps.
delais=old_delais
if os.path.exists('delais.json'):
    delais=json.load(open('delais.json')); hist=[h for h in ((old_delais or {}).get('hist') or []) if h.get('date')!=delais['date']]
    hist.append(dict(date=delais['date'],trolley=delais['trolley']['valeur'],manut=delais['manut']['valeur'],cenon=delais['cenon']['valeur']))
    delais['hist']=hist[-400:]
sync=dict(url=os.environ.get('SYNC_URL',''),token=os.environ.get('SYNC_TOKEN',''))
data=json.dumps(dict(generated=NOW.isoformat(),mails=mails,deals=deals,sync=sync,licences=lic,taches=taches,delais=delais),ensure_ascii=False).encode()
salt,iv,it=os.urandom(16),os.urandom(12),250000
key=PBKDF2HMAC(algorithm=hashes.SHA256(),length=32,salt=salt,iterations=it).derive(pw.encode())
e=lambda b:base64.b64encode(b).decode()
json.dump(dict(salt=e(salt),iv=e(iv),iter=it,ct=e(AESGCM(key).encrypt(iv,data,None))),open('data.enc.json','w'))
print(f"OK {len(mails)} mails, {len(deals)} affaires")
