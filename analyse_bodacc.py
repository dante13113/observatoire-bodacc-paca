"""Observatoire BODACC PACA v2 - Python 3 / openpyxl.
Usage: python analyse_bodacc.py annonces.json rapport.xlsx
Les identités AJ non vérifiées sont explicitement signalées.
"""
import sys,json,re,datetime,collections,os
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill,Alignment
from openpyxl.chart import BarChart,Reference
from openpyxl.utils import get_column_letter
DPTS={'04','05','06','13','83','84'}
MONTHS={'janvier':1,'février':2,'fevrier':2,'mars':3,'avril':4,'mai':5,'juin':6,'juillet':7,'août':8,'aout':8,'septembre':9,'octobre':10,'novembre':11,'décembre':12,'decembre':12}
# Correspondances conservatrices, à compléter uniquement après vérification des annonces.
AJ_PATTERNS=[('Vincent Gillibert',r'\bVincent\s+Gillibert\b'),('Johanna Fabre',r'\bJohanna\s+Fabre\b'),('Adrien Dusseau',r'\bAdrien\s+Dusseau\b'),('Paul-Henri Audras',r'\bPaul[ -]Henri\s+Audras\b'),('A. Bonetto',r'\bA\.?\s*Bonetto\b'),('F. Avazeri',r'\bF\.?\s*Avazeri\b|\bFr[ée]d[ée]ric\s+Avazeri\b'),('Charles de Saint Rapt',r'\bCharles\s+de\s+Saint[ -]Rapt\b')]
def date_iso(s):
 if re.fullmatch(r'\d{4}-\d{2}-\d{2}',str(s)):return s
 m=re.search(r'(\d{1,2})\s+([\wéû]+)\s+(\d{4})',str(s),re.I)
 if m and m[2].lower() in MONTHS:
  try:return datetime.date(int(m[3]),MONTHS[m[2].lower()],int(m[1])).isoformat()
  except ValueError:pass
 return ''
def parse(v):
 try:return json.loads(v) if isinstance(v,str) else (v or {})
 except (ValueError,TypeError):return {}
def opening(n):
 s=n.casefold()
 return ('jugement d’ouverture' in s or "jugement d'ouverture" in s) and any(x in s for x in ('sauvegarde','redressement judiciaire','liquidation judiciaire')) and not any(x in s for x in ('conversion','extension','résolution'))
def category(n):
 s=n.casefold()
 return 'Sauvegarde accélérée' if 'sauvegarde accélérée' in s else 'Sauvegarde' if 'sauvegarde' in s else 'Redressement judiciaire' if 'redressement' in s else 'Liquidation judiciaire'
def aj_extract(txt):
 # Le complément contient souvent plusieurs fonctions; ne pas attribuer au MJ les noms suivants.
 m=re.search(r'd[ée]signant\s+(?:en qualit[ée] d[’\']?)?administrateur(?:s)?\s*[:,]?\s*(.*?)(?=\s+(?:mandataire judiciaire|liquidateur|Les d[ée]clarations|Date de cessation)|$)',txt,re.I)
 raw=m.group(1).strip(' ,.;') if m else ''
 if not raw:return '',[],''
 found=[name for name,pat in AJ_PATTERNS if re.search(pat,raw,re.I)]
 # Si un seul AJ non reconnu, on conserve l'intégralité de la mention brute plutôt que d'inventer un nom.
 status='Identité à contrôler' if not found else 'À vérifier (codésignations/structure)'
 return raw,found,status
def setup(ws,cols,widths):
 ws.append(cols);ws.freeze_panes='A2';ws.row_dimensions[1].height=31
 for i,(name,width) in enumerate(zip(cols,widths),1):
  c=ws.cell(1,i);c.fill=PatternFill('solid',fgColor='002060');c.font=Font(color='FFFFFF',bold=True);c.alignment=Alignment(wrap_text=True)
  ws.column_dimensions[get_column_letter(i)].width=width
 ws.auto_filter.ref=f'A1:{get_column_letter(len(cols))}1'
def main(inp,out):
 data=json.load(open(inp,encoding='utf-8-sig'));data=data.get('results',[]) if isinstance(data,dict) else data
 records={r['id']:r for r in data if isinstance(r,dict) and r.get('id')}
 rows=[];aj_rows=[];review=[];court=collections.Counter();typ=collections.Counter();months=collections.Counter();aj_count=collections.Counter();mentions=0
 for r in records.values():
  if str(r.get('numerodepartement','')).zfill(2) not in DPTS:continue
  j=parse(r.get('jugement'));nature=str(j.get('nature',''))
  if not opening(nature):continue
  date=date_iso(j.get('date',''));txt=str(j.get('complementJugement','') or '');raw,names,status=aj_extract(txt)
  t=r.get('tribunal','');cat=category(nature);id_=r['id'];url=r.get('url_complete','');entity=r.get('commercant','')
  rows.append([id_,date,r.get('dateparution',''),entity,t,str(r.get('numerodepartement','')),cat,nature,raw,txt,url]);court[t]+=1;typ[cat]+=1;months[date[:7] if date else 'Date à vérifier']+=1
  if raw:
   mentions+=1
   if not names:review.append([id_,entity,t,raw,'Aucun nom identifié',url])
   for name in names:
    aj_rows.append([id_,date,entity,t,cat,name,status,raw,url]);aj_count[name]+=1
   if len(names)>1:review.append([id_,entity,t,raw,'Codésignation à vérifier',url])
  elif re.search('administrateur',txt,re.I):review.append([id_,entity,t,txt[:800],'Mention AJ hors patron habituel',url])
 w=Workbook();s=w.active;s.title='Synthèse';setup(s,['Indicateur','Valeur'],[48,38])
 for item in [('Annonces uniques du fichier',len(records)),('Jugements ouverture repérés',len(rows)),('Jugements avec AJ détecté',mentions),('Désignations AJ nominatives repérées',len(aj_rows)),('Noms à contrôler / mentions non attribuées',len(review)),('Période publication',f"{min((r.get('dateparution','') for r in records.values()),default='')} à {max((r.get('dateparution','') for r in records.values()),default='')}"),('RÉSERVE','Résultats provisoires, noms et codésignations à vérifier')]:s.append(item)
 s['A11']='Administrateur judiciaire';s['B11']='Désignations repérées'
 for c in s[11]:c.fill=PatternFill('solid',fgColor='002060');c.font=Font(bold=True,color='FFFFFF')
 for i,(name,n) in enumerate(aj_count.most_common(),12):s.cell(i,1,name);s.cell(i,2,n)
 if aj_count:
  chart=BarChart();chart.title='Désignations nominatives repérées';chart.add_data(Reference(s,min_col=2,min_row=11,max_row=11+len(aj_count)),titles_from_data=True);chart.set_categories(Reference(s,min_col=1,min_row=12,max_row=11+len(aj_count)));chart.width=20;chart.height=9;s.add_chart(chart,'D11')
 c=w.create_sheet('Juridictions');setup(c,['Greffe','Ouvertures'],[65,19]);[c.append(row) for row in court.most_common()]
 p=w.create_sheet('Procédures');setup(p,['Type de procédure','Ouvertures'],[37,19]);[p.append(row) for row in typ.most_common()]
 mo=w.create_sheet('Évolution mensuelle');setup(mo,['Mois du jugement','Ouvertures'],[25,19]);[mo.append(row) for row in sorted(months.items())]
 a=w.create_sheet('Classement AJ');setup(a,['Administrateur judiciaire','Désignations identifiées','Statut'],[38,24,50]);[a.append([name,n,'Provisoire : contrôler les annonces']) for name,n in aj_count.most_common()]
 d=w.create_sheet('Désignations AJ');setup(d,['ID BODACC','Date jugement','Entreprise','Greffe','Procédure','AJ identifié','Contrôle','Mention brute','Source'],[25,18,42,60,27,31,38,100,75]);[d.append(row) for row in aj_rows]
 o=w.create_sheet('Ouvertures');setup(o,['ID BODACC','Date jugement','Date publication','Entreprise','Greffe','Dépt.','Procédure','Nature brute','AJ brut','Complément jugement','Source'],[25,18,19,42,60,12,29,47,100,115,75]);[o.append(row) for row in rows]
 v=w.create_sheet('À vérifier');setup(v,['ID BODACC','Entreprise','Greffe','Extrait','Motif','Source'],[25,42,60,110,45,75]);[v.append(row) for row in review]
 meta=w.create_sheet('Méthodologie');setup(meta,['Règle','Application'],[36,115]);
 for row in [('Périmètre','Départements 04,05,06,13,83,84, tous greffes du fichier'),('Période','Les statistiques du fichier portent sur les jugements d’ouverture contenus dans les publications importées'),('Doublons','Déduplication par identifiant BODACC dans le fichier'),('Dates','Date du jugement distincte de date de publication'),('Exclusions','Conversions, extensions et décisions non qualifiées d’ouverture'),('AJ','Correspondances nominatives conservatrices, autres mentions signalées'),('Co-désignations','Une ligne par nom identifié, sous réserve de vérification'),('Historique','Pour une base cumulative, fournir plusieurs périodes et dédupliquer entre fichiers'),('Exhaustivité','Le fichier source peut exclure des jugements publiés ultérieurement')]:meta.append(row)
 w.save(out)
 print(f'Fichier créé: {out} Ouvertures: {len(rows)} Mentions AJ: {mentions} Nominations identifiées: {len(aj_rows)} À vérifier: {len(review)}')
if __name__=='__main__':
 if len(sys.argv)!=3:sys.exit('Usage: python analyse_bodacc.py annonces.json rapport.xlsx')
 main(sys.argv[1],sys.argv[2])
