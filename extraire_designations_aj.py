"""Extraction exploratoire, sans liste nominative, des AJ cites dans les annonces BODACC.
Usage: python extraire_designations_aj.py annonces_historique.json
Produit designations_candidates.csv et noms_a_normaliser.csv.
Les missions explicites d administration provisoire de copropriete sont exclues.
ATTENTION: les candidats ne sont PAS des designations juridiquement validees.
"""
import csv,json,re,sys,unicodedata,collections
from pathlib import Path

def simple(t):
    return unicodedata.normalize('NFKD',str(t)).encode('ascii','ignore').decode().lower()

# Capturer le segment suivant la fonction, sans supposer le nom du professionnel.
START=re.compile(r'\b(?:d[eé]sign(?:ant|e|é|ée|ation)?|nomm(?:ant|e|é|ée)|administrateur(?:s)?\s+judiciaire(?:s)?\s*[:;,]|mission\s+confi[eé]e\s+[àa])\s*(?:en\s+qualit[eé]\s+d[’\']administrateur\s+judiciaire\s*)?(?:comme\s+)?(?:administrateur(?:s)?\s+judiciaire(?:s)?\s*[:;,]?\s*)?',re.I)
CUT=re.compile(r'\s*(?:[.;]|\s+et\s+(?:d[eé]signant|nommant|fixant|pronon[cç]ant)|\s+(?:les\s+cr[eé]ances|date\s+de\s+cessation|avec\s+mission\s+de))',re.I)
STRUCT=re.compile(r'\b(?:SELARL|SELAS|SCP|SCP\s+AJ|SAS|SELAFA|S.E.L.A.R.L.|S.E.L.A.S.|AJILINK|ANASTA|AJASSOCI[EÉ]S|HORIZON\s+AJ)\b',re.I)
ME=re.compile(r'\b(?:Me|Ma[iî]tre)\s+([A-ZÀ-Ÿ][\wÀ-ÿ’\'-]+(?:\s+[A-ZÀ-Ÿ][\wÀ-ÿ’\'-]+){0,3})')
# Exclusion au niveau de la mission, et non sur la simple presence du mot copropriete.
COPRO_MISSION=re.compile(r'\b(?:administrat(?:eur|rice)\s+provisoire|syndic\s+provisoire|mandataire\s+ad\s+hoc)\b',re.I)
COPRO_CONTEXT=re.compile(r'\b(?:copropri[eé]t[eé]|syndicat\s+des\s+copropri[eé]taires|immeuble\s+en\s+copropri[eé]t[eé])\b',re.I)
AJ_CONTEXT=re.compile(r'\b(?:administrateur(?:s)?\s+judiciaire(?:s)?|sauvegarde|redressement\s+judiciaire|liquidation\s+judiciaire)\b',re.I)

def est_mission_copropriete(texte, nature):
    """Exclut les missions de copropriete explicites; conserve les cas ambigus."""
    contexte=f'{nature or ""} {texte or ""}'
    if not COPRO_CONTEXT.search(contexte):
        return False
    if COPRO_MISSION.search(contexte) and not re.search(r'\b(?:ouverture\s+d.un\s+redressement|ouverture\s+d.une\s+sauvegarde|jugement\s+de\s+liquidation)\b',contexte,re.I):
        return True
    return False

STOP=re.compile(r'\b(?:liquidateur|mandataire\s+judiciaire|commissaire\s+[àa]\s+l.ex[eé]cution|juge.commissaire)\b',re.I)

def candidates(text):
    out=[]
    for m in START.finditer(text):
        seg=text[m.end():m.end()+250].strip(' ,:-')
        if not seg:continue
        seg=CUT.split(seg,1)[0].strip(' ,:-')
        if not seg:continue
        # Ne pas assimiler les mandataires ou liquidateurs a des AJ.
        if STOP.match(seg):continue
        if not (STRUCT.search(seg) or ME.search(seg) or re.search(r'\b(?:cabinet|[eé]tude|soci[eé]t[eé])\b',seg,re.I)):
            continue
        out.append(seg[:180])
    return list(dict.fromkeys(out))

def main():
    if len(sys.argv)!=2:raise SystemExit('Usage: python extraire_designations_aj.py annonces_historique.json')
    rows=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig'))
    if not isinstance(rows,list):raise ValueError('Liste JSON attendue')
    extracted=[]; freq=collections.Counter(); seen=set()
    for r in rows:
        if not isinstance(r,dict):continue
        ident=str(r.get('id') or '')
        if not ident or ident in seen:continue
        seen.add(ident)
        j=r.get('jugement') or {}
        if isinstance(j,str):
            try:j=json.loads(j)
            except ValueError:j={}
        if not isinstance(j,dict):continue
        text=str(j.get('complementJugement') or '')
        if est_mission_copropriete(text,j.get('nature','')):
            continue
        for seg in candidates(text):
            # Contexte conservateur: extraction brute et revue humaine.
            key=' '.join(simple(seg).split())
            freq[key]+=1
            extracted.append({'id':ident,'date_jugement':j.get('date',''),'date_publication':r.get('dateparution',''),
                'departement':r.get('numerodepartement',''),'tribunal':r.get('tribunal',''),
                'nature':j.get('nature',''),'segment_extrait':seg,'statut':'A_VERIFIER',
                'url_bodacc':r.get('url_complete','')})
    fields=['id','date_jugement','date_publication','departement','tribunal','nature','segment_extrait','statut','url_bodacc']
    with open('designations_candidates.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,delimiter=';');w.writeheader();w.writerows(extracted)
    with open('noms_a_normaliser.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f,delimiter=';');w.writerow(['segment_normalise','occurrences','nom_ou_etude_valide','commentaire'])
        for k,n in freq.most_common():w.writerow([k,n,'',''])
    print(f'{len(seen)} annonces examinees; {len(extracted)} segments candidats; {len(freq)} formulations distinctes')

if __name__=='__main__':main()
