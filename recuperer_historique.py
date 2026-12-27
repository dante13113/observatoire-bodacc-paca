"""Collecte BODACC PACA depuis 2025 via l'API publique DILA.
Usage: python recuperer_historique.py --debut 2025-01-01 --fin 2026-12-27
Sortie: annonces_historique.json (liste compatible avec analyse_bodacc.py).
"""
import argparse
import calendar
import datetime as dt
import json
import logging
import os
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = 'https://bodacc-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/annonces-commerciales/records'
DEPARTEMENTS = ('04', '05', '06', '13', '83', '84')
LIMIT = 100
MAX_OFFSET = 9900


def request(where, offset):
    query = urllib.parse.urlencode({'where': where, 'limit': LIMIT, 'offset': offset, 'order_by': 'dateparution ASC'})
    url = API + '?' + query
    for attempt in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'ObservatoireBodaccPaca/1.0'}), timeout=60) as resp:
                return json.load(resp)
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            if isinstance(exc, urllib.error.HTTPError) and exc.code in (400, 401, 403, 404):
                raise RuntimeError(f'API refuse la requete ({exc.code}): {url}') from exc
            if attempt == 5:
                raise RuntimeError(f'Echec API apres 6 tentatives: {url}') from exc
            delay = min(60, 2 ** attempt + random.random())
            if isinstance(exc, urllib.error.HTTPError) and exc.headers.get('Retry-After', '').isdigit():
                delay = min(120, int(exc.headers['Retry-After']))
            logging.warning('Reessai dans %.1f s: %s', delay, exc)
            time.sleep(delay)
    raise AssertionError('unreachable')


def dates_mois(debut, fin):
    d = debut.replace(day=1)
    while d <= fin:
        last = d.replace(day=calendar.monthrange(d.year, d.month)[1])
        yield max(d, debut), min(last, fin)
        d = last + dt.timedelta(days=1)


def collecter(dept, debut, fin):
    where = (f'familleavis = "collective" AND numerodepartement = "{dept}" '
             f'AND dateparution >= date\'{debut.isoformat()}\' '
             f'AND dateparution <= date\'{fin.isoformat()}\'')
    premier = request(where, 0)
    total = int(premier.get('total_count', 0))
    if total > MAX_OFFSET + LIMIT:
        if debut == fin:
            raise RuntimeError(f'Trop de resultats pour {dept} le {debut}: {total}')
        milieu = debut + dt.timedelta(days=(fin - debut).days // 2)
        return collecter(dept, debut, milieu) + collecter(dept, milieu + dt.timedelta(days=1), fin)
    resultats = list(premier.get('results', []))
    for offset in range(LIMIT, total, LIMIT):
        resultats.extend(request(where, offset).get('results', []))
        time.sleep(0.12)
    if len(resultats) != total:
        raise RuntimeError(f'Collecte incomplete {dept} {debut}/{fin}: {len(resultats)}/{total}')
    return resultats


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--debut', default='2025-01-01')
    p.add_argument('--fin', default=dt.date.today().isoformat())
    p.add_argument('--sortie', default='annonces_historique.json')
    args = p.parse_args()
    debut, fin = dt.date.fromisoformat(args.debut), dt.date.fromisoformat(args.fin)
    if debut > fin:
        p.error('La date de debut doit preceder la date de fin.')
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
    path = Path(args.sortie)
    anciens = json.loads(path.read_text(encoding='utf-8')) if path.exists() else []
    if not isinstance(anciens, list):
        raise ValueError('Le fichier de sortie doit contenir une liste JSON.')
    par_id = {str(r['id']): r for r in anciens if isinstance(r, dict) and r.get('id')}
    for mois_debut, mois_fin in dates_mois(debut, fin):
        for dept in DEPARTEMENTS:
            annonces = collecter(dept, mois_debut, mois_fin)
            for r in annonces:
                if isinstance(r, dict) and r.get('id'):
                    par_id[str(r['id'])] = r
            logging.info('%s %s a %s : %s annonces, cumul %s', dept, mois_debut, mois_fin, len(annonces), len(par_id))
        # Sauvegarde atomique apres chaque mois complet pour reprendre en cas d'interruption.
        tmp = path.with_name(path.name + '.tmp')
        with tmp.open('w', encoding='utf-8') as f:
            json.dump(list(par_id.values()), f, ensure_ascii=False)
        os.replace(tmp, path)
    logging.info('Termine : %s annonces uniques dans %s', len(par_id), path)


if __name__ == '__main__':
    main()
