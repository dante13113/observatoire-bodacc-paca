"""Observatoire BODACC PACA, moteur option B.
Usage: python analyse_bodacc_option_b.py "annonces_historique.json" --sortie resultats_bodacc
Sorties JSON et CSV. Les classifications et AJ incertains restent a verifier.
"""
import argparse
import collections
import csv
import datetime as dt
import json
import re
import unicodedata
from pathlib import Path

DEPTS = {'04','05','06','13','83','84'}
AJ_LABELS = [
 ('Vincent Gillibert', r'\b(?:vincent\s+gillibert|gillibert\s+vincent)\b'),
 ('Johanna Fabre', r'\b(?:johanna\s+fabre|fabre\s+johanna)\b'),
 ('Adrien Dusseau', r'\b(?:adrien\s+dusseau|dusseau\s+adrien)\b'),
 ('Paul-Henri Audras', r'\b(?:paul[ -]henri\s+audras|audras\s+paul[ -]henri)\b'),
 ('Frédéric Avazeri', r'\b(?:frederic\s+avazeri|avazeri\s+frederic)\b'),
 ('Charles de Saint Rapt', r'\b(?:charles\s+de\s+saint[ -]rapt|saint[ -]rapt\s+charles)\b'),
]

def norm(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii','ignore').decode().lower()
    return re.sub(r'\s+', ' ', s)

def jugement(r):
    v = r.get('jugement')
    if isinstance(v, dict): return v
    if isinstance(v, str):
        try:
            obj = json.loads(v)
            return obj if isinstance(obj,dict) else {}
        except ValueError: return {}
    return {}

def classifier(nature):
    n = norm(nature)
    # La nature officielle prime sur le commentaire libre.
    if 'conversion' in n or 'converti' in n:
        if 'sauvegarde' in n and 'liquidation' in n: return 'conversion', 'sauvegarde_vers_lj'
        if 'sauvegarde' in n and 'redressement' in n: return 'conversion', 'sauvegarde_vers_rj'
        if 'liquidation' in n: return 'conversion', 'vers_lj_origine_a_verifier'
        if 'redressement' in n: return 'conversion', 'vers_rj_origine_a_verifier'
        return 'conversion', 'conversion_a_verifier'
    if 'resolution du plan' in n and 'liquidation' in n:
        return 'autre_decision', 'resolution_plan_et_lj'
    if "ouverture" in n:
        if 'liquidation' in n: return 'ouverture', 'lj_directe'
        if 'redressement' in n: return 'ouverture', 'rj'
        if 'sauvegarde' in n: return 'ouverture', 'sauvegarde'
        return 'a_verifier', 'ouverture_indeterminee'
    return 'autre_decision', 'autre'

def aj_identites(texte):
    """Detection indicative seulement, jamais une designation validee."""
    t = norm(texte)
    noms = [name for name, pattern in AJ_LABELS if re.search(pattern, t)]
    return sorted(set(noms))

def role_aj(texte):
    t = norm(texte)
    if not re.search(r'\badministrateur(?:s)?\b|\bselarl anasta\b|\bajilink\b',t):
        return 'aucune_mention_explicite'
    if re.search(r'mettant fin a la mission|fin de mission|decharge.*administrateur',t):
        return 'fin_mission_a_verifier'
    if re.search(r'remplac|substitu|en remplacement',t):
        return 'remplacement_a_verifier'
    if re.search(r'design|nomm|mission confiee',t):
        return 'designation_potentielle_a_verifier'
    return 'mention_a_verifier'

def exporter_csv(path, lignes, champs):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=champs,extrasaction='ignore',delimiter=';')
        w.writeheader(); w.writerows(lignes)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('entree',help='JSON des annonces historiques')
    p.add_argument('--sortie',default='resultats_bodacc',help='Dossier de sortie')
    a=p.parse_args()
    donnees=json.loads(Path(a.entree).read_text(encoding='utf-8-sig'))
    if not isinstance(donnees,list): raise ValueError('Entree attendue : liste JSON')
    dest=Path(a.sortie); dest.mkdir(parents=True,exist_ok=True)
    vus=set(); lignes=[]; compte=collections.Counter(); controles=[]
    for r in donnees:
        if not isinstance(r,dict): continue
        dept=str(r.get('numerodepartement','')).zfill(2)
        if dept not in DEPTS or r.get('familleavis')!='collective': continue
        ident=str(r.get('id') or '')
        if not ident or ident in vus: continue
        vus.add(ident)
        j=jugement(r); nature=j.get('nature','')
        categorie,sous_type=classifier(nature)
        commentaire=j.get('complementJugement','') or ''
        noms=aj_identites(commentaire)
        role=role_aj(commentaire)
        date_j=str(j.get('date') or '')[:10]
        date_p=str(r.get('dateparution') or '')[:10]
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',date_p):
            controles.append({'id':ident,'motif':'date_publication_absente'}); continue
        ligne={'id':ident,'date_publication':date_p,'date_jugement':date_j,
               'departement':dept,'tribunal':r.get('tribunal') or '',
               'entreprise':r.get('commercant') or '', 'siren_ou_registre':r.get('registre') or '',
               'categorie':categorie,'sous_type':sous_type,'nature_bodacc':nature,
               'aj_mentions': ' | '.join(noms),'statut_aj':role,
               'url_source':r.get('url_complete') or ''}
        lignes.append(ligne)
        compte[(date_p[:4],dept,categorie,sous_type)]+=1
        if categorie=='a_verifier' or sous_type.endswith('a_verifier') or role!='aucune_mention_explicite':
            controles.append({'id':ident,'motif': ' | '.join(x for x in [
                'classification' if categorie=='a_verifier' or sous_type.endswith('a_verifier') else '',
                'administrateur:'+role if role!='aucune_mention_explicite' else ''] if x),
                'nature':nature,'commentaire':commentaire[:1000], 'aj_mentions':' | '.join(noms)})
    lignes.sort(key=lambda x:(x['date_publication'],x['id']))
    champs=list(lignes[0]) if lignes else ['id','date_publication','date_jugement','departement','tribunal','entreprise','siren_ou_registre','categorie','sous_type','nature_bodacc','aj_mentions','statut_aj','url_source']
    exporter_csv(dest/'annonces_classees.csv',lignes,champs)
    exporter_csv(dest/'a_verifier.csv',controles,['id','motif','nature','commentaire','aj_mentions'])
    stats=[{'annee_publication':y,'departement':d,'categorie':c,'sous_type':s,'nombre_annonces':n}
           for (y,d,c,s),n in sorted(compte.items())]
    exporter_csv(dest/'statistiques.csv',stats,['annee_publication','departement','categorie','sous_type','nombre_annonces'])
    resume={'annonces_uniques':len(lignes),'categories':dict(collections.Counter(x['categorie'] for x in lignes)),
            'sous_types':dict(collections.Counter(x['sous_type'] for x in lignes)),
            'points_a_verifier':len(controles),'note':'Comptage d annonces, pas d entreprises ou de procedures uniques. AJ mentions non validees.'}
    (dest/'resume.json').write_text(json.dumps(resume,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(resume,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
